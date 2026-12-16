"""
Stage Controller

Drives several axes of one bus at the same time (the 3-axis stage: X1, Y2,
Z3). Each axis has its own DriveRunner, so one axis can home while another
moves; stops, quick stops and jogs use the axis' urgent lane and never wait
behind a running command. Results come back to the GUI thread as signals.
"""

import logging
from functools import partial
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from servo_service import AxisConfig, AxisName, AxisStatus, ModbusError, PortInfo, ServoService
from servo_service.motor_control import MotionInterruptedError
from servo_service.rigs import XYG321A_AXES
from servo_service.simulation import SIMULATOR_PORT

from .i18n import tr
from .runner import DriveRunner

logger = logging.getLogger(__name__)

STAGE_AXES = (AxisName.X1, AxisName.Y2, AxisName.Z3)


class StageController(QObject):
    """Connects to the bus and runs every axis' drive calls off the GUI thread"""

    connected_changed = pyqtSignal(bool)
    online_changed = pyqtSignal(object, bool)  # axis, answers on the bus
    busy_changed = pyqtSignal(object, bool)  # axis, a command (move, homing, ...) is running
    status_updated = pyqtSignal(object)  # AxisStatus
    status_failed = pyqtSignal(object)  # axis whose status read failed
    notice = pyqtSignal(str, str)  # level ("info" / "error"), text

    POLL_INTERVAL_MS = 200  # three axes share the bus
    # An axis that misses this many status reads in a row is taken offline: it
    # leaves the poll, and Stop All no longer waits for it. It is then asked
    # once every PROBE_INTERVAL_MS whether it is back.
    MISSED_POLLS_OFFLINE = 2
    PROBE_INTERVAL_MS = 2000
    CONNECT_WAIT_S = 15.0  # at shutdown: how long to wait for a connect that is running

    def __init__(
        self,
        axes: Sequence[AxisName] = STAGE_AXES,
        service: Optional[ServoService] = None,
        simulate: bool = False,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self.axes: List[AxisName] = list(axes)
        configs = {axis: XYG321A_AXES[axis] for axis in self.axes}
        self._service = service if service is not None else ServoService(axis_configs=configs)
        self._simulate = simulate
        self._bus = DriveRunner(self)  # connect / disconnect
        self._runners: Dict[AxisName, DriveRunner] = {}
        for axis in self.axes:
            runner = DriveRunner(self)
            runner.busy_changed.connect(lambda busy, a=axis: self.busy_changed.emit(a, busy))
            self._runners[axis] = runner
        self._online: Dict[AxisName, bool] = {axis: False for axis in self.axes}
        self._missed: Dict[AxisName, int] = {axis: 0 for axis in self.axes}
        # Axes that have answered on this connection. One that was taken
        # offline since may still be moving, and may hear a stop: offline
        # decides who is polled and who may be commanded, never who is stopped.
        self._answered: Dict[AxisName, bool] = {axis: False for axis in self.axes}
        # Stop and E-stop presses per axis: a command not yet begun gives up
        self._stops: Dict[AxisName, int] = {axis: 0 for axis in self.axes}
        # Kept on the GUI thread. Asking the service takes the serial port's
        # lock, which a request holds while it waits for its reply.
        self._connected = False
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll)
        self._probe_timer = QTimer(self)
        self._probe_timer.timeout.connect(self._probe_offline_axes)
        self._home_queue: List[List[AxisName]] = []
        self._closing = False  # shutdown() has begun

    # ------------------------------------------------------------ state

    @property
    def service(self) -> ServoService:
        return self._service

    @property
    def simulate(self) -> bool:
        return self._simulate

    @property
    def is_connected(self) -> bool:
        """Whether the port is open, as of the last connect or disconnect that finished"""
        return self._connected

    def is_online(self, axis: AxisName) -> bool:
        return self.is_connected and self._online[axis]

    def has_answered(self, axis: AxisName) -> bool:
        """
        Whether the axis has answered on this connection: it can be sent a
        stop. An axis whose set-up was refused never came online, yet its
        drive answers, and may be moving (a program that was killed left it).
        """
        if not self.is_connected:
            return False
        if self._answered[axis]:
            return True
        try:
            return self._service.get_motor(axis).has_answered
        except Exception:  # noqa: BLE001 - no motor for it on this connection
            return False

    def is_busy(self, axis: AxisName) -> bool:
        return self._runners[axis].busy

    @property
    def any_busy(self) -> bool:
        return self._bus.busy or any(r.busy for r in self._runners.values())

    def config(self, axis: AxisName) -> AxisConfig:
        return self._service.get_axis_config(axis)

    def ports(self) -> List[PortInfo]:
        ports = self._service.get_available_ports()
        if self._simulate:
            ports.insert(0, PortInfo(device=SIMULATOR_PORT, description=tr("sim.port"), hwid=""))
        return ports

    # ------------------------------------------------------------ connection

    def open_port(self, port: str, baudrate: int = 115200) -> bool:
        """Connect and check which axes answer (writing each one's parameters)"""
        if self.is_connected or self._bus.busy:
            return False

        def connect() -> Tuple[Dict[AxisName, bool], Dict[AxisName, str]]:
            service = self._service
            # Open the port only: a stage with an axis unplugged is still usable,
            # so each axis is probed and set up here, and one that fails stays offline
            service.connect(port, baudrate, axes=())
            online: Dict[AxisName, bool] = {}
            failed: Dict[AxisName, str] = {}  # answers, but its parameters were not written
            for axis in self.axes:
                online[axis] = False
                if not service.verify_axis_connection(axis):
                    continue
                try:
                    service.initialize_motor_parameters(axis=axis, verbose=False)
                    online[axis] = True
                except Exception as e:  # noqa: BLE001 - keep this axis offline, say why
                    logger.error(f"Axis {axis.value}: {e}")
                    failed[axis] = str(e)
            if not any(online.values()) and not failed:
                service.disconnect(halt=False)
                raise RuntimeError("no axis answers on this port")
            return online, failed

        def connected(result: Tuple[Dict[AxisName, bool], Dict[AxisName, str]]) -> None:
            online, failed = result
            self._connected = True
            if self._closing:
                return  # the window was closed meanwhile: shutdown() disconnects
            for axis, ok in online.items():
                self._missed[axis] = 0
                self._set_online(axis, ok)
            self._poll_timer.start(self.POLL_INTERVAL_MS)
            self._probe_timer.start(self.PROBE_INTERVAL_MS)
            self.connected_changed.emit(True)
            missing = [a.value for a, ok in online.items() if not ok and a not in failed]
            if missing:
                self.notice.emit("error", tr("stage.no_answer", axes=", ".join(missing)))
            for axis, error in failed.items():
                self.notice.emit("error", tr("stage.init_failed", axis=axis.value, error=error))

        return self._bus.run(
            connect, connected, lambda e: self._report(tr("msg.connect_failed"), e)
        )

    def close_port(self) -> bool:
        if self.any_busy:
            self.notice.emit("error", tr("msg.busy"))
            return False
        self._poll_timer.stop()
        self._probe_timer.stop()

        def disconnected(_: object) -> None:
            self._connected = False
            for axis in self.axes:
                self._answered[axis] = False
                self._set_online(axis, False)
            self.connected_changed.emit(False)

        return self._bus.run(
            self._service.disconnect,
            disconnected,
            lambda e: self._report(tr("msg.disconnect_failed"), e),
        )

    def _set_online(self, axis: AxisName, online: bool) -> None:
        if online:
            self._answered[axis] = True
        if self._online[axis] != online:
            self._online[axis] = online
            self.online_changed.emit(axis, online)

    # ------------------------------------------------------------ per-axis commands

    def enable(self, axis: AxisName) -> bool:
        return self._command(axis, lambda: self._service.enable(axis), tr("msg.enable_failed"))

    def disable(self, axis: AxisName) -> bool:
        return self._command(axis, lambda: self._service.disable(axis), tr("msg.disable_failed"))

    def fault_reset(self, axis: AxisName) -> bool:
        return self._command(
            axis, lambda: self._service.fault_reset(axis), tr("msg.fault_reset_failed")
        )

    def home(self, axis: AxisName, on_done: Optional[Callable[[], None]] = None) -> bool:
        return self._command(
            axis,
            self._unless_stopped(axis, lambda: self._service.home(axis)),
            tr("msg.home_failed"),
            on_done=(lambda _: on_done()) if on_done else None,
        )

    def move_to(self, axis: AxisName, position_mm: float, velocity_mm_s: float) -> bool:
        return self._command(
            axis,
            self._unless_stopped(
                axis, lambda: self._service.move_to(position_mm, velocity_mm_s, axis=axis)
            ),
            tr("msg.move_failed"),
        )

    def _unless_stopped(self, axis: AxisName, task: Callable[[], object]) -> Callable[[], object]:
        """
        `task`, cancelled if Stop is pressed before the command thread has
        begun it: the library only sees a stop that arrives once its call has
        started
        """
        stops = self._stops[axis]

        def guarded() -> object:
            if self._stops[axis] != stops:
                raise MotionInterruptedError("Motion stopped")
            return task()

        return guarded

    # ------------------------------------------------------------ all axes

    def _online_axes(self) -> List[AxisName]:
        return [axis for axis in self.axes if self.is_online(axis)]

    def enable_all(self) -> None:
        for axis in self._online_axes():
            self.enable(axis)

    def disable_all(self) -> None:
        for axis in self._online_axes():
            self.disable(axis)

    def home_all(self) -> bool:
        """
        Home the axes group by group in the order of their home_order (Z lifts
        clear first), the axes of one group together. Refused when an axis
        that homes earlier than another does not answer: the later ones would
        move with it still down.
        """
        axes = self._online_axes()
        if not axes or any(self.is_busy(a) for a in axes):
            self.notice.emit("error", tr("msg.busy") if axes else tr("msg.not_connected"))
            return False

        def order(axis: AxisName) -> int:
            return self.config(axis).home_order

        last = max(order(a) for a in axes)
        missing = [a for a in self.axes if not self.is_online(a) and order(a) < last]
        if missing:
            names = ", ".join(a.value for a in missing)
            self.notice.emit("error", tr("stage.home_all_offline", axes=names))
            return False

        self._home_queue = [
            [a for a in axes if order(a) == value] for value in sorted({order(a) for a in axes})
        ]
        self._home_next_group()
        return True

    def _home_next_group(self) -> None:
        if not self._home_queue:
            return
        group = self._home_queue.pop(0)
        pending = set(group)

        def finished(axis: AxisName) -> None:  # only called when homing succeeded
            pending.discard(axis)
            if not pending:
                self._home_next_group()

        for axis in group:
            if not self.home(axis, on_done=partial(finished, axis)):
                self._home_queue = []
                return

    # ------------------------------------------------------------ stop / jog (urgent lanes)

    def stop(self, axis: AxisName) -> None:
        """
        Halt one axis (does not wait behind a running command). Sent to an
        axis that is offline too, if it has answered on this connection: it
        went offline for missing two polls, and may be moving and listening.
        """
        self._stops[axis] += 1
        if self.has_answered(axis):
            self._runners[axis].run_urgent(
                lambda: self._service.stop(axis=axis, wait=False),
                on_error=partial(self._stop_failed, axis),
            )

    def _stop_failed(self, axis: AxisName, error: Exception) -> None:
        if self._online[axis]:
            self._report(tr("msg.stop_failed"), error)
        else:  # known to be silent: it was sent the stop in case it hears it
            logger.warning(f"Axis {axis.value} is offline and did not take the stop: {error}")

    def _moving_first(self) -> List[AxisName]:
        """
        Every axis a stop is sent to, in the order it is sent: those running a
        command, then the other online ones, then the offline ones that have
        answered on this connection. Each has its own lane, so a silent one
        delays nobody.
        """

        def rank(axis: AxisName) -> int:
            if self.is_busy(axis):
                return 0
            return 1 if self._online[axis] else 2

        return sorted((a for a in self.axes if self.has_answered(a)), key=rank)

    def stop_all(self) -> None:
        self._home_queue = []
        for axis in self._moving_first():
            self.stop(axis)

    def quick_stop_all(self) -> None:
        """E-stop every axis at once, each on its own lane"""
        self._home_queue = []
        for axis in self.axes:
            self._stops[axis] += 1
        for axis in self._moving_first():
            self._runners[axis].run_urgent(
                partial(self._service.quick_stop, axis),
                on_error=partial(self._stop_failed, axis),
            )

    def jog_start(self, axis: AxisName, velocity_mm_s: float) -> bool:
        if self._closing or not self.is_online(axis) or self.is_busy(axis):
            return False
        self._runners[axis].run_urgent(
            lambda: self._service.jog(velocity_mm_s, axis=axis),
            on_error=lambda e: self._report(tr("msg.jog_failed"), e),
        )
        return True

    def jog_stop(self, axis: AxisName) -> None:
        self.stop(axis)

    # ------------------------------------------------------------ internals

    def _command(
        self,
        axis: AxisName,
        task: Callable[[], object],
        failure: str,
        on_done: Optional[Callable[[object], None]] = None,
    ) -> bool:
        if self._closing:  # shutdown() is waiting for the axes; start nothing new
            return False
        if not self.is_online(axis):
            self.notice.emit("error", tr("msg.not_connected"))
            return False
        if not self._runners[axis].run(task, on_done, lambda e: self._report(failure, e)):
            self.notice.emit("error", tr("stage.axis_busy", axis=axis.value))
            return False
        return True

    def _poll(self) -> None:
        for axis in self._online_axes():
            self._runners[axis].poll(
                partial(self._read_status, axis),
                partial(self._polled, axis),
                partial(self._poll_failed, axis),
            )

    def _read_status(self, axis: AxisName) -> AxisStatus:
        """One try: a missed poll is counted, not retried while the others wait for the bus"""
        client = self._service.get_modbus_client()
        if client is None:
            raise RuntimeError("not connected")
        with client.attempts(1):
            return self._service.get_axis_status(axis)

    def _polled(self, axis: AxisName, status: AxisStatus) -> None:
        self._missed[axis] = 0
        self.status_updated.emit(status)

    def _poll_failed(self, axis: AxisName, _error: Exception) -> None:
        self.status_failed.emit(axis)
        self._missed[axis] += 1
        if self._missed[axis] >= self.MISSED_POLLS_OFFLINE and self._online[axis]:
            self._set_online(axis, False)
            if not self._closing:
                self.notice.emit("error", tr("stage.axis_lost", axis=axis.value))

    def _probe_offline_axes(self) -> None:
        """Ask each offline axis, once, whether it answers; set it up again if it does"""
        if not self.is_connected or self._closing:
            return
        for axis in self.axes:
            if self._online[axis]:
                continue
            self._runners[axis].poll(
                partial(self._probe, axis),
                partial(self._probed, axis),
                partial(self._probe_failed, axis),
            )

    def _probe(self, axis: AxisName) -> bool:
        service = self._service
        client = service.get_modbus_client()
        if client is None:
            return False
        try:
            with client.attempts(1):
                service.get_motor(axis).read_status_word()
        except ModbusError:
            return False  # still silent: nothing to report
        # It answers. It may have been switched off and on, so set it up again;
        # the service has already forgotten that it was homed.
        service.initialize_motor_parameters(axis=axis, verbose=False)
        return True

    def _probe_failed(self, axis: AxisName, error: Exception) -> None:
        # It answers, but its set-up failed: it stays offline
        logger.error(f"Axis {axis.value} answers, but: {error}")

    def _probed(self, axis: AxisName, back: object) -> None:
        if back and not self._online[axis] and self.is_connected:
            self._missed[axis] = 0
            self._set_online(axis, True)
            self.notice.emit("info", tr("stage.axis_back", axis=axis.value))

    def _report(self, failure: str, error: Exception) -> None:
        if isinstance(error, MotionInterruptedError):
            if not self._closing:
                self.notice.emit("info", str(error))
            return
        logger.error(f"{failure}: {error}")
        if not self._closing:  # the window is closing: no message boxes on it
            self.notice.emit("error", f"{failure}: {error}")

    def shutdown(self, stop_motion: bool = True) -> None:
        """
        Stop polling, optionally halt every axis, disconnect, end the worker threads

        Waits for every lane, the urgent ones included, before disconnecting:
        otherwise the stops (and a jog's stop) could still be queued when the
        port closes, leaving the axes moving.
        """
        self._closing = True
        self._home_queue = []
        self._poll_timer.stop()
        self._probe_timer.stop()
        if self._bus.busy and not self._bus.wait_idle(self.CONNECT_WAIT_S):
            # A connect that is still running would open the port after this
            # has returned, with nobody left to close it
            logger.warning("A connect was still running at shutdown")
        if stop_motion and self.is_connected:
            self.stop_all()
        for runner in self._runners.values():
            if not runner.wait_idle(5):
                logger.warning("Drive tasks still running at shutdown")
        if self.is_connected:
            try:
                self._service.disconnect()
            except Exception as e:  # noqa: BLE001
                logger.warning(f"Disconnect failed: {e}")
            self._connected = False
            self._answered = {axis: False for axis in self.axes}
        for runner in (self._bus, *self._runners.values()):
            runner.shutdown()
