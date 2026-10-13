"""
Tilt Controller

Runs the T5 tilt bring-up (spec section 10): a read-only connection, Apply
with its read-back check and the motion lock, the commissioning writes
(address, Save, Set zero), raw registers, motion and the log.

One DriveRunner: commands on the command lane; Stop, Disable, Reset alarm and
jog on the urgent lane; Record on the debug lane; readings on the poll lane.

Beyond the lanes:
- Motion permission (Apply) is revoked before anything changes the drive's
  configuration and restored only after the read-back passes; a failed poll
  (lost communication) revokes it too.
- Configuration changes wait until motion has stopped: no urgent motion task
  pending, no jog that has not been confirmed stopped, and the drive
  stationary when the write happens.
- Disconnect and shutdown share one procedure (stop_and_drain): Halt, confirm
  standstill, wait for every lane; only then is the port closed.
- Standstill is judged by position: 606Ch is whole rpm, and every tilt speed
  is below 1 rpm (1 °/s = 0.17 rpm).
"""

import logging
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from servo_service import AxisConfig, DriveState, PortInfo, ServoService
from servo_service.motor_control import MotionInterruptedError, MotorError
from servo_service.serial_comm import PortScanner
from servo_service.simulation import SIMULATOR_PORT

from .i18n import tr
from .runner import DriveRunner
from .tilt_model import (
    T5,
    T5_ADDRESS,
    ApplyRefused,
    Identity,
    Reading,
    apply_checks,
    apply_refusal,
    is_stationary,
    read_identity,
    read_reading,
    readback_mismatches,
    record_row,
    tilt_config,
    wait_for_standstill,
    write_csv,
)

logger = logging.getLogger(__name__)

# Apply's values that motion changes: every move and jog writes its speed to
# 6081h, so the check after a raw write leaves it out (as it does the drive limits)
CHANGED_BY_MOTION = ("PROFILE_VELOCITY",)

DoneCallback = Callable[[Any], None]
ErrorCallback = Callable[[Exception], None]


class ConnectCancelled(Exception):
    """A connection finished after shutdown began; its port was closed again"""


class TiltController(QObject):
    """Owns the T5 ServoService of the bring-up window"""

    connected_changed = pyqtSignal(bool)
    busy_changed = pyqtSignal(bool)
    motion_changed = pyqtSignal(bool)  # motion_active
    draining_changed = pyqtSignal(bool)  # draining
    applied_changed = pyqtSignal(object)  # None, "open" or "final"
    identity_read = pyqtSignal(object)  # Identity
    reading_updated = pyqtSignal(object)  # Reading
    reading_failed = pyqtSignal(str)
    register_read = pyqtSignal(int, int)  # address, value
    recorded = pyqtSignal(object)  # the log row (dict)
    zero_set = pyqtSignal()
    notice = pyqtSignal(str, str)  # level ("info" / "error"), text

    POLL_INTERVAL_MS = 200
    STOP_CONFIRM_S = 3.0  # Halt must bring the axis to rest within this
    DRAIN_TIMEOUT_S = 8.0  # every lane must finish within this

    def __init__(self, simulate: bool = False, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._simulate = simulate
        self._service: Optional[ServoService] = None
        self._address = T5_ADDRESS
        self._identity: Optional[Identity] = None
        self._applied: Optional[str] = None
        self._applied_config: Optional[AxisConfig] = None
        self._rows: List[Dict[str, object]] = []
        self._closing = False  # shutdown() has begun: final
        self._draining = False  # a drain is running or holds the controller (public: draining)
        self._drain_running = False  # stop_and_drain() / close_port() owns a drain right now
        self._drain_halted: List[bool] = []  # the running drain's Halt result
        self._moving = False  # a jog started and not yet confirmed stopped
        self._motion_pending = 0  # urgent motion tasks submitted, not yet finished
        self._stop_confirmed: Optional[bool] = None  # result of the last stop_and_drain()
        self._scanner = PortScanner()
        self._runner = DriveRunner(self)
        self._runner.busy_changed.connect(self.busy_changed.emit)
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll)

    # ------------------------------------------------------------ state

    @property
    def simulate(self) -> bool:
        return self._simulate

    @property
    def service(self) -> Optional[ServoService]:
        return self._service

    @property
    def is_connected(self) -> bool:
        return self._service is not None and self._service.is_connected

    @property
    def busy(self) -> bool:
        """A command (command lane) is running"""
        return self._runner.busy

    @property
    def motion_active(self) -> bool:
        """An urgent motion task is pending, or a jog has not been confirmed stopped"""
        return self._moving or self._motion_pending > 0

    @property
    def draining(self) -> bool:
        """
        A drain is running, or holds the controller until resume() or a
        disconnect (the address change holds it until it disconnects): new
        work, Apply and Disconnect are refused
        """
        return self._draining

    @property
    def stop_confirmed(self) -> Optional[bool]:
        """Result of the last stop_and_drain() (None: none since the last close_port())"""
        return self._stop_confirmed

    @property
    def address(self) -> int:
        return self._address

    @property
    def applied(self) -> Optional[str]:
        return self._applied

    @property
    def identity(self) -> Optional[Identity]:
        return self._identity

    @property
    def rows(self) -> List[Dict[str, object]]:
        return list(self._rows)

    def ports(self) -> List[PortInfo]:
        ports = self._scanner.scan_ports()
        if self._simulate:
            ports.insert(0, PortInfo(device=SIMULATOR_PORT, description=tr("sim.port"), hwid=""))
        return ports

    # ------------------------------------------------------------ connection

    def open_port(self, port: str, address: int, baudrate: int = 115200) -> bool:
        """Connect read-only (spec 10, rule 1): nothing is written"""
        if self._closing or self._draining or self.is_connected or self._runner.busy:
            return False
        service = ServoService(axis_configs={T5: tilt_config(address)})
        service.current_axis = T5

        def connect() -> Identity:
            service.connect(port, baudrate, initialize=False)
            try:
                identity = read_identity(service.get_motor(T5))
            except Exception:
                service.disconnect()
                raise
            if self._closing:  # shutdown began while connecting: do not leave the port open
                service.disconnect()
                raise ConnectCancelled(tr("tilt.connect_cancelled"))
            return identity

        def connected(identity: Identity) -> None:
            if self._closing:
                service.disconnect()
                return
            self._service, self._address = service, address
            self._set_applied(None)
            self._set_identity(identity)
            self._poll_timer.start(self.POLL_INTERVAL_MS)
            self.connected_changed.emit(True)

        return self._runner.run(
            connect, connected, lambda e: self._report(tr("msg.connect_failed"), e)
        )

    def stop_and_drain(self) -> bool:
        """
        Halt, confirm the axis is at rest, and wait until every lane has
        finished. Polling stays stopped and new work is refused until resume()
        or a disconnect. True only if the stop was confirmed (or there is no
        connection) and every task finished in time.

        Not re-entrant: a call made while a drain is running (from an event
        processed while it waits) takes nothing over; it waits for the same
        tasks and reports that drain's halt.
        """
        if self._drain_running:
            drained = self._runner.wait_idle(self.DRAIN_TIMEOUT_S)
            return drained and self._drain_halted == [True]
        self._drain_running = True
        try:
            return self._drain()
        finally:
            self._drain_running = False

    def resume(self) -> None:
        """Undo stop_and_drain() when the caller decided not to disconnect (no-op while one runs)"""
        if not self._drain_running:
            self._release()

    def close_port(self, force: bool = False) -> bool:
        """
        Disconnect: stop_and_drain(), then close the port. If the stop is not
        confirmed the drive stays connected (unless force) and the user is told.
        Refused (False, nothing changed) while draining: during a drain, or
        while one holds the controller.
        """
        if self._closing or self._draining or self._drain_running or not self.is_connected:
            return False
        self._drain_running = True  # owned until the port is closed or the drain given back
        try:
            self._stop_confirmed = None
            confirmed = self._drain()
            if self._closing or not self.is_connected:
                return not self.is_connected  # shutdown() ran during the drain and closed it
            if confirmed or force:
                self._disconnect_now()
                return True
        finally:
            self._drain_running = False
        # Given back before the notice, so the window can offer close_port(force=True) from it
        self._release()
        self.notice.emit("error", tr("tilt.stop_unconfirmed"))
        return False

    def shutdown(self, stop_motion: bool = True) -> bool:
        """
        Final: refuse new work, halt and drain (stop_motion) or only drain, close
        the port, end the worker threads. Returns whether that was confirmed; the
        window asks the user before calling it when stop_and_drain() failed. A
        connection that completes after this point closes itself again. Called
        while a drain is running, it waits for that drain's tasks, then closes.
        """
        if self._closing:
            return bool(self._stop_confirmed)
        self._closing = True
        if stop_motion or self._drain_running:
            ok = self.stop_and_drain()
        else:
            self._poll_timer.stop()
            ok = self._runner.wait_idle(self.DRAIN_TIMEOUT_S)
        if not ok:
            logger.warning("Shutdown: the stop was not confirmed or tasks are still running")
        if self.is_connected:
            self._disconnect_now()
        self._runner.shutdown()
        return ok

    def _drain(self) -> bool:
        """The work of stop_and_drain(), for the call that owns the drain"""
        was_draining, self._draining = self._draining, True  # before any signal: refuse work
        self._poll_timer.stop()
        halted: List[bool] = []
        self._drain_halted = halted
        if self.is_connected:

            def failed(error: Exception) -> None:
                logger.warning(f"Stop not confirmed: {error}")
                halted.append(False)

            self._submit_motion(
                self._halt_task(self._require_service()), lambda _: halted.append(True), failed
            )
        else:
            halted.append(True)
        if not was_draining and self._draining:  # (a shutdown inside may have closed already)
            self.draining_changed.emit(True)
        drained = self._runner.wait_idle(self.DRAIN_TIMEOUT_S)
        self._stop_confirmed = drained and halted == [True]
        if self._stop_confirmed:
            self._set_moving(False)
        return self._stop_confirmed

    def _release(self) -> None:
        """End the hold of a drain: accept work and poll again"""
        self._set_draining(False)
        if self.is_connected and not self._closing:
            self._poll_timer.start(self.POLL_INTERVAL_MS)

    def _disconnect_now(self) -> None:
        """Close the port, then publish that (closed first, so no slot finds it open)"""
        self._poll_timer.stop()
        try:
            self._require_service().disconnect()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Disconnect failed: {e}")
        self._set_applied(None)
        self._set_moving(False)
        self._set_draining(False)
        self.connected_changed.emit(False)

    # ------------------------------------------------------------ Apply and commissioning

    def apply(self, final: bool) -> bool:
        """Write the T5 settings (open or final drive limits), read them back, unlock motion"""
        if not self._config_allowed():
            return False
        if self._address != T5_ADDRESS:
            self.notice.emit("error", tr("tilt.apply_address", address=T5_ADDRESS))
            return False
        config = tilt_config(self._address, open_limits=not final)
        service = self._require_service()
        self._set_applied(None)  # revoked before the configuration changes

        def apply() -> Tuple[Identity, List[str]]:
            motor = service.get_motor(T5)
            refusal = apply_refusal(read_reading(motor), read_identity(motor), config)
            if refusal:
                raise ApplyRefused(refusal)
            if not is_stationary(motor):  # by position: 606Ch = 0 below 1 rpm (rule 5)
                raise ApplyRefused(tr("tilt.refuse_moving"))
            service.initialize_motor_parameters(T5, verbose=False, config=config)
            return read_identity(motor), readback_mismatches(motor, apply_checks(config))

        def applied(result: Tuple[Identity, List[str]]) -> None:
            identity, mismatches = result
            self._set_identity(identity)
            if mismatches:
                self.notice.emit(
                    "error", tr("tilt.readback_failed", registers="\n".join(mismatches))
                )
                return
            self._applied_config = config
            self._set_applied("final" if final else "open")
            self.notice.emit("info", tr("tilt.applied_final" if final else "tilt.applied_open"))

        return self._runner.run(apply, applied, lambda e: self._report(tr("tilt.apply_failed"), e))

    def change_address(self) -> bool:
        """
        Store address 5 and save (the window asks first), then disconnect; the
        drive needs a power cycle. The drain comes first, here: the callback
        then closes the port directly, because stop_and_drain() processes events
        while it waits and must not run nested in a runner callback (that can
        swallow the wake-up of an outer event loop).
        """
        if not self._config_allowed():
            return False
        if self._address == T5_ADDRESS:
            self.notice.emit("info", tr("tilt.address_already", address=T5_ADDRESS))
            return False
        service = self._require_service()
        self._set_applied(None)
        confirmed = self.stop_and_drain()  # polling stays stopped, new work refused
        if self._closing or not self.is_connected:
            return False  # shutdown() ran during the drain
        if not confirmed:
            self.resume()
            self.notice.emit("error", tr("tilt.config_while_moving"))
            return False

        def change() -> None:
            motor = service.get_motor(T5)
            if not is_stationary(motor):  # by position, before any write (rule 5)
                raise ApplyRefused(tr("tilt.refuse_moving"))
            if motor.get_state() == DriveState.OPERATION_ENABLED:
                motor.disable()
            motor.set_slave_address(T5_ADDRESS)
            stored = motor.read_slave_address()
            if stored != T5_ADDRESS:
                raise MotorError(tr("tilt.address_not_stored", value=stored))
            motor.save_parameters()

        def changed(_: object) -> None:
            self.notice.emit("info", tr("tilt.address_changed", address=T5_ADDRESS))
            if self.is_connected:  # every lane was drained before, and nothing queued since
                self._disconnect_now()

        def failed(error: Exception) -> None:
            self.resume()
            self._report(tr("tilt.address_failed"), error)

        if not self._runner.run(change, changed, failed):
            self.resume()
            return False
        return True

    def save(self) -> bool:
        """Disable if enabled (the window asks first), then save to flash"""
        if not self._config_allowed():
            return False
        service = self._require_service()

        def save() -> None:
            motor = service.get_motor(T5)
            if motor.get_state() == DriveState.OPERATION_ENABLED:
                motor.disable()
            motor.save_parameters()

        return self._runner.run(
            save,
            lambda _: self.notice.emit("info", tr("msg.saved")),
            lambda e: self._report(tr("msg.save_failed"), e),
        )

    def set_zero(self) -> bool:
        """Method 35 after the library's checks; the drive stays enabled (spec 10, rule 9)"""
        if not self._motion_allowed():
            return False
        if self.motion_active:
            self.notice.emit("error", tr("tilt.config_while_moving"))
            return False
        service = self._require_service()

        def done(_: object) -> None:
            self.record(tr("tilt.zero_note"))
            self.zero_set.emit()

        return self._command(lambda: service.set_home_position(T5), tr("tilt.zero_failed"), done)

    # ------------------------------------------------------------ motion

    def enable(self) -> bool:
        if not self._motion_allowed():
            return False
        service = self._require_service()
        return self._command(lambda: service.enable(T5), tr("msg.enable_failed"))

    def move_to(self, degrees: float, speed: float) -> bool:
        if not self._motion_allowed():
            return False
        service = self._require_service()
        return self._command(
            lambda: service.move_to(degrees, speed, axis=T5), tr("msg.move_failed")
        )

    def move_by(self, degrees: float, speed: float) -> bool:
        if not self._motion_allowed():
            return False
        service = self._require_service()
        return self._command(
            lambda: service.move_by(degrees, speed, axis=T5), tr("msg.move_failed")
        )

    def jog_start(self, speed: float) -> bool:
        """Jog toward a stroke end; motion stays active until a stop is confirmed"""
        if not self._motion_allowed():
            return False
        service = self._require_service()
        self._set_moving(True)
        self._submit_motion(
            lambda: service.jog(speed, axis=T5),
            lambda _: None,
            lambda e: self._report(tr("msg.jog_failed"), e),
        )
        return True

    def jog_stop(self) -> None:
        self.stop()

    def stop(self) -> None:
        """Halt and confirm standstill; always available while connected"""
        if not self.is_connected or self._closing or self._draining:
            return
        self._submit_motion(
            self._halt_task(self._require_service()),
            lambda _: self._set_moving(False),
            lambda e: self._report(tr("msg.stop_failed"), e),
        )

    def disable(self) -> None:
        """Always available while connected; urgent lane, so never behind a command"""
        if not self.is_connected or self._closing or self._draining:
            return
        service = self._require_service()
        self._submit_motion(
            lambda: service.disable(T5),
            lambda _: self._set_moving(False),
            lambda e: self._report(tr("msg.disable_failed"), e),
        )

    def reset_alarm(self) -> None:
        """Bring the drive to a disabled state, then reset_alarm(); the result goes to the log"""
        if not self.is_connected or self._closing or self._draining:
            return
        service = self._require_service()

        def reset() -> Tuple[int, int]:
            motor = service.get_motor(T5)
            state = motor.get_state()
            if state == DriveState.OPERATION_ENABLED:
                motor.disable()
            elif state == DriveState.QUICK_STOP_ACTIVE:
                motor.disable_voltage()
            return motor.reset_alarm()

        def done(result: Tuple[int, int]) -> None:
            self._set_moving(False)
            status_word, code = result
            self.record(tr("tilt.reset_note", status=f"0x{status_word:04X}", code=f"0x{code:04X}"))

        self._submit_motion(reset, done, lambda e: self._report(tr("tilt.reset_failed"), e))

    def _halt_task(self, service: ServoService) -> Callable[[], None]:
        """Halt, then wait until the position stops changing (a disabled drive is not driven)"""

        def halt() -> None:
            service.stop(axis=T5, wait=False)
            motor = service.get_motor(T5)
            if motor.get_state() != DriveState.OPERATION_ENABLED:
                return
            if not wait_for_standstill(motor, self.STOP_CONFIRM_S):
                raise MotorError(tr("tilt.stop_timeout", seconds=self.STOP_CONFIRM_S))

        return halt

    # ------------------------------------------------------------ raw registers

    def read_register(self, address: int, size: int, signed: bool = False) -> bool:
        if not self._ready():
            return False
        service = self._require_service()
        return self._command(
            lambda: service.get_motor(T5).read_raw(address, size, signed),
            tr("msg.read_failed"),
            lambda value: self.register_read.emit(address, value),
        )

    def write_register(self, address: int, size: int, value: int) -> bool:
        """
        Write one register while the axis is at rest, read it back, re-run the
        Apply check (drive limits and CHANGED_BY_MOTION excluded). Motion
        permission is revoked first and restored only if all of that succeeds.
        """
        if not self._config_allowed():
            return False
        service = self._require_service()
        prior, prior_config = self._applied, self._applied_config
        self._set_applied(None)

        def write() -> Tuple[int, Identity, List[str]]:
            motor = service.get_motor(T5)
            if not is_stationary(motor):
                raise ApplyRefused(tr("tilt.refuse_moving"))
            motor.write_raw(address, value, size)
            readback = motor.read_raw(address, size, signed=value < 0)
            checks = apply_checks(prior_config, include_limits=False) if prior_config else []
            checks = [check for check in checks if check.name not in CHANGED_BY_MOTION]
            return readback, read_identity(motor), readback_mismatches(motor, checks)

        def written(result: Tuple[int, Identity, List[str]]) -> None:
            readback, identity, mismatches = result
            self.register_read.emit(address, readback)
            self._set_identity(identity)
            if mismatches:
                self.notice.emit(
                    "error", tr("tilt.locked_after_write", registers="\n".join(mismatches))
                )
            elif prior is not None:
                self._applied_config = prior_config
                self._set_applied(prior)

        return self._runner.run(write, written, lambda e: self._report(tr("msg.write_failed"), e))

    # ------------------------------------------------------------ log

    def record(self, note: str) -> bool:
        """Append a fresh reading to the log (debug lane: allowed while a command runs)"""
        if self._closing or self._draining or not self.is_connected:
            return False
        service = self._require_service()
        address, applied = self._address, self._applied

        def read() -> Dict[str, object]:
            motor = service.get_motor(T5)
            return record_row(
                time.strftime("%H:%M:%S"),
                note,
                address,
                read_identity(motor),
                read_reading(motor),
                applied,
            )

        def recorded(row: Dict[str, object]) -> None:
            self._rows.append(row)
            self.recorded.emit(row)

        self._runner.run_debug(read, recorded, lambda e: self._report(tr("tilt.record_failed"), e))
        return True

    def export_csv(self, path: str) -> None:
        """Write the log; raises OSError if the file cannot be written"""
        with open(path, "w", newline="", encoding="utf-8") as stream:
            write_csv(self._rows, stream)

    # ------------------------------------------------------------ internals

    def _require_service(self) -> ServoService:
        assert self._service is not None
        return self._service

    def _ready(self) -> bool:
        if self._closing or self._draining:
            return False
        if not self.is_connected:
            self.notice.emit("error", tr("msg.not_connected"))
            return False
        if self._runner.busy:
            self.notice.emit("error", tr("msg.busy"))
            return False
        return True

    def _motion_allowed(self) -> bool:
        if not self._ready():
            return False
        if self._applied is None:
            self.notice.emit("error", tr("tilt.locked"))
            return False
        return True

    def _config_allowed(self) -> bool:
        if not self._ready():
            return False
        if self.motion_active:
            self.notice.emit("error", tr("tilt.config_while_moving"))
            return False
        return True

    def _command(
        self, task: Callable[[], Any], failure: str, on_done: Optional[DoneCallback] = None
    ) -> bool:
        if not self._ready():
            return False
        return self._runner.run(task, on_done, lambda e: self._report(failure, e))

    def _submit_motion(
        self, task: Callable[[], Any], on_done: DoneCallback, on_error: ErrorCallback
    ) -> None:
        """An urgent-lane task that counts as motion until it has finished"""
        self._motion_pending += 1

        def done(result: Any) -> None:
            self._motion_pending -= 1
            on_done(result)
            self.motion_changed.emit(self.motion_active)

        def failed(error: Exception) -> None:
            self._motion_pending -= 1
            on_error(error)
            self.motion_changed.emit(self.motion_active)

        self._runner.run_urgent(task, done, failed)
        self.motion_changed.emit(True)  # after queueing: a slot run by it finds the task queued

    def _set_moving(self, moving: bool) -> None:
        if moving != self._moving:
            self._moving = moving
            self.motion_changed.emit(self.motion_active)

    def _set_draining(self, draining: bool) -> None:
        if draining != self._draining:
            self._draining = draining
            self.draining_changed.emit(draining)

    def _set_applied(self, applied: Optional[str]) -> None:
        if applied is None:
            self._applied_config = None
        if applied != self._applied:
            self._applied = applied
            self.applied_changed.emit(applied)

    def _set_identity(self, identity: Identity) -> None:
        self._identity = identity
        self.identity_read.emit(identity)

    def _poll(self) -> None:
        if not self.is_connected or self._draining:
            return
        service = self._require_service()

        def read() -> Reading:
            return read_reading(service.get_motor(T5))

        self._runner.poll(read, self.reading_updated.emit, self._poll_failed)

    def _poll_failed(self, error: Exception) -> None:
        """Lost communication: report it and revoke motion permission"""
        self.reading_failed.emit(str(error))
        if self._applied is not None and not self._closing:
            self._set_applied(None)
            self.notice.emit("error", tr("tilt.locked_lost", error=error))

    def _report(self, failure: str, error: Exception) -> None:
        if self._closing:  # the window is closing: no message boxes on it
            logger.info(f"{failure}: {error}")
            return
        if isinstance(error, MotionInterruptedError):
            self.notice.emit("info", str(error))
            return
        logger.error(f"{failure}: {error}")
        self.notice.emit("error", f"{failure}: {error}")
