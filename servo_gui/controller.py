"""
Drive Controller

The only part of the GUI that talks to the drive. Views call its methods
(non-blocking, GUI thread) and react to its signals; every drive call runs on
a DriveRunner thread, so the window stays responsive while a move runs or the
drive does not answer.
"""

import logging
from typing import Any, Callable, List, Optional, Sequence, Tuple

from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from servo_service import AxisConfig, AxisName, AxisStatus, PortInfo, ServoService
from servo_service.modbus_rtu import ModbusClient
from servo_service.motor_control import MotionInterruptedError
from servo_service.simulation import SIMULATOR_PORT, SimulatedBus, get_bus, is_simulator_port

from .i18n import tr
from .register_catalog import RegisterInfo
from .runner import DriveRunner
from .shutdown import stop_and_drain

logger = logging.getLogger(__name__)

RegisterValues = List[Tuple[RegisterInfo, int]]


class DriveController(QObject):
    """Owns the ServoService and runs every drive call off the GUI thread"""

    connected_changed = pyqtSignal(bool)
    axis_changed = pyqtSignal(object)  # AxisName
    busy_changed = pyqtSignal(bool)  # a command (move, homing, ...) is running
    status_updated = pyqtSignal(object)  # AxisStatus of the current axis
    status_failed = pyqtSignal(str)  # status read failed (e.g. no response)
    profile_read = pyqtSignal(float, float, float)  # velocity, acceleration, deceleration
    notice = pyqtSignal(str, str)  # level ("info" / "error"), text

    POLL_INTERVAL_MS = 100
    REST_POLLS = 2  # polls in a row that must show the Stop target at rest
    DRAIN_LIMIT_S = 3.0  # at exit: how long to wait for the axes to come to rest

    def __init__(
        self,
        service: Optional[ServoService] = None,
        parent: Optional[QObject] = None,
        simulate: bool = False,
    ) -> None:
        super().__init__(parent)
        self._service = service if service is not None else ServoService()
        self._simulate = simulate  # offer the simulated drives as a port
        self._port = ""
        self._connected = False  # see is_connected
        self._runner = DriveRunner(self)
        self._runner.busy_changed.connect(self.busy_changed)
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll)
        self._poll_failures = 0
        self._command_axis: Optional[AxisName] = None  # axis of the running command
        # The axis last told to move (a move, a jog, homing). It stays the
        # target of Stop, and stays polled, until it has been seen at rest
        # REST_POLLS times in a row: whatever became of the command, and
        # whichever axis is selected now.
        self._moving_axis: Optional[AxisName] = None
        self._rest_polls = 0
        self._stops = 0  # Stop and E-stop presses: a command not yet begun gives up
        self._jog_axis: Optional[AxisName] = None  # axis being jogged

    # ------------------------------------------------------------ state

    @property
    def service(self) -> ServoService:
        return self._service

    @property
    def runner(self) -> DriveRunner:
        return self._runner

    @property
    def is_connected(self) -> bool:
        """
        Whether the port is open, as of the last connect or disconnect that
        finished. Kept on the GUI thread: asking the service takes the serial
        port's lock, which a request holds while it waits for its reply.
        """
        return self._connected

    @property
    def busy(self) -> bool:
        return self._runner.busy

    @property
    def current_axis(self) -> AxisName:
        return self._service.current_axis

    def axis_config(self, axis: Optional[AxisName] = None) -> AxisConfig:
        return self._service.get_axis_config(axis)

    def active_axis(self) -> AxisName:
        """
        The target of Stop: the axis being jogged or moved, or the one last
        told to move while it has not been seen at rest, else the selected axis
        """
        if self._jog_axis is not None:
            return self._jog_axis
        if self._runner.busy and self._command_axis is not None:
            return self._command_axis
        if self._moving_axis is not None:
            return self._moving_axis
        return self._service.current_axis

    # ------------------------------------------------------------ connection

    @property
    def simulate(self) -> bool:
        return self._simulate

    def ports(self) -> List[PortInfo]:
        ports = self._service.get_available_ports()
        if self._simulate:
            simulator = PortInfo(device=SIMULATOR_PORT, description=tr("sim.port"), hwid="")
            ports.insert(0, simulator)
        return ports

    def simulator(self) -> Optional[SimulatedBus]:
        """The simulated bus while connected to one, else None"""
        if self.is_connected and is_simulator_port(self._port):
            return get_bus(self._port)
        return None

    @property
    def axes(self) -> List[AxisName]:
        """The axes this window offers: those the service was built with"""
        return self._service.configured_axes

    def open_port(self, port: str, baudrate: int) -> bool:
        """Connect (also checks the current axis answers and writes its parameters)"""
        self._port = port
        axis = self._service.current_axis
        return self._command(
            # Only the current axis: the others are set up when they are selected
            lambda: self._service.connect(port, baudrate, axes=[axis]),
            tr("msg.connect_failed"),
            on_done=lambda _: self._set_connected(True),
        )

    def close_port(self) -> bool:
        if self._runner.busy or self._jog_axis is not None:  # a jog counts as busy
            self.notice.emit("error", tr("msg.busy"))
            return False
        self._poll_timer.stop()
        return self._command(
            self._service.disconnect,
            tr("msg.disconnect_failed"),
            on_done=lambda _: self._set_connected(False),
        )

    def _set_connected(self, connected: bool) -> None:
        self._connected = connected
        # Nothing of the last connection's motion carries over
        self._moving_axis, self._rest_polls = None, 0
        self._jog_axis = None
        if connected:
            self._poll_failures = 0
            self._poll_timer.start(self.POLL_INTERVAL_MS)
        else:
            self._poll_timer.stop()
        self.connected_changed.emit(connected)

    def select_axis(self, axis: AxisName) -> bool:
        """Switch the current axis (when connected: check it answers, write its parameters)"""
        if axis == self._service.current_axis:
            return True
        if not self.is_connected:
            self._service.current_axis = axis
            self.axis_changed.emit(axis)
            return True

        def switched(ok: bool) -> None:
            if ok:
                self.axis_changed.emit(axis)
            else:
                slave = self._service.get_axis_config(axis).slave_id
                self.notice.emit("error", tr("msg.axis_no_response", axis=axis.value, slave=slave))
                self.axis_changed.emit(self._service.current_axis)

        def switch() -> bool:
            service = self._service
            if not service.verify_axis_connection(axis):
                return False
            # An axis whose drive did not take its parameters (a profile capped
            # by the drive's limits, say) must not become current
            service.initialize_motor_parameters(axis=axis, verbose=True)
            service.current_axis = axis
            return True

        return self._command(
            switch,
            tr("msg.axis_failed"),
            on_done=switched,
            # e.g. the drive did not keep its parameters: the axis did not change
            on_error=lambda _: self.axis_changed.emit(self._service.current_axis),
        )

    # ------------------------------------------------------------ commands

    def enable(self) -> bool:
        axis = self.current_axis
        return self._command(lambda: self._service.enable(axis), tr("msg.enable_failed"))

    def disable(self) -> bool:
        axis = self.current_axis
        return self._command(lambda: self._service.disable(axis), tr("msg.disable_failed"))

    def fault_reset(self) -> bool:
        axis = self.current_axis
        return self._command(lambda: self._service.fault_reset(axis), tr("msg.fault_reset_failed"))

    def home(self) -> bool:
        axis = self.current_axis
        return self._motion(
            axis,
            lambda: self._service.home(axis),
            tr("msg.home_failed"),
            on_done=lambda _: self.notice.emit("info", tr("msg.homed", axis=axis.value)),
        )

    def set_home_here(self) -> bool:
        axis = self.current_axis
        return self._command(
            lambda: self._service.set_home_position(axis),
            tr("msg.home_failed"),
            on_done=lambda _: self.notice.emit("info", tr("msg.homed", axis=axis.value)),
        )

    def move_to(self, position_mm: float, velocity_mm_s: float) -> bool:
        axis = self.current_axis
        return self._motion(
            axis,
            lambda: self._service.move_to(position_mm, velocity_mm_s, axis=axis),
            tr("msg.move_failed"),
        )

    def move_by(self, distance_mm: float, velocity_mm_s: float) -> bool:
        axis = self.current_axis
        return self._motion(
            axis,
            lambda: self._service.move_by(distance_mm, velocity_mm_s, axis=axis),
            tr("msg.move_failed"),
        )

    def apply_profile(self, velocity: float, acceleration: float, deceleration: float) -> bool:
        axis = self.current_axis

        def apply() -> None:
            self._service.set_velocity(velocity, axis=axis)
            self._service.set_acceleration(acceleration, axis=axis)
            self._service.set_deceleration(deceleration, axis=axis)

        return self._command(
            apply,
            tr("msg.profile_failed"),
            on_done=lambda _: self.notice.emit("info", tr("msg.profile_applied")),
        )

    def read_profile(self) -> bool:
        axis = self.current_axis

        def read() -> Tuple[float, float, float]:
            return (
                self._service.get_profile_velocity(axis),
                self._service.get_profile_acceleration(axis),
                self._service.get_profile_deceleration(axis),
            )

        def done(values: Tuple[float, float, float]) -> None:
            self.profile_read.emit(*values)

        return self._command(read, tr("msg.profile_failed"), on_done=done)

    def save_parameters(self) -> bool:
        """Save the drive's parameters to its flash (the motor must be disabled)"""
        axis = self.current_axis
        return self._command(
            lambda: self._service.save_parameters(axis),
            tr("msg.save_failed"),
            on_done=lambda _: self.notice.emit("info", tr("msg.saved")),
        )

    # ------------------------------------------------------------ stop / jog (urgent lane)

    def stop(self) -> None:
        """
        Halt the moving axis (does not wait behind a running command), and the
        selected axis if that is another one: the moving axis may have gone
        silent, and must not keep Stop from the axis on screen
        """
        self._stops += 1
        if self.is_connected:
            target = self.active_axis()
            self._halt(target)
            if self.current_axis != target:
                self._halt(self.current_axis)

    def quick_stop(self) -> None:
        """
        E-stop every axis set up on this connection, the moving one first
        (does not wait behind a running command)
        """
        self._stops += 1
        if not self.is_connected:
            return
        first = self.active_axis()
        axes = [first] + [a for a in self._service.connected_axes if a != first]

        # Every axis gets one attempt before any is retried: one that does not
        # answer must not keep the others from stopping
        self._runner.run_urgent(
            lambda: self._service.quick_stop_all(axes),
            on_error=lambda e: self._report(tr("msg.stop_failed"), e),
        )

    def jog_start(self, velocity_mm_s: float) -> bool:
        """
        Start jogging the current axis. Start and stop both run on the urgent
        lane, which runs tasks in order: a quick release is never handled
        before the jog has started.
        """
        if not self.is_connected:
            return False
        if self._runner.busy:
            logger.info("Jog ignored: a command is running")
            return False
        axis = self.current_axis
        self._jog_axis = axis
        self._moving_axis, self._rest_polls = axis, 0
        self._runner.run_urgent(
            lambda: self._service.jog(velocity_mm_s, axis=axis),
            on_error=lambda e: self._report(tr("msg.jog_failed"), e),
        )
        return True

    def jog_stop(self) -> None:
        self._stops += 1
        axis, self._jog_axis = self._jog_axis, None
        if axis is not None and self.is_connected:
            self._halt(axis)

    def _halt(self, axis: AxisName) -> None:
        self._runner.run_urgent(
            lambda: self._service.stop(axis=axis, wait=False),
            on_error=lambda e: self._report(tr("msg.stop_failed"), e),
        )

    # ------------------------------------------------------------ registers / raw Modbus

    def read_registers(
        self, registers: Sequence[RegisterInfo], on_done: Callable[[RegisterValues], None]
    ) -> None:
        """Read registers of the current axis (debug lane; allowed while a command runs)"""
        axis = self.current_axis

        def read() -> RegisterValues:
            return [(reg, self._read_register(axis, reg)) for reg in registers]

        self._runner.run_debug(
            read, on_done=on_done, on_error=lambda e: self._report(tr("msg.read_failed"), e)
        )

    def write_register(
        self, register: RegisterInfo, value: int, on_done: Callable[[int], None]
    ) -> None:
        """Write a register of the current axis, then read it back (on_done gets the read-back)"""
        axis = self.current_axis

        def write() -> int:
            slave = self._service.get_axis_config(axis).slave_id
            client = self._client()
            if register.size == 2:
                client.write_register_32bit(slave, register.address, value, signed=register.signed)
            else:
                client.write_register(slave, register.address, value & 0xFFFF)
            return self._read_register(axis, register)

        self._runner.run_debug(
            write, on_done=on_done, on_error=lambda e: self._report(tr("msg.write_failed"), e)
        )

    def modbus(
        self,
        task: Callable[[ModbusClient], object],
        on_done: Callable[[object], None],
        on_error: Callable[[Exception], None],
    ) -> None:
        """Run a raw Modbus request (Modbus console) on the debug lane"""
        self._runner.run_debug(lambda: task(self._client()), on_done=on_done, on_error=on_error)

    def _client(self) -> ModbusClient:
        client = self._service.get_modbus_client()
        if client is None:
            raise RuntimeError(tr("msg.not_connected"))
        return client

    def _read_register(self, axis: AxisName, register: RegisterInfo) -> int:
        slave = self._service.get_axis_config(axis).slave_id
        client = self._client()
        if register.size == 2:
            return client.read_register_32bit(slave, register.address, signed=register.signed)
        value = client.read_register(slave, register.address)
        if register.signed and value & 0x8000:
            value -= 0x10000
        return value

    # ------------------------------------------------------------ status polling

    def _poll(self) -> None:
        if not self.is_connected:
            return
        axis = self.current_axis
        # The axis last told to move is watched too, when it is not the one
        # shown: that is how its coming to rest is seen
        watched = self._moving_axis if self._moving_axis != axis else None

        def read() -> Tuple[AxisName, AxisStatus, object]:
            status = self._service.get_axis_status(axis)
            other: object = None
            if watched is not None:
                # In its own try, and with one attempt: the watched axis going
                # silent must not cost the selected axis its status, nor slow it
                client = self._service.get_modbus_client()
                try:
                    if client is not None:
                        with client.attempts(1):
                            other = self._service.get_axis_status(watched)
                except Exception as e:  # noqa: BLE001 - a silent axis is simply not seen
                    other = e
            return axis, status, other

        self._runner.poll(read, on_done=self._polled, on_error=self._poll_failed)

    def _polled(self, result: Tuple[AxisName, AxisStatus, object]) -> None:
        axis, status, other = result
        if not self.is_connected:
            return  # disconnected meanwhile
        # A Stop target that misses its reads stays the target: it may be
        # travelling and answer the stop, or answer again in a moment
        for seen in (status, other):
            if isinstance(seen, AxisStatus):
                self._note_rest(seen)
        if axis != self.current_axis:
            return  # stale: the axis was switched meanwhile
        if self._poll_failures:
            logger.info("Status reads recovered")
            self._poll_failures = 0
        self.status_updated.emit(status)

    def _note_rest(self, status: AxisStatus) -> None:
        """Release the Stop target once it has been seen at rest REST_POLLS times in a row"""
        axis = self._moving_axis
        if axis is None or status.axis != axis:
            return
        commanded = self._jog_axis == axis or (self._runner.busy and self._command_axis == axis)
        # 606Ch is in whole rpm: under 1 rpm reads 0
        one_rpm = abs(self._service.get_axis_config(axis).rpm_to_mm_s(1.0))
        if commanded or abs(status.velocity_mm_s) >= one_rpm:
            self._rest_polls = 0
            return
        self._rest_polls += 1
        if self._rest_polls >= self.REST_POLLS:
            self._moving_axis = None

    def _poll_failed(self, error: Exception) -> None:
        if not self.is_connected:
            return  # disconnected while the read was in flight
        self._poll_failures += 1
        if self._poll_failures == 1:
            logger.warning(f"Status read failed: {error}")
        self.status_failed.emit(str(error))

    # ------------------------------------------------------------ helpers

    def _command(
        self,
        task: Callable[[], object],
        failure: str,
        on_done: Optional[Callable[[Any], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
    ) -> bool:
        """Run a command on the command lane; False (with a notice) if one is running"""

        def failed(error: Exception) -> None:
            self._report(failure, error)
            if on_error is not None:
                on_error(error)

        if not self._runner.run(task, on_done=on_done, on_error=failed):
            self.notice.emit("error", tr("msg.busy"))
            return False
        self._command_axis = self._service.current_axis
        return True

    def _motion(
        self,
        axis: AxisName,
        task: Callable[[], object],
        failure: str,
        on_done: Optional[Callable[[Any], None]] = None,
    ) -> bool:
        """
        A command that moves an axis. The axis becomes the Stop target, and a
        Stop pressed before the command thread has begun the task cancels it:
        the library only sees a stop that arrives once its call has started.
        """
        stops = self._stops

        def unless_stopped() -> object:
            if self._stops != stops:
                raise MotionInterruptedError("Motion stopped")
            return task()

        if not self._command(unless_stopped, failure, on_done=on_done):
            return False
        self._moving_axis, self._rest_polls = axis, 0
        return True

    def _report(self, failure: str, error: Exception) -> None:
        if isinstance(error, MotionInterruptedError):
            self.notice.emit("info", str(error))  # stopped by the user
        else:
            logger.error(f"{failure}: {error}")
            self.notice.emit("error", f"{failure}: {error}")

    def shutdown(self, stop_motion: bool = True) -> None:
        """
        Close down for exit: stop a running command, stop polling, halt the
        axes and wait for them to come to rest, disable them (engaging
        brakes), disconnect. An axis that was not seen at rest is left
        enabled and halted: disabling it would take its holding torque away
        while it may still be travelling.
        """
        if self._runner.busy and stop_motion:
            self.stop()
            if not self._runner.wait_idle(10.0):
                logger.warning("Drive command still running at exit")
        self._poll_timer.stop()
        self._runner.wait_idle(3.0)
        self._runner.shutdown()
        if self._service.is_connected:
            unsettled: List[AxisName] = []
            if stop_motion:
                # Halt first, and see every axis at rest: a jog is not a
                # running command, and nothing above has stopped one. A drive
                # must not be disabled while its axis is travelling.
                first = self.active_axis()
                axes = [first] + [a for a in self._service.connected_axes if a != first]
                unsettled = stop_and_drain(self._service, axes, limit=self.DRAIN_LIMIT_S)
            for axis in self._service.connected_axes:
                if axis in unsettled:
                    logger.warning(f"Axis {axis.value} was not seen at rest: left enabled")
                    continue
                try:
                    self._service.disable(axis)
                except Exception as e:
                    logger.warning(f"Disabling axis {axis.value} on exit failed: {e}")
            try:
                self._service.disconnect()
            except Exception as e:
                logger.warning(f"Disconnecting on exit failed: {e}")
