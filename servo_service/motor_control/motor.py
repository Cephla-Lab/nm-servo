"""
Motor control class

Provides a high-level control interface for the servo motor.
"""

import logging
import threading
import time
from dataclasses import dataclass
from typing import Callable, Iterable, Optional, Tuple

from ..errors import ServoError, ServoValueError
from ..modbus_rtu import ModbusClient, ModbusError, NoResponseError
from ..timing import Timing
from .fault_codes import describe_fault
from .profile import profile_duration
from .registers import (
    ControlWordBits,
    HomingMethod,
    OperationMode,
    RegisterDef,
    Registers,
    StatusWordBits,
)
from .state_machine import DriveState, StateMachine, decode_status_word, get_transition_path
from .tracking import HomingRun, HomingState, MotionState, MoveRun

logger = logging.getLogger(__name__)


def _to_signed16(value: int) -> int:
    """Interpret a raw 16-bit register value as two's-complement"""
    return value - 0x10000 if value & 0x8000 else value


class MotorError(ServoError):
    """Motor control error"""


class MotorStateError(MotorError):
    """Motor state error"""


class MotorFaultError(MotorStateError):
    """The drive is in Fault and was asked to enable; error_code is its 603Fh"""

    def __init__(self, message: str, error_code: int) -> None:
        super().__init__(message)
        self.error_code = error_code


class MotorTimeoutError(MotorError):
    """Motor operation timeout"""


class MotionInterruptedError(MotorStateError):
    """A move or homing run was ended by stop, quick stop, or the drive leaving Operation Enabled"""


class LimitSwitchError(MotorStateError):
    """A move was stopped by a limit switch (alarm 8614h); the drive stays enabled"""


class NotHomedError(MotorStateError):
    """An absolute move was asked of an axis that has not been homed on this connection"""


class MoveIncompleteError(MotorError):
    """The drive reported a move finished, but away from its target"""


class AxisConfigMismatchError(MotorError):
    """The drive is scaled differently (608Fh) from the axis configuration"""


LIMIT_SWITCH_ALARM = 0x8614  # 603Fh while a limit switch holds the axis (B06 table 8-1)


@dataclass
class MotorStatus:
    """Motor status data"""

    state: DriveState
    """Drive state"""

    status_word: int
    """Status word"""

    position: Optional[int]
    """Current position (user units)"""

    velocity: Optional[int]
    """Current velocity"""

    torque: Optional[int]
    """Current torque"""

    operation_mode: Optional[int]
    """Current operation mode"""

    is_target_reached: bool
    """Whether the target has been reached"""

    is_fault: bool
    """Whether a fault is present"""

    is_warning: bool
    """Whether a warning is present"""

    error_code: int
    """Error code"""


class Motor:
    """
    Servo motor control class

    Provides motor state control, motion control, and related functionality.
    """

    # Every other wait is a field of Timing (servo_service/timing.py)
    DEFAULT_STATE_TIMEOUT = Timing.state_timeout  # State transition timeout (seconds)
    DEFAULT_MOTION_TIMEOUT = 30.0  # Homing timeout when home() is given none (seconds)

    def __init__(
        self,
        modbus_client: ModbusClient,
        slave_id: int = 1,
        state_timeout: Optional[float] = None,
        motion_timeout: float = DEFAULT_MOTION_TIMEOUT,
        timing: Optional[Timing] = None,
    ) -> None:
        """
        Initialize motor control

        Args:
            modbus_client: Modbus client
            slave_id: Slave address
            state_timeout: State transition timeout (seconds); None takes the
                timing's state_timeout
            motion_timeout: Homing timeout when home() is given none (seconds).
                Moves do not use it: see _move_timeout.
            timing: How long to wait for the drive (default: Timing())
        """
        self._client = modbus_client
        self._slave_id = slave_id
        self._timing = timing if timing is not None else Timing()
        self._state_timeout = (
            state_timeout if state_timeout is not None else self._timing.state_timeout
        )
        self._motion_timeout = motion_timeout
        self._state_machine = StateMachine()
        # Held by every method that writes the control word, so that two
        # commands never interleave their writes: a stop that arrived during a
        # set-point handshake used to have its Halt cleared by the handshake's
        # next write. Reentrant, because stop() ends with a set-point of its own.
        self._command_lock = threading.RLock()
        # Counts stop requests and only goes up. A command reads it as it
        # begins (its token) and gives up when it reads another value. Nothing
        # clears it, so a stop cannot be missed the way a flag can.
        self._stop_seq = 0
        # Counts motion commands (set-points, homing runs); see stop()
        self._command_seq = 0
        self._seq_lock = threading.Lock()
        self._saving = False  # save_parameters() is waiting for the drive's flash
        self._answered = False  # the drive has answered a status read
        self._faults_seen = 0  # status reads that showed Fault
        # A drive seen enabled that is later found not enabled, without this
        # motor having switched it off, lost its power stage on its own: it
        # was switched off and on, or something else disabled it
        self._seen_enabled = False
        self._commanded_off = False
        self._drops_seen = 0
        # The move or the homing run under way, or the last one that ended well
        self._move_run: Optional[MoveRun] = None
        self._homing_run: Optional[HomingRun] = None
        self._homing_runs = 0
        self.arrival_tolerance: Optional[int] = None
        self.home_rest_distance: Optional[int] = None
        """
        Counts: a homing run that was not seen to begin is taken as done only
        if the axis has come to rest this close to its home position (607Ch).
        None: such a run is never taken as done.
        """
        """
        How far from its target an absolute move may end (counts). None: 20
        times the drive's position window (6067h), and at least 1000 counts.
        """
        self._brake_release_delay_ms = 0  # Brake release delay (ms)

    @property
    def slave_id(self) -> int:
        """Get the slave address"""
        return self._slave_id

    @property
    def is_connected(self) -> bool:
        """Whether the client is connected"""
        return self._client.is_connected

    # ==================== State reading ====================

    def read_status_word(self) -> int:
        """
        Read the status word

        Returns:
            Status word value
        """
        status_word = self._client.read_register(self._slave_id, Registers.STATUS_WORD.address)
        self._answered = True
        if status_word & StatusWordBits.FAULT:
            self._faults_seen += 1
        if decode_status_word(status_word) == DriveState.OPERATION_ENABLED:
            self._seen_enabled = True
        elif self._seen_enabled and not self._commanded_off:
            self._seen_enabled = False
            self._drops_seen += 1
        return status_word

    def reference_mark(self) -> Tuple[int, ...]:
        """
        A value that changes whenever the position this drive reports may have
        lost its meaning: a status read showed Fault; the drive was found no
        longer enabled without having been disabled through this object (it
        was switched off and on between two requests, say); or it left a
        whole request's worth of attempts unanswered. Compare two marks for
        equality; the numbers themselves mean nothing.

        It cannot see a drive that is switched off and on while it is
        disabled and nobody is talking to it. disable() and quick_stop() look
        at the drive before they switch it off, so a drive that lost its power
        while enabled is found by them too.
        """
        return (
            self._faults_seen,
            self._drops_seen,
            self._client.no_response_count(self._slave_id),
        )

    @property
    def has_answered(self) -> bool:
        """
        Whether the drive has answered a status read on this connection. Every
        command begins with one, so an axis that never answered was never
        commanded.
        """
        return self._answered

    def read_control_word(self) -> int:
        """
        Read the control word

        Returns:
            Control word value
        """
        return self._client.read_register(self._slave_id, Registers.CONTROL_WORD.address)

    def write_control_word(self, value: int) -> None:
        """
        Write the control word

        Args:
            value: Control word value
        """
        self._client.write_register(self._slave_id, Registers.CONTROL_WORD.address, value)

    def read_position(self) -> int:
        """
        Read the current position

        Returns:
            Position value (encoder units)
        """
        return self._client.read_register_32bit(
            self._slave_id, Registers.POSITION_ACTUAL_VALUE.address, signed=True
        )

    def read_velocity(self) -> int:
        """
        Read the actual velocity (606Ch)

        Returns:
            Motor speed in rpm (not user units/s)
        """
        return self._client.read_register_32bit(
            self._slave_id, Registers.VELOCITY_ACTUAL_VALUE.address, signed=True
        )

    def read_torque(self) -> int:
        """
        Read the current torque

        Returns:
            Torque value (0.1% of rated torque)
        """
        return _to_signed16(
            self._client.read_register(self._slave_id, Registers.TORQUE_ACTUAL_VALUE.address)
        )

    def read_operation_mode(self) -> int:
        """
        Read the current operation mode

        Returns:
            Operation mode value
        """
        # 6061h is an INT8 register
        return _to_signed16(
            self._client.read_register(self._slave_id, Registers.MODES_OF_OPERATION_DISPLAY.address)
        )

    def read_error_code(self) -> int:
        """
        Read the error code

        Returns:
            Error code
        """
        return self._client.read_register(self._slave_id, Registers.ERROR_CODE.address)

    def get_state(self) -> DriveState:
        """
        Get the current drive state

        Returns:
            Drive state
        """
        status_word = self.read_status_word()
        return self._state_machine.update(status_word)

    STATUS_FIELDS = ("state", "position", "velocity", "torque", "mode")

    def get_status(self, fields: Iterable[str] = STATUS_FIELDS) -> MotorStatus:
        """
        Get the motor status, or the parts of it that are asked for

        Each part costs requests on the bus, and a caller that polls several
        axes pays for them every time: "state" is two (the status word and the
        error code), the others one each.

        Args:
            fields: Any of "state", "position", "velocity", "torque", "mode".
                Default: all of them. "state" is always read.

        Returns:
            A MotorStatus instance; position, velocity, torque and
            operation_mode are None unless asked for
        """
        wanted = set(fields)
        unknown = wanted - set(self.STATUS_FIELDS)
        if unknown:
            raise ServoValueError(
                f"Unknown status field(s) {sorted(unknown)}; there are {self.STATUS_FIELDS}"
            )

        status_word = self.read_status_word()
        state = self._state_machine.update(status_word)

        # Always read the error code, not only when in a fault state.
        # This captures all errors, including warnings and historical faults.
        error_code = self.read_error_code()

        return MotorStatus(
            state=state,
            status_word=status_word,
            position=self.read_position() if "position" in wanted else None,
            velocity=self.read_velocity() if "velocity" in wanted else None,
            torque=self.read_torque() if "torque" in wanted else None,
            operation_mode=self.read_operation_mode() if "mode" in wanted else None,
            is_target_reached=bool(status_word & StatusWordBits.TARGET_REACHED),
            # A non-zero error code alone may be a warning; the fault bit decides
            is_fault=bool(status_word & StatusWordBits.FAULT),
            is_warning=bool(status_word & StatusWordBits.WARNING),
            error_code=error_code,
        )

    # ==================== State control ====================

    def enable(self, timeout: Optional[float] = None, reset_fault: bool = False) -> None:
        """
        Enable the motor

        Transitions the motor to the Operation Enabled state. A drive in Fault
        is refused: the fault is the caller's to look at and reset.

        Args:
            timeout: Timeout (seconds)
            reset_fault: Reset a drive that is in Fault, then enable it

        Raises:
            MotorFaultError: The drive is in Fault (and reset_fault is False)
            MotorStateError: State transition failed
            MotorTimeoutError: Timed out
        """
        if timeout is None:
            timeout = self._state_timeout

        with self._command_lock:
            if self._saving:
                raise MotorStateError(
                    "Parameters are being saved to the drive's flash; enable when the save is over"
                )
            current_state = self.get_state()
            logger.info(f"Enabling motor (current state: {current_state.value})")
            if current_state != DriveState.OPERATION_ENABLED:
                # On its way up: not "found disabled" until it has been seen enabled
                self._seen_enabled = False
            self._commanded_off = False

            if current_state == DriveState.OPERATION_ENABLED:
                logger.info("Motor is already enabled")
                return

            if current_state == DriveState.FAULT and not reset_fault:
                error_code = self.read_error_code()
                what = describe_fault(error_code) or "no error code"
                raise MotorFaultError(
                    f"The drive is in Fault (error 0x{error_code:04X}: {what}) and was not "
                    f"enabled. Reset the fault first: fault_reset(), or enable(reset_fault=True)",
                    error_code,
                )

            # Get the transition path
            path = get_transition_path(current_state, DriveState.OPERATION_ENABLED)
            if not path:
                raise MotorStateError(
                    f"Cannot transition from {current_state.value} to the enabled state"
                )

            # Execute the state transition
            for command, control_word in path:
                logger.debug(
                    f"Executing command: {command.value}, control word: 0x{control_word:04X}"
                )
                self.write_control_word(control_word)
                time.sleep(0.01)

        # The command lock is held for control-word writes only, never while
        # waiting for the drive: a stop or quick stop must not queue behind a
        # wait. So: wait until the target state is reached,
        self._wait_for_state(DriveState.OPERATION_ENABLED, timeout)
        logger.info("Motor enabled successfully")

        # and for the brake to release (if a brake release delay is configured)
        if hasattr(self, "_brake_release_delay_ms") and self._brake_release_delay_ms > 0:
            delay_s = self._brake_release_delay_ms / 1000.0
            logger.info(f"Waiting for brake release ({self._brake_release_delay_ms}ms)...")
            time.sleep(delay_s)

    def disable(self, timeout: Optional[float] = None) -> None:
        """
        Disable the motor: the power stage is off when this returns

        From Operation Enabled the drive goes to Switched On. From Quick Stop
        Active, where it holds the axis with torque, it goes to Switch On
        Disabled. In any state that already has the power stage off (Switch On
        Disabled, Ready To Switch On, Switched On, Fault) nothing is written.

        Args:
            timeout: Timeout (seconds)

        Raises:
            MotorStateError: The drive is in a state disable() cannot leave
        """
        if timeout is None:
            timeout = self._state_timeout

        # A command under way on another thread gives up, as for a stop: the
        # control words it has yet to write would enable the drive again
        self.request_stop()
        with self._command_lock:
            # Read first: a drive found not enabled here was not switched off
            # by this call (its supply was cut and restored, say), and that
            # read counts it. Only from here on is "not enabled" this motor's doing.
            current_state = self.get_state()
            self._commanded_off = True
            logger.info(f"Disabling motor (current state: {current_state.value})")

            if current_state in (
                DriveState.SWITCH_ON_DISABLED,
                DriveState.READY_TO_SWITCH_ON,
                DriveState.SWITCHED_ON,
                DriveState.FAULT,
            ):
                logger.info("Motor is already disabled")
                return

            if current_state == DriveState.OPERATION_ENABLED:
                self.write_control_word(ControlWordBits.CMD_DISABLE_OPERATION)
                target = DriveState.SWITCHED_ON
            elif current_state == DriveState.QUICK_STOP_ACTIVE:
                # CiA402 transition 12; Disable Operation is not accepted here
                self.write_control_word(ControlWordBits.CMD_DISABLE_VOLTAGE)
                target = DriveState.SWITCH_ON_DISABLED
            else:
                raise MotorStateError(f"Cannot disable from the state {current_state.value}")

        self._wait_for_state(target, timeout)
        logger.info("Motor disabled successfully")

    def quick_stop(self) -> None:
        """
        Quick stop

        Performs an immediate quick stop.
        """
        logger.warning("Performing quick stop")
        # As in stop(): counted once now, so that a command in its handshake
        # gives up the command lock, and once under the lock
        self.request_stop()
        with self._client.urgent(), self._command_lock:
            self._count_stop()
            if self._seen_enabled and not self._commanded_off:
                # One look before the drive is switched off, as in disable(): a
                # drive found not enabled here lost its power and came back, and
                # its position may have restarted. One attempt, and whatever it
                # finds the stop is sent: a silent drive is counted by the client.
                try:
                    with self._client.attempts(1):
                        self.read_status_word()
                except ServoError:
                    pass
            self._commanded_off = True  # not enabled from here on is this motor's doing
            self.write_control_word(ControlWordBits.CMD_QUICK_STOP)

    def request_stop(self) -> None:
        """
        Make a command that is starting or waiting for completion (possibly in
        another thread) raise MotionInterruptedError: a set-point handshake at
        its next step, a move or homing run at its next poll. Does not command
        the drive by itself.
        """
        self._count_stop()

    def stop_token(self) -> int:
        """
        The stop count as it is now. A caller that prepares a command with
        requests of its own (reads the position, writes homing speeds) reads
        this first and passes it as token= to the move or homing call: a stop
        requested from then on cancels the command, also during the
        preparation. Without it, a stop that arrives during the preparation
        halts an idle axis and the command then starts.
        """
        return self._stop_seq

    def _count_stop(self) -> int:
        """Count one stop request; returns the new count"""
        with self._seq_lock:
            self._stop_seq += 1
            return self._stop_seq

    def _count_command(self) -> int:
        """Count one motion command; returns the new count"""
        with self._seq_lock:
            self._command_seq += 1
            return self._command_seq

    def _raise_if_stopped(self, token: int) -> None:
        """Raise MotionInterruptedError if a stop was requested after `token` was read"""
        if self._stop_seq != token:
            raise MotionInterruptedError("Motion stopped")

    def _check_interrupted(self, status_word: int, seen_enabled: bool, token: int) -> bool:
        """
        Raise MotionInterruptedError if a stop was requested since the command
        read `token`, or if the drive left Operation Enabled after having been
        seen in it during this wait.

        Returns:
            Whether the drive is (now) in Operation Enabled
        """
        self._raise_if_stopped(token)
        state = self._state_machine.update(status_word)
        enabled = state == DriveState.OPERATION_ENABLED
        if seen_enabled and not enabled:
            raise MotionInterruptedError(f"Motion interrupted: drive state {state.value}")
        return enabled

    def fault_reset(self, timeout: Optional[float] = None) -> None:
        """
        Fault reset

        Args:
            timeout: Timeout (seconds)
        """
        if timeout is None:
            timeout = self._state_timeout

        with self._command_lock:
            current_state = self.get_state()
            if current_state != DriveState.FAULT:
                logger.info("Motor has no fault; no reset needed")
                return

            logger.info("Performing fault reset")

            # Send fault reset (rising edge)
            current_cw = self.read_control_word()
            self.write_control_word(current_cw & ~ControlWordBits.FAULT_RESET)
            time.sleep(0.01)
            self.write_control_word(current_cw | ControlWordBits.FAULT_RESET)
            time.sleep(0.05)
            self.write_control_word(current_cw & ~ControlWordBits.FAULT_RESET)

        # Wait to leave the fault state (without the command lock)
        self._wait_for_state(DriveState.SWITCH_ON_DISABLED, timeout)
        logger.info("Fault reset successful")

    def reset_alarm(self) -> Tuple[int, int]:
        """
        Clear a latched alarm, including those that pause and lock the axis
        without entering the Fault state (reaction code 3: 0x2312, 0x7501,
        0x8613, 0x8614; manual B03 table 8-1). fault_reset() only acts in Fault.

        B03 8.3: with the motor disabled, send control word 0x80 (rising edge of
        bit 7). The words sent are 0x0000, 0x0080, 0x0000, so the drive ends in
        Switch On Disabled; enable() brings it back.

        Returns:
            (status word, 603Fh error code) read afterwards

        Raises:
            MotorStateError: the drive is not disabled (Operation Enabled, Quick
                Stop Active or Fault Reaction Active): disable() or
                disable_voltage() first
        """
        with self._command_lock:
            state = self.get_state()
            if state in (
                DriveState.OPERATION_ENABLED,
                DriveState.QUICK_STOP_ACTIVE,
                DriveState.FAULT_REACTION_ACTIVE,
            ):
                raise MotorStateError(
                    f"Disable the motor before resetting an alarm (state: {state.value})"
                )
            self.write_control_word(0x0000)
            time.sleep(0.01)
            self.write_control_word(ControlWordBits.FAULT_RESET)
            time.sleep(0.05)
            self.write_control_word(0x0000)
            time.sleep(0.05)
            return self.read_status_word(), self.read_error_code()

    def disable_voltage(self, timeout: Optional[float] = None) -> None:
        """
        Disable voltage (control word 0) and wait for Switch On Disabled. Unlike
        disable(), this also leaves Quick Stop Active (CiA402 transition 12).
        Does nothing in Switch On Disabled or Fault.
        """
        if timeout is None:
            timeout = self._state_timeout
        self.request_stop()  # as in disable()
        with self._command_lock:
            state = self.get_state()  # read first, as in disable()
            self._commanded_off = True
            if state in (DriveState.SWITCH_ON_DISABLED, DriveState.FAULT):
                return
            self.write_control_word(ControlWordBits.CMD_DISABLE_VOLTAGE)
        self._wait_for_state(DriveState.SWITCH_ON_DISABLED, timeout)

    def _wait_for_state(
        self,
        target_state: DriveState,
        timeout: float,
    ) -> None:
        """
        Wait until the target state is reached

        Args:
            target_state: Target state
            timeout: Timeout

        Raises:
            MotorTimeoutError: Timed out
            MotorStateError: Entered a fault state
        """
        start_time = time.monotonic()

        while time.monotonic() - start_time < timeout:
            current_state = self.get_state()

            if current_state == target_state:
                return

            if current_state == DriveState.FAULT:
                error_code = self.read_error_code()
                raise MotorStateError(f"Motor fault: error code 0x{error_code:04X}")

            time.sleep(self._timing.poll_interval)

        raise MotorTimeoutError(
            f"Timed out waiting for state {target_state.value} ({timeout}s), "
            f"current state: {self.get_state().value}"
        )

    # ==================== Operation mode ====================

    def set_operation_mode(self, mode: OperationMode) -> None:
        """
        Set the operation mode

        Args:
            mode: Operation mode
        """
        logger.info(f"Setting operation mode: {mode.name}")
        self._client.write_register(
            self._slave_id, Registers.MODES_OF_OPERATION.address, mode.value
        )

    # ==================== Position control ====================

    def set_target_position(self, position: int) -> None:
        """
        Set the target position

        Args:
            position: Target position (encoder units)
        """
        self._client.write_register_32bit(
            self._slave_id, Registers.TARGET_POSITION.address, position, signed=True
        )

    def set_control_mode_cia402(self) -> None:
        """
        Select CiA402 control (2002h:01h = 0)

        PP, HM and the other CiA402 modes only work in this control mode; the
        object dictionary lists 4 (NiMotion open loop) as the factory default.
        """
        self._client.write_register(self._slave_id, Registers.CONTROL_MODE.address, 0)

    def set_quick_stop_deceleration(self, deceleration: int) -> None:
        """
        Set the quick stop deceleration (6085h)

        Args:
            deceleration: Deceleration (user units/s²)
        """
        self._client.write_register_32bit(
            self._slave_id, Registers.QUICK_STOP_DECELERATION.address, deceleration
        )

    def set_profile_velocity(self, velocity: int) -> None:
        """
        Set the profile velocity

        Args:
            velocity: Velocity value
        """
        self._client.write_register_32bit(
            self._slave_id, Registers.PROFILE_VELOCITY.address, velocity
        )

    def get_profile_velocity(self) -> int:
        """
        Read the profile velocity

        Returns:
            Velocity value (user units/s)
        """
        return self._client.read_register_32bit(self._slave_id, Registers.PROFILE_VELOCITY.address)

    def set_profile_acceleration(self, acceleration: int) -> None:
        """
        Set the profile acceleration

        Args:
            acceleration: Acceleration value
        """
        self._client.write_register_32bit(
            self._slave_id, Registers.PROFILE_ACCELERATION.address, acceleration
        )

    def get_profile_acceleration(self) -> int:
        """
        Read the profile acceleration

        Returns:
            Acceleration value (user units/s²)
        """
        return self._client.read_register_32bit(
            self._slave_id, Registers.PROFILE_ACCELERATION.address
        )

    def set_profile_deceleration(self, deceleration: int) -> None:
        """
        Set the profile deceleration

        Args:
            deceleration: Deceleration value
        """
        self._client.write_register_32bit(
            self._slave_id, Registers.PROFILE_DECELERATION.address, deceleration
        )

    def get_profile_deceleration(self) -> int:
        """
        Read the profile deceleration

        Returns:
            Deceleration value (user units/s²)
        """
        return self._client.read_register_32bit(
            self._slave_id, Registers.PROFILE_DECELERATION.address
        )

    @staticmethod
    def register_label(register: RegisterDef) -> str:
        """A register as messages name it, for example: 607Eh (POLARITY)"""
        index = register.object_index
        where = f"{index:04X}h" if index is not None else f"0x{register.address:04X}"
        return f"{where} ({register.name})"

    def read_register(self, register: RegisterDef) -> int:
        """A register's value, read as its definition says (16 or 32 bits, signed or not)"""
        return self.read_raw(register.address, register.size, register.signed)

    def ensure(self, register: RegisterDef, value: int) -> bool:
        """
        Make a register hold a value, writing only if it holds another

        A write is read back. The drive accepts some values without a Modbus
        error but stores less: it caps the profile acceleration and
        decelerations at its limits 60C5h / 60C6h (seen on the X stage, whose
        drive held the factory 500000).

        Args:
            register: Register to set
            value: Value it must hold

        Returns:
            True if the register was written, False if it already held the value

        Raises:
            MotorError: The drive refused the write, did not answer, or holds
                a different value after it. The message names the register.
        """
        label = self.register_label(register)
        try:
            if self.read_register(register) == value:
                return False
            self.write_raw(register.address, value, register.size)
            kept = self.read_register(register)
        except ModbusError as e:
            raise MotorError(
                f"Drive at slave {self._slave_id}: {label} could not be set to {value}: {e}"
            ) from e
        if kept != value:
            raise MotorError(
                f"Drive at slave {self._slave_id} kept {label} = {kept} "
                f"after {value} was written"
            )
        return True

    def write_checked(self, register: RegisterDef, value: int) -> None:
        """
        Make a register hold a value and check that the drive kept it; see ensure()

        Raises:
            MotorError: The drive holds a different value after the write
        """
        self.ensure(register, value)

    def move_absolute(
        self,
        position: int,
        velocity: Optional[int] = None,
        wait: bool = True,
        timeout: Optional[float] = None,
        token: Optional[int] = None,
    ) -> None:
        """
        Absolute position move (Profile Position mode)

        Replaces any move in progress, including a halted one.

        Args:
            position: Target position
            velocity: Move velocity (optional)
            wait: Whether to wait for completion
            timeout: How long to wait (seconds). Default: as long as the move's
                own profile takes, with a margin (see _move_timeout).
            token: see stop_token(). Default: read here, as the call begins.

        Raises:
            MotorStateError: Motor not enabled, fault, or a profile register at 0
            MotorTimeoutError: Set-point not acknowledged, or move not finished
                in time (the axis is then halted)
            MotionInterruptedError: A stop was requested since the token was read
        """
        if token is None:
            token = self._stop_seq  # before the first request: a stop from here on cancels
        logger.info(f"Absolute position move: target={position}")
        wait_for: Optional[float] = None
        if wait:
            wait_for = timeout
            if wait_for is None:
                self._require_enabled()  # before the reads below: this is the error to report
                wait_for = self._move_timeout(position - self.read_position(), velocity)
        self._start_pp_move(position, velocity, relative=False, token=token)
        if wait_for is not None:
            self._wait_for_motion_complete(wait_for, token)

    def move_relative(
        self,
        distance: int,
        velocity: Optional[int] = None,
        wait: bool = True,
        timeout: Optional[float] = None,
        token: Optional[int] = None,
    ) -> None:
        """
        Relative position move (Profile Position mode)

        Replaces any move in progress, including a halted one.

        Args:
            distance: Move distance
            velocity: Move velocity (optional)
            wait: Whether to wait for completion
            timeout: How long to wait (seconds). Default: as long as the move's
                own profile takes, with a margin (see _move_timeout).
            token: see stop_token(). Default: read here, as the call begins.

        Raises:
            MotorStateError: Motor not enabled, fault, or a profile register at 0
            MotorTimeoutError: Set-point not acknowledged, or move not finished
                in time (the axis is then halted)
            MotionInterruptedError: A stop was requested since the token was read
        """
        if token is None:
            token = self._stop_seq  # before the first request: a stop from here on cancels
        logger.info(f"Relative position move: distance={distance}")
        wait_for: Optional[float] = None
        if wait:
            wait_for = timeout
            if wait_for is None:
                self._require_enabled()  # before the reads below: this is the error to report
                wait_for = self._move_timeout(distance, velocity)
        self._start_pp_move(distance, velocity, relative=True, token=token)
        if wait_for is not None:
            self._wait_for_motion_complete(wait_for, token)

    def _move_timeout(self, distance: int, velocity: Optional[int]) -> float:
        """
        How long to wait for a move of `distance` (user units): the duration
        of its profile times the timing's motion_timeout_factor, plus its
        motion_timeout_margin.
        A fixed timeout either cuts a long slow move short (150 mm at 4 mm/s
        takes 37.5 s) or leaves a stuck short one unnoticed for as long.

        The profile is read from the drive, which holds what it will really
        use (it caps 6083h / 6084h at its limits); `velocity` stands in for
        6081h when the move is about to write it.

        Raises:
            MotorStateError: a profile register reads 0: the move would never end
        """
        profile = (
            (
                "6081h (profile velocity)",
                velocity if velocity is not None else self.get_profile_velocity(),
            ),
            ("6083h (profile acceleration)", self.get_profile_acceleration()),
            ("6084h (profile deceleration)", self.get_profile_deceleration()),
        )
        for name, value in profile:
            if value <= 0:
                raise MotorStateError(f"{name} is {value}: the move would never end")
        duration = profile_duration(distance, *(value for _, value in profile))
        return self._timing.motion_timeout_factor * duration + self._timing.motion_timeout_margin

    def _halt_on_timeout(self, what: str, timeout: float, commands: int) -> MotorTimeoutError:
        """
        The wait for `what` ran out. The axis may still be moving, so halt it,
        and return the error for the caller to raise.

        Args:
            commands: the command count when the wait began (see _halt_if_enabled)
        """
        return MotorTimeoutError(
            f"Timed out waiting for {what} ({timeout:.1f}s); {self._halt_if_enabled(commands)}"
        )

    def _halt_if_enabled(self, commands: Optional[int] = None) -> str:
        """
        For a command that can no longer vouch for its axis (its wait ran out,
        the bus stopped answering, its handshake failed after the set-point
        was sent): halt the axis, which may be moving with nobody waiting for
        it. Best effort: never raises.

        Args:
            commands: the command count when the caller's wait began. If a
                newer command has started since, the axis is that command's
                and is left alone.

        Returns:
            What was done, for the caller's log or error message
        """
        try:
            with self._client.urgent(), self._command_lock:
                if commands is not None and self._command_seq != commands:
                    return "a newer command is running"
                state = self.get_state()
                if state != DriveState.OPERATION_ENABLED:
                    return f"drive state {state.value}"
                self.write_control_word(ControlWordBits.CMD_ENABLE_OPERATION | ControlWordBits.HALT)
                return f"halted at position {self.read_position()}"
        except Exception as e:
            logger.error(f"Could not halt the axis: {e}")
            return f"the Halt that should follow failed: {e}"

    def _ride_out(self, error: ModbusError, since: Optional[float]) -> float:
        """
        A poll of a wait failed on the bus. The wait goes on, for up to
        the timing's outage_limit without an answer.

        Args:
            since: when the outage began (None: this is its first failure)

        Returns:
            When the outage began, to pass back in on the next failure

        Raises:
            The error, once the outage has lasted the timing's outage_limit
        """
        now = time.monotonic()
        if since is None:
            logger.warning(f"No answer while waiting for the axis ({error}); still trying")
            return now
        if now - since >= self._timing.outage_limit:
            raise error
        return since

    def _start_pp_move(
        self,
        target: int,
        velocity: Optional[int],
        relative: bool,
        token: Optional[int] = None,
        track: bool = True,
    ) -> int:
        """
        Hand a new Profile Position set-point to the drive

        Follows the handshake in the NiMotion Modbus manual (B06, 5.3.3-5.3.4):

        - "Change set immediately" (bit 5) is set, so the new set-point replaces
          a move in progress instead of being queued behind it.
        - Halt (bit 8) is cleared in the same write as the bit 4 rising edge.
          Clearing Halt on its own means "continue positioning": a halted move
          would resume toward its old target before the new one takes over.
        - The drive accepts the set-point by setting status bit 12; bit 4 is
          then released, and the drive clears bit 12 again.

        The three control-word writes clear Halt, so the whole handshake runs
        inside the command lock and gives up (MotionInterruptedError) before
        every request it makes, and on each poll, once a stop has been
        requested. The stop then takes the lock and writes its Halt last.

        Once the set-point has been sent the drive may be moving. If the
        handshake then fails (no acknowledge, no answer), the axis is halted
        before the error goes to the caller, who is not going to wait for it.

        Args:
            token: the stop count this set-point belongs to: read by the caller
                before its first request (see stop_token), or here
            track: record it as the move poll_motion() reports on. False for
                the set-point a stop holds position with.

        Returns:
            The token. The caller's wait for completion ends when the stop
            count reads another value.

        Raises:
            MotionInterruptedError: a stop was requested since the token was read
        """
        with self._command_lock:
            if token is None:
                token = self._stop_seq
            self._raise_if_stopped(token)
            self._require_enabled()
            self._count_command()

            self._raise_if_stopped(token)
            self.set_operation_mode(OperationMode.PROFILE_POSITION)
            if velocity is not None:
                self._raise_if_stopped(token)
                self.set_profile_velocity(velocity)
            self._raise_if_stopped(token)
            self.set_target_position(target)

            cw = ControlWordBits.CMD_ENABLE_OPERATION | ControlWordBits.CHANGE_SET_IMMEDIATELY
            if relative:
                cw |= ControlWordBits.ABS_REL

            # Release bit 4 if an earlier command left it set, keeping Halt as it is
            # so that a halted move does not resume in between
            self._raise_if_stopped(token)
            halt = self.read_control_word() & ControlWordBits.HALT
            self._raise_if_stopped(token)
            self.write_control_word(cw | halt)
            self._wait_for_status_bit(
                StatusWordBits.SET_POINT_ACK, False, "drive ready for a new set-point", token=token
            )

            self._raise_if_stopped(token)
            try:
                self.write_control_word(cw | ControlWordBits.NEW_SET_POINT)
                self._wait_for_status_bit(
                    StatusWordBits.SET_POINT_ACK, True, "set-point acknowledge", token=token
                )
                self._raise_if_stopped(token)
                self.write_control_word(cw)
            except MotionInterruptedError:
                raise  # the stop that interrupted this writes its Halt next
            except Exception as e:
                logger.error(f"Set-point handshake failed ({e}); {self._halt_if_enabled()}")
                raise
            if track:
                self._homing_run = None
                self._move_run = MoveRun(token, self._command_seq, None if relative else target)
            return token

    def _require_enabled(self) -> None:
        """
        Raise unless operation is enabled

        Motion control words carry the "enable operation" bits; written in
        Switched On they would power up a drive that was deliberately disabled.
        """
        state = self.get_state()
        if state != DriveState.OPERATION_ENABLED:
            raise MotorStateError(f"Motor is not enabled (state: {state.value})")

    def _wait_for_status_bit(
        self,
        mask: int,
        expected: bool,
        what: str,
        timeout: Optional[float] = None,
        token: Optional[int] = None,
    ) -> None:
        """
        Poll the status word until (status & mask) matches expected

        Args:
            token: with a token, give up as soon as a stop has been requested
                since it was read

        Raises:
            MotorStateError: Fault
            MotorTimeoutError: Timed out
            MotionInterruptedError: a stop was requested (only with a token)
        """
        if timeout is None:
            timeout = self._timing.set_point_timeout
        start_time = time.monotonic()
        while time.monotonic() - start_time < timeout:
            if token is not None:
                self._raise_if_stopped(token)
            status_word = self.read_status_word()
            if status_word & StatusWordBits.FAULT:
                error_code = self.read_error_code()
                raise MotorStateError(
                    f"Fault while waiting for {what}: error code 0x{error_code:04X}"
                )
            if bool(status_word & mask) == expected:
                return
            time.sleep(self._timing.poll_interval)
        raise MotorTimeoutError(f"Timed out waiting for {what} ({timeout}s)")

    def _wait_for_motion_complete(self, timeout: float, token: int) -> None:
        """
        Wait for the motion to complete

        Args:
            timeout: Timeout
            token: what _start_pp_move returned for this move; a stop requested
                since then ends the wait with MotionInterruptedError

        A limit switch ends a move without a fault: the drive stays enabled,
        sets the warning bit with alarm 8614h, and never reports the target
        reached, so the wait would otherwise run into its timeout. The error is
        raised once the axis is at standstill: a set-point sent during the
        drive's limit reaction is reported done without moving (seen on Y2).
        A marginal switch can also let a move finish short of its target, or
        drive through to it (both seen on the X stage), so an absolute move
        must end at its target and no move may end on an active limit input.

        Args:
            timeout: Timeout

        Raises:
            MotorTimeoutError: Timed out
            MotorStateError: Fault
            LimitSwitchError: Stopped by a limit switch
            MoveIncompleteError: Reported finished away from the target (absolute moves)
        """
        commands = self._command_seq
        try:
            self._watch_motion(timeout, token, commands)
        except MotorError:
            raise  # a verdict on the move, or a timeout that has halted the axis
        except Exception as e:
            # The wait has lost sight of the axis, which may still be moving
            logger.error(f"Wait for the move failed ({e}); {self._halt_if_enabled(commands)}")
            raise

    def _watch_motion(self, timeout: float, token: int, commands: int) -> None:
        """Body of _wait_for_motion_complete: poll the move until it is done"""
        run = self._move_run
        if run is None or run.token != token:
            # Called for a move this motor did not start through _start_pp_move:
            # ask the drive what the move is
            target: Optional[int] = None
            if not self.read_control_word() & ControlWordBits.ABS_REL:
                target = self._client.read_register_32bit(
                    self._slave_id, Registers.TARGET_POSITION.address, signed=True
                )
            run = self._move_run = MoveRun(token, commands, target)

        start_time = time.monotonic()
        outage: Optional[float] = None  # when the bus stopped answering

        while time.monotonic() - start_time < timeout:
            try:
                self._poll_move(run)
                if run.state is MotionState.DONE:
                    logger.info("Motion complete")
                    return
                outage = None
            except ModbusError as e:
                outage = self._ride_out(e, outage)

            time.sleep(self._timing.poll_interval)

        raise self._halt_on_timeout("motion to complete", timeout, commands)

    def poll_motion(self) -> MotionState:
        """
        How the last move stands: one evaluation of the rules the blocking
        wait applies (see _wait_for_motion_complete)

        For a caller that started a move with wait=False. It does not time
        out: the caller owns the deadline, and calls stop() when it runs out.

        Returns:
            IDLE when no move is under way, MOVING, or DONE once the drive
            reported the target reached and the checks on that passed. DONE is
            returned until the next command.

        Raises:
            MotionInterruptedError: A stop was requested, or the drive left
                Operation Enabled
            MotorStateError: Fault
            LimitSwitchError: Stopped by, or ended on, a limit switch
            MoveIncompleteError: Reported finished away from the target
            ModbusError: The drive did not answer; the move may be running on

        After any of the first four the move is over, and the next poll
        returns IDLE.
        """
        run = self._move_run
        if run is None:
            return MotionState.IDLE
        if run.state is not MotionState.DONE:
            try:
                self._poll_move(run)
            except MotorError:
                if self._move_run is run:
                    self._move_run = None  # a verdict on the move: it is over
                raise
        return run.state

    def _poll_move(self, run: MoveRun) -> None:
        """One look at a move; sets run.state to DONE when it has ended well"""
        self._raise_if_stopped(run.token)
        status_word = self.read_status_word()

        # Check for a fault
        if status_word & StatusWordBits.FAULT:
            error_code = self.read_error_code()
            raise MotorStateError(f"Fault occurred during motion: error code 0x{error_code:04X}")
        run.seen_enabled = (
            self._check_interrupted(status_word, run.seen_enabled, run.token) or run.seen_enabled
        )

        if status_word & StatusWordBits.WARNING:
            if self.read_error_code() == LIMIT_SWITCH_ALARM:
                self._wait_for_standstill()
                raise LimitSwitchError(
                    f"Move stopped by a limit switch at position {self.read_position()}"
                )

        # Check for target reached
        if status_word & StatusWordBits.TARGET_REACHED:
            if self.read_digital_inputs() & 0b11:  # 60FDh: negative / positive limit
                raise LimitSwitchError(
                    f"Move ended on a limit switch at position {self.read_position()}"
                )
            if run.target is not None:
                if run.tolerance is None:
                    run.tolerance = self._arrival_tolerance()
                position = self.read_position()
                if abs(position - run.target) > run.tolerance:
                    raise MoveIncompleteError(
                        f"Move ended at {position}, {position - run.target:+d} from its "
                        f"target {run.target} (stopped by a limit switch?)"
                    )
            run.state = MotionState.DONE

    def _arrival_tolerance(self) -> int:
        """How far from its target an absolute move may end (counts)"""
        if self.arrival_tolerance is not None:
            return self.arrival_tolerance
        window = self._client.read_register_32bit(self._slave_id, Registers.POSITION_WINDOW.address)
        return max(20 * window, 1000)

    def _wait_for_rest(
        self, timeout: float, superseded: Callable[[], bool] = lambda: False
    ) -> bool:
        """
        Wait until the axis is at rest: its position has stayed within the
        position window (6067h) for the timing's homing_settle_time

        One definition for every wait, in the drive's own units. A speed
        threshold in rpm means something different on each axis: 10 rpm is
        1.7 mm/s on a 10 mm screw and 60 deg/s on the direct-drive tilt motor,
        which never turns that fast.

        Args:
            timeout: Give up after this long (seconds)
            superseded: Checked at every poll; True ends the wait at once

        Returns:
            True at rest, False if the wait timed out or was superseded
        """
        window = self._client.read_register_32bit(self._slave_id, Registers.POSITION_WINDOW.address)
        start = time.monotonic()
        reference, since = self.read_position(), start
        while not superseded():
            now = time.monotonic()
            if now - since >= self._timing.homing_settle_time:
                return True
            if now - start >= timeout:
                return False
            time.sleep(self._timing.poll_interval)
            position = self.read_position()
            if abs(position - reference) > window:
                reference, since = position, time.monotonic()
        return False

    def _wait_for_standstill(self, timeout: Optional[float] = None) -> None:
        """Wait until the axis is at rest (see _wait_for_rest), or the timeout"""
        if timeout is None:
            timeout = self._timing.standstill_timeout
        self._wait_for_rest(timeout)

    # ==================== Velocity control ====================

    def set_target_velocity(self, velocity: int) -> None:
        """
        Set the target velocity

        Args:
            velocity: Target velocity
        """
        self._client.write_register_32bit(
            self._slave_id, Registers.TARGET_VELOCITY.address, velocity, signed=True
        )

    def stop(self, wait: bool = True, timeout: Optional[float] = None) -> None:
        """
        Stop the current move with Halt (bit 8)

        With wait=True, once the motor is at rest the halted move is replaced by
        a set-point at the actual position, leaving the drive enabled, holding
        position, with Halt cleared. With wait=False only Halt is set; the next
        move replaces the halted target (see _start_pp_move), so the old move
        cannot resume.

        Safe to call from any thread at any moment. A command that has been
        called on another thread (one that read its token, see stop_token)
        raises MotionInterruptedError, whether it is still preparing, in its
        handshake or waiting, and the Halt is written after that command's
        last control-word write. A command called after this stop is a new
        command and runs. If a newer stop, a quick stop or a newer command
        arrives while this call waits for rest, the set-point at the actual
        position is left out.

        Its requests are urgent on the bus: each goes before the requests other
        threads have queued, and waits for at most the one attempt that is on
        the bus (0.1 s when that attempt is to an axis that does not answer).
        A stop makes two requests: it reads the state, then writes the Halt.

        Args:
            wait: Whether to wait for the stop to complete
            timeout: How long to wait for rest (seconds); None takes the
                timing's stop_timeout
        """
        logger.info("Stopping motion")
        if timeout is None:
            timeout = self._timing.stop_timeout

        # Counted at once, without the lock: a command in its set-point
        # handshake sees it at its next step and gives up the command lock.
        # Without this the stop would wait for the handshake to finish.
        self.request_stop()
        with self._client.urgent():
            self._halt(wait, timeout)

    def _halt(self, wait: bool, timeout: float) -> None:
        """Body of stop(), after the stop request has been counted"""
        with self._command_lock:
            # Counted again under the lock, for a command that began after the
            # first count: its wait for completion sees this one
            token = self._count_stop()

            # Halt only means something while operation is enabled. Writing the
            # control word below in any other state would enable the drive. The
            # check and the write are one step under the lock, so a disable()
            # cannot land in between.
            state = self.get_state()
            if state != DriveState.OPERATION_ENABLED:
                logger.info(f"Stop ignored: motor not enabled (state: {state.value})")
                return

            # Halt first: every Modbus transaction before it delays the stop
            self.write_control_word(ControlWordBits.CMD_ENABLE_OPERATION | ControlWordBits.HALT)
            commands = self._command_seq

        if not wait:
            logger.info("Stop command sent (Halt)")
            return

        # Wait for rest without the lock: a quick stop, or a second stop, must
        # not queue behind a halt that is slow or not taking effect
        at_rest = self._wait_for_rest(timeout, lambda: self._command_seq != commands)
        if self._command_seq != commands:
            logger.info("Stop: a newer command has replaced the halted move")
            return
        if not at_rest:
            logger.warning(f"Motor still moving {timeout}s after Halt")

        # Replace the halted move so that it cannot resume. Not if a newer stop
        # or quick stop has been requested (it is in charge now, and after a
        # quick stop the drive is no longer enabled), and not if a newer
        # command has started: this set-point would replace that command's.
        with self._command_lock:
            if self._stop_seq != token or self._command_seq != commands:
                logger.info("Stop: superseded, halted move left as it is")
                return
            final_pos = self.read_position()
            try:
                # Not tracked as a move: the run it replaces stays, so that a
                # caller polling it learns that it was stopped
                self._start_pp_move(final_pos, None, relative=False, token=token, track=False)
            except MotionInterruptedError:
                logger.info("Stop: a newer stop took over")
                return
        logger.info(f"Motion stopped, position: {final_pos}")

    # ==================== Homing control ====================

    def set_homing_method(self, method: HomingMethod) -> None:
        """
        Set the homing method

        Args:
            method: Homing method
        """
        self._client.write_register(self._slave_id, Registers.HOMING_METHOD.address, method.value)

    def set_homing_speeds(
        self,
        high_speed: int,
        low_speed: int,
        acceleration: int,
    ) -> None:
        """
        Set the homing speed parameters

        Args:
            high_speed: High speed (search for switch)
            low_speed: Low speed (search for home)
            acceleration: Acceleration
        """
        self._client.write_register_32bit(
            self._slave_id, Registers.HOMING_SPEED_HIGH.address, high_speed
        )
        self._client.write_register_32bit(
            self._slave_id, Registers.HOMING_SPEED_LOW.address, low_speed
        )
        self._client.write_register_32bit(
            self._slave_id, Registers.HOMING_ACCELERATION.address, acceleration
        )

    def home(
        self,
        method: Optional[HomingMethod] = None,
        wait: bool = True,
        timeout: Optional[float] = None,
        token: Optional[int] = None,
    ) -> None:
        """
        Perform homing

        Args:
            method: Homing method (optional; uses the current setting if not specified)
            wait: Whether to wait for completion
            timeout: Timeout
            token: see stop_token(). Default: read here, as the call begins.

        Raises:
            MotionInterruptedError: A stop, or a disable, was requested since
                the token was read: homing does not start
        """
        if token is None:
            # A stop requested from here on cancels this homing run, also while
            # it is still enabling the drive or waiting for the brake
            token = self._stop_seq
        if timeout is None:
            timeout = self._motion_timeout

        logger.info("Performing homing")

        with self._command_lock:
            self._raise_if_stopped(token)
            self._count_command()

            # Set homing mode
            self.set_operation_mode(OperationMode.HOMING)
            time.sleep(0.05)

            # Set the homing method
            if method is not None:
                self._raise_if_stopped(token)
                self.set_homing_method(method)

            enabled = self.get_state() == DriveState.OPERATION_ENABLED

        # The drive switches between PP and HM while enabled at standstill
        # (manual B06 5.1), so only enable when needed. enable() waits for the
        # state change and the brake release delay. (This used to run Shutdown /
        # Switch on / Enable every time, which dropped the power stage, engaging
        # the brake on Z axes, and started homing 30 ms later.) It takes the
        # command lock for its own writes and sleeps the brake delay without it.
        if not enabled:
            self._raise_if_stopped(token)
            self.enable()

        with self._command_lock:
            self._raise_if_stopped(token)
            # The start words below carry the "enable operation" bits: a drive
            # that was disabled, or faulted, during the brake delay must not be
            # powered up again by them
            self._require_enabled()

            # Start homing on a rising edge of bit 4 (this also clears Halt)
            self.write_control_word(ControlWordBits.CMD_ENABLE_OPERATION)
            time.sleep(0.01)
            self._raise_if_stopped(token)
            # Is "homing attained" showing from an earlier run? See _see_homing_begin.
            stale = bool(self.read_status_word() & StatusWordBits.HOMING_ATTAINED)
            self._raise_if_stopped(token)
            try:
                self.write_control_word(
                    ControlWordBits.CMD_ENABLE_OPERATION | ControlWordBits.NEW_SET_POINT
                )
            except Exception as e:
                # No answer does not mean the drive did not start
                logger.error(f"Starting homing failed ({e}); {self._halt_if_enabled()}")
                raise
            self._move_run = None
            self._homing_runs += 1
            run = self._homing_run = HomingRun(token, self._command_seq, self._homing_runs)

        # Without the lock: a stop must not queue behind this
        self._see_homing_begin(run, stale)

        if wait:
            self._wait_for_homing_complete(timeout, token)

    def _see_homing_begin(self, run: HomingRun, stale: bool) -> None:
        """
        Settle, as the run starts, whether "homing attained" (bit 12) can be
        trusted to mean this run

        The drive clears the bit when a run begins and sets it when the run
        has ended. If the bit was showing from an earlier run, only seeing it
        clear tells this run's "attained" from that one's, and it can only be
        seen clear while the run lasts. A caller that polls may come back
        after the run has ended (it homed another axis meanwhile): by then
        the bit is set again, and looks exactly as it did before the start.
        So the clear is looked for here, at once, and not left to the polls.

        Args:
            run: the run that has just been started
            stale: bit 12 was set just before the start
        """
        try:
            method = self._client.read_register(self._slave_id, Registers.HOMING_METHOD.address)
            if method & 0xFF == HomingMethod.CURRENT_POSITION_AS_HOME or not stale:
                # No motion, so the bit may never clear; or nothing stale to
                # mistake: the next "attained" is this run's
                run.started = True
                return
            deadline = time.monotonic() + self._timing.set_point_timeout
            while time.monotonic() < deadline and self._stop_seq == run.token:
                if not self.read_status_word() & StatusWordBits.HOMING_ATTAINED:
                    run.started = True
                    return
                time.sleep(self._timing.poll_interval)
            run.started = False  # not seen to begin: the polls go on looking
        except ModbusError as e:
            logger.warning(f"Could not watch the homing run begin ({e}); the polls will")

    def _wait_for_homing_complete(self, timeout: float, token: int) -> None:
        """
        Wait for homing to complete

        Uses **edge detection** on HOMING_ATTAINED (status word bit 12, in the
        homing-mode sense) rather than level detection on TARGET_REACHED (bit 10).

        Why bit 10 cannot be used: bit 10 (target reached) is set by a previous
        positioning move and lingers in the drive's status word. When homing
        starts, the operation mode is set to HOMING; if bit 10 still holds the
        residual value from the last move, level detection would immediately
        mistake it for "complete" before the motor has actually homed, leaving
        the axis un-homed and its position stuck at the last move's endpoint.

        Two-stage edge detection (1 -> 0 -> 1):
          1. First wait for bit 12 to clear (1 -> 0), proving the drive has begun
             a new homing move;
          2. Then wait for bit 12 to set (-> 1) with the operation mode display
             showing HOMING before declaring completion.
        This distinguishes a "genuine new homing cycle" from "residual bits left
        by the previous move."

        Bit 12 comes on at the switch edge, while the axis is still decelerating
        (50-90 µm still to go on the bench stages, then a few µm of settling;
        X1 kept creeping for about 4 s), and on those drives bit 10 stays set
        through the whole run. So after bit 12 the wait goes on until the
        position settles (see _poll_homing_settled).

        Method 35 (current position as home) does not move: the drive sets the
        home when triggered (B06 5.7.4), so bit 12 can be set again before the
        first read and there is no 1 -> 0 edge to wait for. Stage 1 is skipped.

        Args:
            timeout: Timeout
            token: the stop count home() read as it began; a stop requested
                since then ends the wait with MotionInterruptedError
        """
        commands = self._command_seq
        try:
            self._watch_homing(timeout, token, commands)
        except MotorError:
            raise  # a verdict on the homing run, or a timeout that has halted the axis
        except Exception as e:
            logger.error(f"Wait for homing failed ({e}); {self._halt_if_enabled(commands)}")
            raise

    def _watch_homing(self, timeout: float, token: int, commands: int) -> None:
        """Body of _wait_for_homing_complete: poll the run until it is done"""
        run = self._homing_run
        if run is None or run.token != token:
            self._homing_runs += 1
            run = self._homing_run = HomingRun(token, commands, self._homing_runs)

        start_time = time.monotonic()
        outage: Optional[float] = None  # when the bus stopped answering

        # The timeout is for the run itself; settling has its own
        while run.state is HomingState.SETTLING or time.monotonic() - start_time < timeout:
            try:
                self._poll_homing(run)
                if run.state is HomingState.DONE:
                    return
                outage = None
            except ModbusError as e:
                outage = self._ride_out(e, outage)

            time.sleep(self._timing.poll_interval)

        raise self._halt_on_timeout("homing to complete", timeout, commands)

    def poll_homing(self) -> HomingState:
        """
        How the last homing run stands: one evaluation of the rules the
        blocking wait applies

        For a caller that started homing with wait=False. It does not time
        out: the caller owns the deadline, and calls stop() when it runs out.

        Returns:
            IDLE when no homing run is under way, RUNNING, SETTLING once the
            drive reports homing attained and the position is coming to rest,
            or DONE. DONE is returned until the next command.

        Raises:
            MotionInterruptedError: A stop was requested, or the drive left
                Operation Enabled
            MotorStateError: Fault, or the drive reported a homing error
            ModbusError: The drive did not answer; homing may be running on

        After either of the first two the run is over, and the next poll
        returns IDLE.
        """
        run = self._homing_run
        if run is None:
            return HomingState.IDLE
        if run.state is not HomingState.DONE:
            try:
                self._poll_homing(run)
            except MotorError:
                if self._homing_run is run:
                    self._homing_run = None  # a verdict on the run: it is over
                raise
        return run.state

    @property
    def homing_run(self) -> int:
        """Counts this motor's homing runs: tells one run's DONE from the next's"""
        return self._homing_runs

    def _poll_homing(self, run: HomingRun) -> None:
        """One look at a homing run; moves run.state on"""
        if run.state is HomingState.SETTLING:
            self._poll_homing_settled(run)
            return

        self._raise_if_stopped(run.token)
        if run.started is None:
            # Method 35 (the present position is home) involves no motion: the
            # drive may never clear "homing attained" for it
            method = self._client.read_register(self._slave_id, Registers.HOMING_METHOD.address)
            run.started = method & 0xFF == HomingMethod.CURRENT_POSITION_AS_HOME

        status_word = self.read_status_word()

        # Check for a fault
        if status_word & StatusWordBits.FAULT:
            error_code = self.read_error_code()
            raise MotorStateError(f"Fault occurred during homing: error code 0x{error_code:04X}")
        run.seen_enabled = (
            self._check_interrupted(status_word, run.seen_enabled, run.token) or run.seen_enabled
        )

        attained = bool(status_word & StatusWordBits.HOMING_ATTAINED)

        if not run.started:
            # Stage 1: wait for bit 12 to clear: the drive has started a new homing move
            if not attained:
                run.started = True
                return
            if not self._homing_ended_unseen(run):
                return
            run.started = True  # and on to stage 2, with this same status word

        # Homing is underway. Only now is bit 13 meaningful as a homing error;
        # checking it earlier could trip on a stale following-error bit (bit 13
        # in profile-position mode) left by a previous move.
        if status_word & StatusWordBits.HOMING_ERROR:
            error_code = self.read_error_code()
            raise MotorStateError(f"Homing error: error code 0x{error_code:04X}")

        # Stage 2: bit 12 set again, and the mode is still HOMING: homing complete
        if attained and self.read_operation_mode() == OperationMode.HOMING:
            logger.info("Homing complete")
            run.window = self._client.read_register_32bit(
                self._slave_id, Registers.POSITION_WINDOW.address
            )
            run.reference = self.read_position()
            run.since = run.settling_since = time.monotonic()
            run.state = HomingState.SETTLING

    def _homing_ended_unseen(self, run: HomingRun) -> bool:
        """
        "Homing attained" shows, and was never seen to clear. Did the run
        begin and end between two looks?

        A run that starts just inside the switch only backs off it: 20 um
        take 20 ms, less than one exchange through some USB adapters. The bit
        then shows exactly as the run before left it. It is taken as this
        run's once the drive is in homing mode and the axis has stood still
        for the timing's homing_unseen_time.

        And only if the axis then stands at its home position (607Ch), within
        home_rest_distance: that is where a run leaves it. A drive that took
        the start words and did not run (an alarm locks it, say) shows the
        same bit and leaves the axis where it was, which is an error: the
        caller asked for a homing run, and home_all() must not go on to the
        next axis.

        Raises:
            MotorStateError: the axis stands still away from its home position
        """
        now = time.monotonic()
        position = self.read_position()
        if run.unseen_since == 0.0:
            run.window = self._client.read_register_32bit(
                self._slave_id, Registers.POSITION_WINDOW.address
            )
            run.reference, run.unseen_since = position, now
            return False
        if abs(position - run.reference) > run.window:
            run.reference, run.unseen_since = position, now
            return False
        if now - run.unseen_since < self._timing.homing_unseen_time:
            return False
        if self.read_operation_mode() != OperationMode.HOMING:
            return False
        home = self.read_home_offset()
        if self.home_rest_distance is None or abs(position - home) > self.home_rest_distance:
            raise MotorStateError(
                'The drive did not start homing: "homing attained" was showing from an '
                f"earlier run and never cleared, and the axis stands still at {position}, "
                f"not at its home position {home} (counts). Look for an alarm on the drive."
            )
        logger.info(
            "Homing was not seen to run: the drive shows it attained, and the axis has "
            f"stood still at its home position for {self._timing.homing_unseen_time:g} s"
        )
        return True

    def _poll_homing_settled(self, run: HomingRun) -> None:
        """
        Settling: the position must stay within the position window (6067h)
        for the timing's homing_settle_time, the tolerance the drive uses for
        "target reached" after a move. Gives up with a warning after
        homing_settle_timeout (homing itself has succeeded), and ends at once
        if a stop was requested.
        """
        now = time.monotonic()
        if self._stop_seq != run.token:
            run.state = HomingState.DONE
            return
        position = self.read_position()
        if abs(position - run.reference) > run.window:
            run.reference, run.since = position, now
        if now - run.since >= self._timing.homing_settle_time:
            logger.info(
                f"Settled after homing at {run.reference} ({now - run.settling_since:.2f}s)"
            )
            run.state = HomingState.DONE
        elif now - run.settling_since >= self._timing.homing_settle_timeout:
            logger.warning(
                f"Position still changing {self._timing.homing_settle_timeout}s after homing "
                f"(now {run.reference})"
            )
            run.state = HomingState.DONE

    # ==================== Digital I/O ====================

    def read_digital_inputs(self) -> int:
        """
        Read the digital input state

        Returns:
            Digital input state (32-bit)
        """
        return self._client.read_register_32bit(self._slave_id, Registers.DIGITAL_INPUTS.address)

    def read_digital_outputs(self) -> int:
        """
        Read the digital output state

        Returns:
            Digital output state (32-bit)
        """
        return self._client.read_register_32bit(self._slave_id, Registers.DIGITAL_OUTPUTS.address)

    # ==================== Parameter storage ====================

    SAVE_COMMAND = 0x65766173  # ASCII "save"

    def save_parameters(self, timeout: Optional[float] = None) -> None:
        """
        Save all parameters to the drive's flash (1010h:01)

        Manual B06 6.6.1 and 8.4: the drive refuses (fault "command cannot be
        executed") while enabled or when the supply is below 80% of the rated
        voltage, and the object reads back 1 once the save succeeded.

        The drive does not answer while it writes flash (measured: longer than
        0.4 s), so a missing reply to the save command or to the first
        read-backs is not a failure; only the read-back decides.

        Raises:
            MotorStateError: Motor enabled, or a fault during the save
            MotorError: Supply voltage too low, or the save was not confirmed
        """
        # The state check and the save command are one step under the command
        # lock: an enable() in between would make the drive refuse the save.
        # The wait for the flash is not under the lock (a stop must not queue
        # behind it); enable() refuses while _saving is set instead.
        if timeout is None:
            timeout = self._timing.save_timeout
        started = False
        try:
            with self._command_lock:
                if self._saving:
                    raise MotorStateError("A parameter save is already running")
                state = self.get_state()
                if state in (DriveState.OPERATION_ENABLED, DriveState.QUICK_STOP_ACTIVE):
                    raise MotorStateError("Disable the motor before saving parameters")

                rated_v = self._client.read_register(
                    self._slave_id, Registers.RATED_VOLTAGE.address
                )
                bus_v = (
                    self._client.read_register(self._slave_id, Registers.BUS_VOLTAGE.address) / 10
                )
                if rated_v and bus_v < 0.8 * rated_v:
                    raise MotorError(
                        f"Supply voltage {bus_v:.1f} V is below 80% of the rated {rated_v} V; "
                        "the drive will not save parameters"
                    )

                self._saving = started = True
                try:
                    self._client.write_register_32bit(
                        self._slave_id, Registers.SAVE_PARAMETERS.address, self.SAVE_COMMAND
                    )
                except NoResponseError:
                    logger.info("No reply to the save command (drive busy writing flash)")
            time.sleep(0.1)

            value = None
            start_time = time.monotonic()
            while time.monotonic() - start_time < timeout:
                try:
                    status_word = self.read_status_word()
                    if status_word & StatusWordBits.FAULT:
                        error_code = self.read_error_code()
                        raise MotorStateError(
                            f"Parameter save failed: error code 0x{error_code:04X}"
                        )
                    value = self._client.read_register_32bit(
                        self._slave_id, Registers.SAVE_PARAMETERS.address
                    )
                except NoResponseError:
                    time.sleep(self._timing.poll_interval * 5)
                    continue
                if value == 1:
                    logger.info("Parameters saved")
                    return
                time.sleep(self._timing.poll_interval * 5)
            raise MotorError(f"Parameter save not confirmed (1010h:01 reads {value!r})")
        finally:
            if started:
                self._saving = False

    # ==================== Parameter initialization ====================

    def set_homing_timeout(self, timeout_ms: int) -> None:
        """
        Set the homing timeout

        Args:
            timeout_ms: Timeout (milliseconds)

        Note:
            A default value of 0ms causes homing to time out immediately;
            60000ms (60 seconds) is recommended.
        """
        self._client.write_register(self._slave_id, Registers.HOMING_TIMEOUT.address, timeout_ms)
        logger.debug(f"Set homing timeout: {timeout_ms}ms")

    def set_blocking_parameters(self, torque: int, time_ms: int) -> None:
        """
        Set the blocking homing parameters

        Args:
            torque: Torque threshold (0.1% units, 300 = 30%)
            time_ms: Detection time (milliseconds)
        """
        self._client.write_register(self._slave_id, Registers.BLOCKING_TORQUE.address, torque)
        self._client.write_register(self._slave_id, Registers.BLOCKING_TIME.address, time_ms)
        logger.debug(
            f"Set blocking parameters: torque threshold={torque/10}%, detection time={time_ms}ms"
        )

    def set_di_config(
        self,
        di_number: int,
        function: int,
        logic: int = 0,
    ) -> None:
        """
        Configure a digital input (DI) function

        Args:
            di_number: DI number (1, 2, or 3)
            function: Function number (0=undefined, 14=positive limit,
                15=negative limit, 31=home, ...)
            logic: Logic (0=active low, 1=active high, 2=rising edge, 3=falling edge)

        Note:
            Common function numbers:
            - 0: Undefined
            - 1: Motor enable (NiMotion mode)
            - 2: Alarm reset
            - 14: Positive limit switch
            - 15: Negative limit switch
            - 31: Home switch
        """
        if di_number == 1:
            func_reg = Registers.DI1_FUNCTION.address
            logic_reg = Registers.DI1_LOGIC.address
        elif di_number == 2:
            func_reg = Registers.DI2_FUNCTION.address
            logic_reg = Registers.DI2_LOGIC.address
        elif di_number == 3:
            func_reg = Registers.DI3_FUNCTION.address
            logic_reg = Registers.DI3_LOGIC.address
        else:
            raise ServoValueError(f"Invalid DI number: {di_number}, must be 1, 2, or 3")

        self._client.write_register(self._slave_id, func_reg, function)
        self._client.write_register(self._slave_id, logic_reg, logic)
        logger.debug(f"Configured DI{di_number}: function={function}, logic={logic}")

    def set_encoder_resolution(self, numerator: int, denominator: int = 1) -> None:
        """
        Set the encoder resolution (608Fh)

        Encoder resolution = numerator / denominator (pulses per motor turn)

        Args:
            numerator: Numerator - encoder pulse count (608Fh:01)
            denominator: Denominator - motor turns (608Fh:02), default 1

        Example:
            Set 10000 pulses/turn: set_encoder_resolution(10000, 1)
        """
        self._client.write_register_32bit(
            self._slave_id, Registers.ENCODER_RESOLUTION_NUM.address, numerator
        )
        self._client.write_register_32bit(
            self._slave_id, Registers.ENCODER_RESOLUTION_DEN.address, denominator
        )
        logger.debug(f"Set encoder resolution: {numerator}/{denominator}")

    def set_gear_ratio(self, numerator: int = 1, denominator: int = 1) -> None:
        """
        Set the electronic gear ratio (6091h)

        Gear ratio = numerator / denominator (motor turns per shaft turn)

        Args:
            numerator: Numerator - motor shaft turns (6091h:01)
            denominator: Denominator - drive shaft turns (6091h:02)

        Example:
            No reduction (1:1): set_gear_ratio(1, 1)
            Gear ratio 10:1: set_gear_ratio(10, 1)
        """
        self._client.write_register_32bit(
            self._slave_id, Registers.GEAR_RATIO_NUM.address, numerator
        )
        self._client.write_register_32bit(
            self._slave_id, Registers.GEAR_RATIO_DEN.address, denominator
        )
        logger.debug(f"Set gear ratio: {numerator}/{denominator}")

    def set_polarity(self, polarity: int) -> None:
        """
        Set the polarity (607Eh)

        Used to invert the position and velocity directions.

        Args:
            polarity: Polarity value
                - 0x00: position forward, velocity forward
                - 0x40: position forward, velocity reverse
                - 0x80: position reverse, velocity forward
                - 0xC0: position reverse, velocity reverse

        Note:
            Bit7: position polarity (0=forward, 1=reverse)
            Bit6: velocity polarity (0=forward, 1=reverse)
        """
        self._client.write_register(self._slave_id, Registers.POLARITY.address, polarity)
        logger.debug(f"Set polarity: 0x{polarity:02X}")

    def read_di_physical_state(self) -> int:
        """
        Read the DI physical state

        Returns:
            DI state (bit0=DI1, bit1=DI2, bit2=DI3)
        """
        return self._client.read_register(self._slave_id, Registers.DI_PHYSICAL_STATE.address)

    # ==================== Raw access and bring-up registers ====================

    def read_raw(self, address: int, size: int = 1, signed: bool = False) -> int:
        """One 16-bit (size 1) or 32-bit (size 2, high word first) register"""
        if size == 2:
            return self._client.read_register_32bit(self._slave_id, address, signed=signed)
        if size != 1:
            raise ServoValueError(f"Register size must be 1 or 2, not {size}")
        value = self._client.read_register(self._slave_id, address)
        return _to_signed16(value) if signed else value

    def write_raw(self, address: int, value: int, size: int = 1) -> None:
        """Write one 16-bit or 32-bit register; negative values as two's complement"""
        if size == 2:
            if not -(2**31) <= value <= 0xFFFFFFFF:
                raise ServoValueError(f"{value} does not fit a 32-bit register")
            self._client.write_register_32bit(self._slave_id, address, value, signed=value < 0)
        elif size == 1:
            if not -0x8000 <= value <= 0xFFFF:
                raise ServoValueError(f"{value} does not fit a 16-bit register")
            self._client.write_register(self._slave_id, address, value & 0xFFFF)
        else:
            raise ServoValueError(f"Register size must be 1 or 2, not {size}")

    def read_position_internal(self) -> int:
        """6063h: absolute position in encoder units"""
        return self.read_raw(Registers.POSITION_ACTUAL_INTERNAL.address, 2, signed=True)

    def read_home_offset(self) -> int:
        """607Ch (user units)"""
        return self.read_raw(Registers.HOME_OFFSET.address, 2, signed=True)

    def set_home_offset(self, offset: int) -> None:
        """607Ch (user units)"""
        self.write_raw(Registers.HOME_OFFSET.address, offset, 2)

    def read_software_limits(self) -> Tuple[int, int]:
        """607Dh:01h, :02h (user units)"""
        return (
            self.read_raw(Registers.SOFTWARE_LIMIT_MIN.address, 2, signed=True),
            self.read_raw(Registers.SOFTWARE_LIMIT_MAX.address, 2, signed=True),
        )

    def set_software_limits(self, minimum: int, maximum: int) -> None:
        """607Dh:01h, :02h (user units, INT32)"""
        if minimum > maximum:
            raise ServoValueError(
                f"Software limit minimum {minimum} is above the maximum {maximum}"
            )
        self.write_raw(Registers.SOFTWARE_LIMIT_MIN.address, minimum, 2)
        self.write_raw(Registers.SOFTWARE_LIMIT_MAX.address, maximum, 2)

    def read_position_range(self) -> Tuple[int, int]:
        """607Bh:01h, :02h (user units)"""
        return (
            self.read_raw(Registers.POSITION_RANGE_MIN.address, 2, signed=True),
            self.read_raw(Registers.POSITION_RANGE_MAX.address, 2, signed=True),
        )

    def read_position_restore_mode(self) -> int:
        """2005h:18h: 0 multi-turn, 1 single turn"""
        return self.read_raw(Registers.POSITION_RESTORE_MODE.address)

    def set_position_restore_mode(self, mode: int) -> None:
        """2005h:18h: 0 multi-turn, 1 single turn"""
        if mode not in (0, 1):
            raise ServoValueError(f"Position restore mode must be 0 or 1, not {mode}")
        self.write_raw(Registers.POSITION_RESTORE_MODE.address, mode)

    def read_restore_blocking_position(self) -> int:
        """2005h:1Dh, raw 16-bit value"""
        return self.read_raw(Registers.RESTORE_BLOCKING_POSITION.address)

    def set_restore_blocking_position(self, value: int) -> None:
        """2005h:1Dh, raw 16-bit value (units unconfirmed, spec Q4)"""
        if not 0 <= value <= 0xFFFF:
            raise ServoValueError(f"Blocking position {value} does not fit 16 bits")
        self.write_raw(Registers.RESTORE_BLOCKING_POSITION.address, value)

    def read_encoder_bits(self) -> int:
        """2000h:19h"""
        return self.read_raw(Registers.ENCODER_BITS.address, 2)

    def read_encoder_resolution(self) -> Tuple[int, int]:
        """608Fh:01h, :02h"""
        return (
            self.read_raw(Registers.ENCODER_RESOLUTION_NUM.address, 2),
            self.read_raw(Registers.ENCODER_RESOLUTION_DEN.address, 2),
        )

    def read_gear_ratio(self) -> Tuple[int, int]:
        """6091h:01h, :02h"""
        return (
            self.read_raw(Registers.GEAR_RATIO_NUM.address, 2),
            self.read_raw(Registers.GEAR_RATIO_DEN.address, 2),
        )

    def read_polarity(self) -> int:
        """607Eh"""
        return self.read_raw(Registers.POLARITY.address)

    def read_di_config(self, di_number: int) -> Tuple[int, int]:
        """(function, logic) of DI1..DI3 (2003h)"""
        if di_number not in (1, 2, 3):
            raise ServoValueError(f"Invalid DI number: {di_number}, must be 1, 2, or 3")
        function = Registers.DI1_FUNCTION.address + 2 * (di_number - 1)
        return self.read_raw(function), self.read_raw(function + 1)

    def read_rated_voltage(self) -> int:
        """2000h:07h (1 V)"""
        return self.read_raw(Registers.RATED_VOLTAGE.address)

    def read_bus_voltage(self) -> float:
        """200Bh:15h, in volts"""
        return self.read_raw(Registers.BUS_VOLTAGE.address) / 10

    def read_under_voltage_point(self) -> int:
        """2001h:10h (1 V)"""
        return self.read_raw(Registers.UNDER_VOLTAGE_POINT.address)

    def read_over_voltage_point(self) -> int:
        """2001h:0Eh (1 V)"""
        return self.read_raw(Registers.OVER_VOLTAGE_POINT.address)

    def read_firmware_version(self) -> int:
        """1018h:03h"""
        return self.read_raw(Registers.FIRMWARE_VERSION.address, 2)

    def read_slave_address(self) -> int:
        """200Ch:02h: the stored address (it takes effect after a power cycle)"""
        return self.read_raw(Registers.SLAVE_ADDRESS.address)

    def set_slave_address(self, address: int) -> None:
        """200Ch:02h; save the parameters and power-cycle for it to take effect"""
        if not 1 <= address <= 247:
            raise ServoValueError(f"Slave address must be 1-247, not {address}")
        self.write_raw(Registers.SLAVE_ADDRESS.address, address)

    # ==================== DO control ====================

    def set_do_config(
        self,
        do_number: int,
        function: int,
        logic: int = 1,
    ) -> None:
        """
        Configure a digital output (DO) function

        Args:
            do_number: DO number (currently only 1 is supported)
            function: Function number (1=general output, 5=brake)
            logic: Logic (0=active low, 1=active high)

        Note:
            Common function numbers:
            - 0: Configure as input
            - 1: General output (controlled via communication)
            - 2: Motor running/stopped
            - 3: Target reached
            - 4: Alarm output
            - 5: Brake output (controlled automatically by the drive)
        """
        if do_number != 1:
            raise ServoValueError(
                f"Invalid DO number: {do_number}, only DO1 is currently supported"
            )

        self._client.write_register(self._slave_id, Registers.DO1_FUNCTION.address, function)
        self._client.write_register(self._slave_id, Registers.DO1_LOGIC.address, logic)
        logger.debug(f"Configured DO{do_number}: function={function}, logic={logic}")

    def set_do_output(self, do_number: int, state: bool) -> None:
        """
        Set the DO output state

        Args:
            do_number: DO number (currently only 1 is supported)
            state: True=high level, False=low level

        Note:
            The DO function must be set to 1 (general output) to be controlled
            via this method.
        """
        if do_number != 1:
            raise ServoValueError(
                f"Invalid DO number: {do_number}, only DO1 is currently supported"
            )

        # Read the current state and modify only the specified bit
        current = self._client.read_register(self._slave_id, Registers.DO_CONTROL.address)

        if state:
            new_value = current | (1 << (do_number - 1))
        else:
            new_value = current & ~(1 << (do_number - 1))

        self._client.write_register(self._slave_id, Registers.DO_CONTROL.address, new_value)
        logger.debug(f"Set DO{do_number} = {state}")

    def read_do_physical_state(self) -> int:
        """
        Read the DO physical state

        Returns:
            DO state (bit0=DO1)
        """
        return self._client.read_register(self._slave_id, Registers.DO_PHYSICAL_STATE.address)

    def release_brake(self, do_number: int = 1, logic_high_release: bool = True) -> None:
        """
        Release the brake

        Args:
            do_number: DO number that controls the brake
            logic_high_release: True=release on high level, False=release on low level
        """
        # Set to general output mode
        self.set_do_config(do_number, function=1, logic=1 if logic_high_release else 0)
        # Output the release signal
        self.set_do_output(do_number, logic_high_release)
        logger.info(f"Brake released (DO{do_number}={'high' if logic_high_release else 'low'})")

    def engage_brake(self, do_number: int = 1, logic_high_release: bool = True) -> None:
        """
        Engage the brake

        Args:
            do_number: DO number that controls the brake
            logic_high_release: True = high level releases (low engages),
                False = low level releases (high engages)
        """
        # Output the engage signal (opposite of the release signal)
        self.set_do_output(do_number, not logic_high_release)
        logger.info(f"Brake engaged (DO{do_number}={'low' if logic_high_release else 'high'})")

    def set_brake_auto_control(self, do_number: int = 1, logic: int = 1) -> None:
        """
        Set the brake to automatic drive-controlled mode

        Args:
            do_number: DO number that controls the brake
            logic: Logic (0=release on low level, 1=release on high level)

        Note:
            In automatic control mode, the drive releases the brake automatically
            when enabled and engages it automatically when disabled.
        """
        if do_number != 1:
            raise ServoValueError(
                f"Invalid DO number: {do_number}, only DO1 is currently supported"
            )

        self._client.write_register(
            self._slave_id, Registers.DO1_FUNCTION.address, 5  # 5=brake function
        )
        self._client.write_register(self._slave_id, Registers.DO1_LOGIC.address, logic)
        logger.info(f"Brake set to automatic control mode (DO{do_number}, logic={logic})")

    def set_brake_release_delay(self, delay_ms: int) -> None:
        """
        Set the brake release delay

        Args:
            delay_ms: Delay (milliseconds)

        Note:
            After enabling the motor, this delay is waited to ensure the brake is
            fully released.
        """
        self._brake_release_delay_ms = delay_ms
        logger.info(f"Brake release delay set to {delay_ms}ms")

    def wait_for_brake_release(self, delay_ms: Optional[int] = None) -> None:
        """
        Wait for the brake to release

        Args:
            delay_ms: Delay (milliseconds); uses the configured delay if None

        Note:
            In brake automatic mode, call this function after enabling the motor
            to wait for the brake to fully release.
        """
        if delay_ms is None:
            delay_ms = self._brake_release_delay_ms

        if delay_ms > 0:
            delay_s = delay_ms / 1000.0
            logger.info(f"Waiting for brake release ({delay_ms}ms)...")
            time.sleep(delay_s)
            logger.info("Brake release complete")

    def __repr__(self) -> str:
        # The state last seen, not a fresh read: a log line or a debugger view
        # must not send a request (on a silent drive it took 2 s, then raised)
        return f"Motor(slave_id={self._slave_id}, state={self._state_machine.current_state.value})"
