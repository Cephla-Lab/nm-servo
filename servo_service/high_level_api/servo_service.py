"""
Servo Motor Service Module

Provides a unified high-level API for controlling the servo motor system.
"""

import logging
import warnings
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from ..errors import ConnectError, ServoValueError
from ..modbus_rtu import ModbusClient
from ..motor_control import (
    AxisConfigMismatchError,
    DIFunction,
    DOFunction,
    DriveState,
    HomingMethod,
    HomingState,
    MotionState,
    Motor,
    MotorError,
    MotorStateError,
    NotHomedError,
    RegisterDef,
    Registers,
    decode_status_word,
)
from ..serial_comm import PortInfo, PortScanner, SerialPort
from ..timing import Timing
from .axis_config import DEFAULT_AXIS_CONFIGS, AxisConfig, AxisName

logger = logging.getLogger(__name__)


@dataclass
class AxisStatus:
    """Axis status data"""

    axis: AxisName
    """Axis name"""

    connected: bool
    """Whether connected"""

    state: DriveState
    """Driver state"""

    position_mm: float
    """Current position (axis units: mm, or ° for T5)"""

    velocity_mm_s: float
    """Current velocity (axis units per second)"""

    is_enabled: bool
    """Whether enabled"""

    is_fault: bool
    """Whether a fault is present"""

    is_homed: bool
    """Whether homing has completed"""

    is_target_reached: bool
    """Whether the target has been reached"""

    error_code: int
    """Error code"""

    status_word: int = 0
    """Raw status word value (for debugging)"""

    torque: int = 0
    """Actual torque (0.1% of rated)"""

    operation_mode: int = 0
    """Operation mode display (6061h)"""


class ServoService:
    """
    Servo motor service class

    Provides a unified interface for multi-axis control.
    """

    def __init__(
        self,
        port: Optional[str] = None,
        baudrate: int = 115200,
        axis_configs: Optional[Dict[AxisName, AxisConfig]] = None,
        timeout: float = ModbusClient.DEFAULT_TIMEOUT,
        retries: int = ModbusClient.DEFAULT_RETRIES,
        timing: Optional[Timing] = None,
    ) -> None:
        """
        Initialize the servo service

        Args:
            port: serial port name (optional, can be specified later via connect)
            baudrate: baud rate
            axis_configs: the axes this rig has. connect() sets up and verifies
                every one of them. Without it the service holds the default
                table, and connect() sets up only the current axis.
            timeout: how long one request attempt waits for the reply (seconds).
                It is also the longest each of a stop's two requests waits
                behind a request to an axis that does not answer.
            retries: number of retries
            timing: how long the motors wait for their drives (state changes,
                the set-point handshake, stops, saves; see Timing). Default:
                Timing(), the values the library has always used.
        """
        self._port = port
        self._baudrate = baudrate
        self._timeout = timeout
        self._retries = retries
        self._timing = timing if timing is not None else Timing()

        # Axis configurations. Given ones are this rig's axes; the default
        # table lists every axis the library knows, most of them absent.
        self._explicit_axes = bool(axis_configs)
        self._axis_configs: Dict[AxisName, AxisConfig] = dict(axis_configs or DEFAULT_AXIS_CONFIGS)

        # Communication objects
        self._serial_port: Optional[SerialPort] = None
        self._modbus_client: Optional[ModbusClient] = None

        # Motor instances
        self._motors: Dict[AxisName, Motor] = {}

        # Currently selected axis: the first configured one (Z4 in the default table)
        self._current_axis: AxisName = next(iter(self._axis_configs))

        # Axes that answered and were set up (or, with initialize=False,
        # verified) on this connection
        self._connected_axes: List[AxisName] = []

        # What set_velocity() last set; an axis not in here uses its configured default
        self._default_speeds: Dict[AxisName, float] = {}

        # Port scanner
        self._port_scanner = PortScanner()

    # ==================== Connection Management ====================

    @property
    def is_connected(self) -> bool:
        """Whether connected"""
        return self._modbus_client is not None and self._modbus_client.is_connected

    def get_modbus_client(self) -> Optional[ModbusClient]:
        """
        Get the underlying Modbus client (for debugging)

        Returns:
            ModbusClient instance, or None if not connected
        """
        return self._modbus_client

    @property
    def current_axis(self) -> AxisName:
        """Get the currently selected axis"""
        return self._current_axis

    @current_axis.setter
    def current_axis(self, axis: AxisName) -> None:
        """
        Select the axis that calls without `axis` act on

        It only selects: nothing is sent. An axis is set up by connect(), or
        by initialize_motor_parameters(axis) afterwards.
        """
        if axis not in self._axis_configs:
            raise ServoValueError(f"Axis {axis.value} is not configured")

        self._current_axis = axis
        logger.info(f"Switched to axis {axis.value}")

    @property
    def configured_axes(self) -> List[AxisName]:
        """The axes this service was built with, connected or not"""
        return list(self._axis_configs)

    @property
    def connected_axes(self) -> List[AxisName]:
        """
        The axes that answered and were set up on this connection (with
        initialize=False: that answered). The *_all helpers act on these.
        """
        return list(self._connected_axes)

    @property
    def answered_axes(self) -> List[AxisName]:
        """
        The axes whose drives have answered on this connection, set up or not:
        the ones a stop can reach. Does not touch the port, so it never waits
        behind a request (a GUI thread may ask).
        """
        return [axis for axis, motor in list(self._motors.items()) if motor.has_answered]

    def verify_axis_connection(self, axis: Optional[AxisName] = None) -> bool:
        """
        Verify whether the motor on the specified axis is reachable

        Attempts to read the status word to confirm the motor is responding normally.

        Args:
            axis: axis name (None uses the current axis)

        Returns:
            True if the motor responds normally, False if communication fails
        """
        if not self.is_connected:
            return False

        if axis is None:
            axis = self._current_axis

        if axis not in self._motors:
            return False

        motor = self._motors[axis]
        config = self._axis_configs[axis]

        try:
            # Try reading the status word (6041h) to verify communication
            status_word = motor.read_status_word()
            logger.debug(
                f"Axis {axis.value} communication verified: "
                f"slave address={config.slave_id}, status word=0x{status_word:04X}"
            )
            return True
        except Exception as e:
            logger.warning(
                f"Axis {axis.value} communication failed: "
                f"slave address={config.slave_id}, error={e}"
            )
            return False

    def switch_axis(self, axis: AxisName) -> bool:
        """
        Select an axis, if it is configured

        Like the current_axis setter it only selects: nothing is sent.

        Args:
            axis: target axis

        Returns:
            True if the axis is configured, else False (the current axis is unchanged)
        """
        if axis not in self._axis_configs:
            logger.error(f"Axis {axis.value} is not configured")
            return False

        self._current_axis = axis
        logger.info(f"Switched to axis {axis.value}")
        return True

    def get_available_ports(self) -> List[PortInfo]:
        """
        Get the list of available serial ports

        Returns:
            list of PortInfo
        """
        return self._port_scanner.scan_ports()

    def connect(
        self,
        port: Optional[str] = None,
        baudrate: Optional[int] = None,
        initialize: bool = True,
        axes: Optional[Sequence[AxisName]] = None,
        overwrite_scaling: bool = False,
    ) -> None:
        """
        Connect to the servo system, and set up and verify its axes

        Each axis must answer, hold the configuration's encoder scaling
        (608Fh), and keep every value written to it. The first axis that
        fails ends the connect: the port is closed and the error names the
        axis and its slave address.

        A value the drive already holds is not written, so reconnecting to a
        rig that was left set up sends reads only. An enabled drive is written
        nothing but the motion profile (6081h, 6083h-6085h), which every move
        writes anyway; if another value differs the connect is refused.

        Args:
            port: serial port name
            baudrate: baud rate
            initialize: write the axes' parameters (False: only check that
                each answers, writing nothing; the T5 bring-up window connects so)
            axes: the axes to set up. Default: every configured axis, when the
                service was built with axis_configs; only the current axis
                when it holds the default table. An empty sequence opens the
                port and touches no drive.
            overwrite_scaling: write 608Fh to a drive that holds another value
                instead of refusing it. Changing 608Fh rescales the drive's
                position; it is saved properly with tools/set_encoder_resolution.py.

        Raises:
            ConnectError: an axis does not answer (a RuntimeError, as before)
            AxisConfigMismatchError: a drive's 608Fh differs from the configuration
            MotorStateError: an enabled drive holds a value that differs
            MotorError: a drive refused or did not keep a value
        """
        if self.is_connected:
            raise ConnectError(
                f"Already connected to {self._port}: disconnect() first. A second "
                "connect() would open the port again over the session that is running."
            )
        if port is not None:
            self._port = port
        if baudrate is not None:
            self._baudrate = baudrate

        if not self._port:
            raise ServoValueError("No serial port specified")

        if axes is not None:
            touched = list(axes)
            for axis in touched:
                if axis not in self._axis_configs:
                    raise ServoValueError(f"Axis {axis.value} is not configured")
        elif self._explicit_axes:
            touched = list(self._axis_configs)
        else:
            touched = [self._current_axis]
            warnings.warn(
                "ServoService holds the default axis table, so connect() sets up only "
                f"the current axis ({self._current_axis.value}). Build it with "
                "axis_configs, the axes this rig has: connect() then sets up and "
                "verifies every one of them.",
                DeprecationWarning,
                stacklevel=2,
            )

        # What a connection that was lost left behind (the port closed itself):
        # its objects, and above all its motors, which know what was homed. A
        # drive that was switched off meanwhile answers again as if nothing
        # had happened.
        if self._serial_port is not None or self._modbus_client is not None:
            self.disconnect(halt=False)

        logger.info(f"Connecting to servo system: {self._port} @ {self._baudrate}")

        # One try around everything: whatever fails, the port is closed. A
        # leaked open handle blocks reconnecting on Windows.
        try:
            from ..simulation import get_bus, is_simulator_port

            if is_simulator_port(self._port):
                # The simulated bus starts with the default axes; add any custom ones
                get_bus(self._port).ensure_axes(self._axis_configs.values())

            # Create the serial port
            self._serial_port = SerialPort(
                port=self._port,
                baudrate=self._baudrate,
                timeout=self._timeout,
            )
            self._serial_port.open()

            # Create the Modbus client
            self._modbus_client = ModbusClient(
                serial_port=self._serial_port,
                timeout=self._timeout,
                retries=self._retries,
            )

            # Create motor instances
            self._motors = {}
            self._connected_axes = []
            for axis_name, config in self._axis_configs.items():
                self._motors[axis_name] = Motor(
                    modbus_client=self._modbus_client,
                    slave_id=config.slave_id,
                    timing=self._timing,
                )

            # Every axis is looked at before any axis is written: a connect
            # that is refused leaves the whole bus as it found it
            for axis in touched:
                self._verify_motor_communication(axis)
            if initialize and not overwrite_scaling:
                for axis in touched:
                    self._require_scaling(axis, self._axis_configs[axis])
            for axis in touched:
                if initialize:
                    self.initialize_motor_parameters(
                        axis, verbose=True, overwrite_scaling=overwrite_scaling
                    )
                else:
                    self._mark_connected(axis)
        except BaseException:
            self.disconnect(halt=False)  # this session has started nothing to halt
            raise

        if initialize:
            logger.info("Servo system connected successfully")
        else:
            logger.info("Servo system connected (no parameters written)")

    def _verify_motor_communication(self, axis: AxisName) -> None:
        """
        Check that an axis' drive answers, by reading its status word

        Raises:
            ConnectError: naming the axis and its slave address
        """
        config = self._axis_configs[axis]
        try:
            status_word = self._motors[axis].read_status_word()
        except Exception as e:
            raise ConnectError(
                f"Axis {axis.value} (slave {config.slave_id}) does not answer. Check its "
                f"power, its wiring and its slave address. Original error: {e}"
            ) from e
        logger.info(
            f"Motor communication verified: axis={axis.value}, "
            f"slave address={config.slave_id}, status word=0x{status_word:04X}"
        )

    def _require_scaling(self, axis: AxisName, config: AxisConfig) -> None:
        """
        Refuse a drive whose encoder resolution (608Fh) is not the configuration's

        Raises:
            AxisConfigMismatchError
        """
        wanted = (config.encoder_resolution, config.encoder_resolution_denominator)
        held = self._motors[axis].read_encoder_resolution()
        if held != wanted:
            raise AxisConfigMismatchError(
                f"Axis {axis.value} (slave {config.slave_id}): the drive's encoder resolution "
                f"(608Fh) is {held[0]}/{held[1]}, and the configuration says "
                f"{wanted[0]}/{wanted[1]}. Nothing was written. "
                f"Either the configuration is for another motor, or the drive was never "
                f"commissioned: tools/set_encoder_resolution.py saves 608Fh to the drive. "
                f"connect(overwrite_scaling=True) writes it for this session."
            )

    def _mark_connected(self, axis: AxisName) -> None:
        if axis not in self._connected_axes:
            self._connected_axes.append(axis)

    def disconnect(self, halt: bool = True) -> None:
        """
        Disconnect

        Once the port is closed nothing can stop an axis, so by default every
        enabled axis is halted first: a jog, or a move started with wait=False,
        would otherwise run on to its target. Nothing is disabled: the axes are
        left enabled, halted and holding position, which is what a vertical
        axis without a brake needs.

        Only axes that have answered on this connection are halted. One that
        never answered was never commanded (four axes are configured by
        default, and an instrument has one or three of them).

        Never raises because of the halt: an axis that has stopped answering,
        or a port that is gone, is logged and the port is closed all the same.
        The port is also closed if the halt is interrupted (Ctrl-C).

        Args:
            halt: halt the enabled axes first. False sends nothing at all.
        """
        logger.info("Disconnecting from the servo system")

        try:
            if halt:
                self._halt_enabled_axes()
        finally:
            self._motors.clear()
            self._connected_axes = []

            if self._modbus_client is not None:
                self._modbus_client.disconnect()
                self._modbus_client = None

            if self._serial_port is not None:
                self._serial_port.close()
                self._serial_port = None

    def _halt_enabled_axes(self) -> None:
        """Halt every axis that has answered and is enabled. Never raises (an interrupt aside)."""
        client = self._modbus_client
        if client is None or not client.is_connected:
            return
        answered = [(axis, motor) for axis, motor in self._motors.items() if motor.has_answered]
        # First, without touching the bus: commands under way on other threads
        # give up, so that none of them holds an axis' command lock for long
        for _, motor in answered:
            motor.request_stop()
        # This Halt is the last chance to stop an axis. stop() writes nothing
        # unless the drive is enabled.
        failed = self._stop_each(
            [axis for axis, _ in answered], lambda axis: self._motors[axis].stop(wait=False)
        )
        for axis, error in failed:
            logger.error(f"Axis {axis.value} could not be halted before disconnecting: {error}")

    # The motion profile. Every move writes 6081h and the rest are safe to
    # change at rest, so these are also written to an enabled drive.
    _PROFILE_REGISTERS = (
        Registers.PROFILE_VELOCITY,
        Registers.PROFILE_ACCELERATION,
        Registers.PROFILE_DECELERATION,
        Registers.QUICK_STOP_DECELERATION,
    )

    @staticmethod
    def _planned_writes(config: AxisConfig) -> List[Tuple[RegisterDef, int]]:
        """
        Every register an axis' set-up makes sure of, with its value, in the
        order they are written
        """
        r = Registers
        speed = config.velocity_mm_to_pulses
        planned: List[Tuple[RegisterDef, int]] = [
            # CiA402 control (2002h:01h = 0): PP and HM do not work in the
            # NiMotion modes, and the factory default is 4 (open loop)
            (r.CONTROL_MODE, 0),
            (r.ENCODER_RESOLUTION_NUM, config.encoder_resolution),
            (r.ENCODER_RESOLUTION_DEN, config.encoder_resolution_denominator),
            (r.GEAR_RATIO_NUM, config.gear_ratio_numerator),
            (r.GEAR_RATIO_DEN, config.gear_ratio_denominator),
            # Motion limits, then the motion profile, so that moves do not
            # depend on what was last stored in the drive; Halt (Stop, jog
            # release) decelerates with 6084h. The drive caps the profile at
            # the limits without reporting an error, so the limits go first.
            (r.MAX_PROFILE_VELOCITY, speed(config.max_velocity)),
            (r.MAX_ACCELERATION, speed(config.max_acceleration)),
            (r.MAX_DECELERATION, speed(config.max_acceleration)),
            (r.PROFILE_VELOCITY, speed(config.default_velocity)),
            (r.PROFILE_ACCELERATION, speed(config.default_acceleration)),
            (r.PROFILE_DECELERATION, speed(config.default_deceleration)),
            (r.QUICK_STOP_DECELERATION, speed(config.quick_stop_deceleration)),
            # The drive's own homing timeout defaults to 0 ms: homing would
            # time out at once
            (r.HOMING_TIMEOUT, config.homing_timeout),
            (r.BLOCKING_TORQUE, config.blocking_torque),
            (r.BLOCKING_TIME, config.blocking_time),
            # Always made sure of, 0x00 included, so that a value left by an
            # earlier configuration cannot linger
            (r.POLARITY, config.driver_polarity),
        ]
        if config.position_window is not None:
            planned.append((r.POSITION_WINDOW, config.mm_to_pulses(config.position_window)))

        inputs = (
            (r.DI1_FUNCTION, r.DI1_LOGIC, config.di1_function, config.di1_logic),
            (r.DI2_FUNCTION, r.DI2_LOGIC, config.di2_function, config.di2_logic),
            (r.DI3_FUNCTION, r.DI3_LOGIC, config.di3_function, config.di3_logic),
        )
        for function_register, logic_register, function, logic in inputs:
            if function is not None:
                planned += [(function_register, int(function)), (logic_register, logic)]

        # Position restore and drive software limits (the T5 tilt). Only when
        # configured, so the servo axes keep what their drives hold.
        if config.position_restore_mode is not None:
            if config.position_restore_mode not in (0, 1):
                raise ServoValueError(
                    f"Position restore mode must be 0 or 1, not {config.position_restore_mode}"
                )
            planned.append((r.POSITION_RESTORE_MODE, config.position_restore_mode))
        if config.restore_blocking_position is not None:
            planned.append((r.RESTORE_BLOCKING_POSITION, config.restore_blocking_position))
        if config.drive_limit_min is not None and config.drive_limit_max is not None:
            low = config.limit_to_counts(config.drive_limit_min)
            high = config.limit_to_counts(config.drive_limit_max)
            if low > high:
                raise ServoValueError(f"Software limit minimum {low} is above the maximum {high}")
            planned += [(r.SOFTWARE_LIMIT_MIN, low), (r.SOFTWARE_LIMIT_MAX, high)]

        if config.has_brake:
            # The brake is on DO1 (AxisConfig refuses another output)
            function = DOFunction.BRAKE if config.brake_auto_control else DOFunction.GENERAL
            planned += [(r.DO1_FUNCTION, int(function)), (r.DO1_LOGIC, config.brake_do_logic)]

        return planned

    def initialize_motor_parameters(
        self,
        axis: Optional[AxisName] = None,
        verbose: bool = True,
        config: Optional[AxisConfig] = None,
        overwrite_scaling: bool = False,
    ) -> None:
        """
        Set an axis' drive up as its AxisConfig says, and verify it

        Makes sure of: CiA402 control mode, encoder resolution (608Fh), gear
        ratio (6091h), motion limits (607Fh, 60C5h, 60C6h) and profile (6081h,
        6083h-6085h), homing timeout, stall homing parameters, polarity
        (607Eh), the digital inputs, and where configured the position
        restore, the drive's software limits and the brake output.

        Each value is read first and written only if the drive holds another;
        a written value is read back. A drive that already holds every value
        receives no write.

        Args:
            axis: axis name (None uses the current axis)
            verbose: whether to log what was written
            config: use this configuration instead of the axis' own (the bring-up
                window uses it for open drive limits)
            overwrite_scaling: write 608Fh to a drive that holds another value
                instead of refusing it

        Raises:
            AxisConfigMismatchError: the drive's 608Fh differs from the
                configuration; nothing has been written
            MotorStateError: the drive is enabled and holds a value that
                differs (the motion profile aside, which is written)
            MotorError: the drive refused or did not keep a value
        """
        if not self.is_connected:
            raise MotorError("Not connected to the servo system")

        if axis is None:
            axis = self._current_axis

        motor = self.get_motor(axis)
        if config is None:
            config = self.get_axis_config(axis)
        who = f"Axis {axis.value} (slave {config.slave_id})"
        planned = self._planned_writes(config)

        # With the power stage on (Operation Enabled, or holding in Quick Stop
        # Active) the drive is written no set-up value
        status_word = motor.read_status_word()
        state = decode_status_word(status_word)
        powered = state in (DriveState.OPERATION_ENABLED, DriveState.QUICK_STOP_ACTIVE)

        # The scaling first, before any write: 608Fh turns counts into
        # millimetres, and writing it rescales the position the drive reports
        if not overwrite_scaling:
            self._require_scaling(axis, config)

        written = []
        left = []  # profile values that differ on an axis that is moving
        at_rest: Optional[bool] = None
        setup_changed = False
        try:
            for register, value in planned:
                label = motor.register_label(register)
                if powered:
                    on_drive = motor.read_register(register)
                    if on_drive == value:
                        continue
                    if register not in self._PROFILE_REGISTERS:
                        raise MotorStateError(
                            f"{who}: {label} is {on_drive} on the drive and {value} in the "
                            f"configuration, and the drive's power stage is on ({state.value}). "
                            f"Only the motion profile is written to such a drive: disable it, "
                            f"then connect again. connect(initialize=False) reaches it "
                            f"without writing, to stop or disable it."
                        )
                    # The profile is safe to write to an axis that stands still. To
                    # one that is moving it is not: the move in flight would take
                    # the new speed and ramps at once.
                    if at_rest is None:
                        at_rest = self._at_rest(motor)
                    if not at_rest:
                        left.append(label)
                        continue
                try:
                    if motor.ensure(register, value):
                        written.append(f"{label} = {value}")
                        setup_changed = setup_changed or register not in self._PROFILE_REGISTERS
                except MotorError as e:
                    # The write may have reached the drive before it failed
                    setup_changed = setup_changed or register not in self._PROFILE_REGISTERS
                    raise MotorError(f"{who}: {e}") from e
        finally:
            if setup_changed:
                # Scaling, polarity or a limit may be among them: the frame
                # moved, also if a later value then failed
                motor.clear_homed("its drive's set-up was changed")

        if config.has_brake:
            # Not a register: how long enable() waits for the brake to release
            motor.set_brake_release_delay(config.brake_release_delay_ms)
        # Not a register either: how far from its target a move may end
        motor.arrival_tolerance = (
            None
            if config.arrival_tolerance is None
            else max(1, config.mm_to_pulses(config.arrival_tolerance))
        )

        self._mark_connected(axis)
        if left:
            logger.warning(
                f"{who}: the axis is moving, so its profile was left as it is ("
                + ", ".join(left)
                + "). The next move sets its own speed; the ramps are set the next "
                "time the axis is set up at rest."
            )
        if verbose:
            if written:
                logger.info(f"{who}: wrote " + ", ".join(written))
            else:
                logger.info(f"{who}: already set up, nothing written")

    @staticmethod
    def _at_rest(motor: Motor) -> bool:
        """An enabled axis stands still: no speed, and its last move has ended"""
        status = motor.get_status(fields=("state", "velocity"))
        return status.velocity == 0 and status.is_target_reached

    def _require_set_up(self, axis: AxisName) -> None:
        """
        Raise unless the axis was set up (or, with connect(initialize=False),
        verified) on this connection

        Selecting an axis sends nothing, so an axis that connect() was not
        given may hold another configuration: factory polarity, no limit
        inputs. Enabling or moving it is refused; stopping it and reading it
        never are.
        """
        if axis not in self._connected_axes:
            raise MotorStateError(
                f"Axis {axis.value} was not set up on this connection: its drive may hold "
                f"another configuration (polarity, limit inputs). connect() sets up the "
                f"axes it is given; for one more, call initialize_motor_parameters(axis)."
            )

    # ==================== Axis Access ====================

    def get_motor(self, axis: Optional[AxisName] = None) -> Motor:
        """
        Get a motor instance

        Args:
            axis: axis name (None uses the current axis)

        Returns:
            Motor instance
        """
        if not self.is_connected:
            raise MotorError("Not connected to the servo system")

        if axis is None:
            axis = self._current_axis

        if axis not in self._motors:
            raise ServoValueError(f"Axis {axis.value} is not configured")

        return self._motors[axis]

    def get_axis_config(self, axis: Optional[AxisName] = None) -> AxisConfig:
        """
        Get an axis configuration

        Args:
            axis: axis name (None uses the current axis)

        Returns:
            AxisConfig
        """
        if axis is None:
            axis = self._current_axis
        return self._axis_configs[axis]

    # ==================== Status Reading ====================

    def get_axis_status(self, axis: Optional[AxisName] = None) -> AxisStatus:
        """
        Get the axis status

        Args:
            axis: axis name (None uses the current axis)

        Returns:
            AxisStatus
        """
        if axis is None:
            axis = self._current_axis

        config = self.get_axis_config(axis)

        if not self.is_connected:
            return AxisStatus(
                axis=axis,
                connected=False,
                state=DriveState.UNKNOWN,
                position_mm=0.0,
                velocity_mm_s=0.0,
                is_enabled=False,
                is_fault=False,
                is_homed=False,
                is_target_reached=False,
                error_code=0,
                status_word=0,
            )

        motor = self.get_motor(axis)
        status = motor.get_status()

        return AxisStatus(
            axis=axis,
            connected=True,
            state=status.state,
            position_mm=config.pulses_to_mm(status.position or 0),
            velocity_mm_s=config.rpm_to_mm_s(status.velocity or 0),
            is_enabled=status.state == DriveState.OPERATION_ENABLED,
            is_fault=status.is_fault,
            is_homed=self.is_homed(axis),  # after the read: a fault it showed counts
            is_target_reached=status.is_target_reached,
            error_code=status.error_code,
            status_word=status.status_word,
            torque=status.torque or 0,
            operation_mode=status.operation_mode or 0,
        )

    def get_all_axis_status(self) -> Dict[AxisName, AxisStatus]:
        """
        Get the status of all axes

        Returns:
            dictionary of axis statuses
        """
        return {axis: self.get_axis_status(axis) for axis in self._axis_configs.keys()}

    def get_position(self, axis: Optional[AxisName] = None) -> float:
        """
        Get the current position (mm)

        Args:
            axis: axis name

        Returns:
            position (mm)
        """
        if axis is None:
            axis = self._current_axis

        config = self.get_axis_config(axis)
        motor = self.get_motor(axis)
        position_pulses = motor.read_position()

        return config.pulses_to_mm(position_pulses)

    def get_velocity(self, axis: Optional[AxisName] = None) -> float:
        """
        Get the current velocity (mm/s)

        Args:
            axis: axis name

        Returns:
            velocity (mm/s)
        """
        if axis is None:
            axis = self._current_axis

        config = self.get_axis_config(axis)
        motor = self.get_motor(axis)
        return config.rpm_to_mm_s(motor.read_velocity())

    # ==================== Enable Control ====================

    def enable(self, axis: Optional[AxisName] = None, reset_fault: bool = False) -> None:
        """
        Enable an axis

        Args:
            axis: axis name
            reset_fault: reset a drive that is in Fault, then enable it. By
                default a drive in Fault is refused (MotorFaultError, carrying
                the drive's error code), so that a fault is never cleared unseen.

        Raises:
            MotorFaultError: the drive is in Fault and reset_fault is False
        """
        if axis is None:
            axis = self._current_axis

        logger.info(f"Enabling axis {axis.value}")
        motor = self.get_motor(axis)
        self._require_set_up(axis)
        motor.enable(reset_fault=reset_fault)

    def disable(self, axis: Optional[AxisName] = None) -> None:
        """
        Disable an axis

        Args:
            axis: axis name
        """
        if axis is None:
            axis = self._current_axis

        logger.info(f"Disabling axis {axis.value}")
        motor = self.get_motor(axis)
        motor.disable()

    def _for_all_axes(self, action: Callable[[AxisName], None], what: str) -> None:
        """
        Apply action to every connected axis, even if some fail (an axis whose
        drive has gone silent must not keep the others from being stopped/disabled)

        Raises:
            MotorError: listing every axis that failed
        """
        failures = []
        for axis in self.connected_axes:
            try:
                action(axis)
            except Exception as e:
                logger.warning(f"{what} failed on axis {axis.value}: {e}")
                failures.append(f"{axis.value}: {e}")
        if failures:
            raise MotorError(f"{what} failed on " + "; ".join(failures))

    def _stop_each(
        self, axes: List[AxisName], stop: Callable[[AxisName], None]
    ) -> List[Tuple[AxisName, Exception]]:
        """
        Stop several axes on one bus. Every axis gets one attempt first, and
        only then do the axes that failed get the usual retries: an axis that
        does not answer costs the others one timeout, not a request's worth.

        Returns:
            The axes that could not be stopped, each with its error
        """
        client = self._modbus_client
        retry = []
        for axis in axes:
            try:
                if client is None:
                    stop(axis)
                else:
                    with client.attempts(1):
                        stop(axis)
            except Exception:
                retry.append(axis)
        failed: List[Tuple[AxisName, Exception]] = []
        for axis in retry:
            try:
                stop(axis)
            except Exception as e:
                failed.append((axis, e))
        return failed

    def enable_all(self) -> None:
        """Enable all axes"""
        self._for_all_axes(self.enable, "Enable")

    def disable_all(self) -> None:
        """Disable all axes"""
        self._for_all_axes(self.disable, "Disable")

    def quick_stop(self, axis: Optional[AxisName] = None) -> None:
        """
        Quick stop

        Args:
            axis: axis name (None stops the current axis)
        """
        if axis is None:
            axis = self._current_axis

        logger.warning(f"Quick stop on axis {axis.value}")
        motor = self.get_motor(axis)
        motor.quick_stop()

    def quick_stop_all(self, axes: Optional[Sequence[AxisName]] = None) -> None:
        """
        Quick stop several axes. An axis that does not answer is tried once,
        and again only after every other axis has had its stop.

        Args:
            axes: the axes, in the order to stop them (name the one that is
                moving first). None: every connected axis.

        Raises:
            MotorError: listing every axis that failed
        """
        self._stop_all(axes, lambda axis: self.quick_stop(axis), "Quick stop")

    def stop_all(self, axes: Optional[Sequence[AxisName]] = None) -> None:
        """
        Halt several axes, without waiting for them to come to rest (each gets
        the Halt of stop(wait=False)). An axis that does not answer is tried
        once, and again only after every other axis has had its Halt.

        Args:
            axes: the axes, in the order to stop them (name the one that is
                moving first). None: every connected axis.

        Raises:
            MotorError: listing every axis that failed
        """
        self._stop_all(axes, lambda axis: self.stop(axis=axis, wait=False), "Stop")

    def _stop_all(
        self, axes: Optional[Sequence[AxisName]], stop: Callable[[AxisName], None], what: str
    ) -> None:
        failed = self._stop_each(list(self.connected_axes if axes is None else axes), stop)
        for axis, error in failed:
            logger.warning(f"{what} failed on axis {axis.value}: {error}")
        if failed:
            raise MotorError(
                f"{what} failed on " + "; ".join(f"{axis.value}: {e}" for axis, e in failed)
            )

    def fault_reset(self, axis: Optional[AxisName] = None) -> None:
        """
        Fault reset

        Args:
            axis: axis name
        """
        if axis is None:
            axis = self._current_axis

        logger.info(f"Fault reset on axis {axis.value}")
        # Homed is not cleared here: the reset looks at the drive first, and a
        # fault it finds un-homes the axis like any fault that is seen. With
        # nothing to reset, nothing is lost.
        self.get_motor(axis).fault_reset()

    # ==================== Brake Control ====================

    def release_brake(self, axis: Optional[AxisName] = None) -> None:
        """
        Release the brake

        Args:
            axis: axis name

        Note:
            Only valid for axes configured with a brake (has_brake=True)
        """
        if axis is None:
            axis = self._current_axis

        config = self.get_axis_config(axis)
        if not config.has_brake:
            logger.warning(f"Axis {axis.value} has no brake configured")
            return

        motor = self.get_motor(axis)
        motor.release_brake(
            do_number=config.brake_do_number, logic_high_release=(config.brake_do_logic == 1)
        )
        logger.info(f"Axis {axis.value} brake released")

    def engage_brake(self, axis: Optional[AxisName] = None) -> None:
        """
        Engage the brake

        Args:
            axis: axis name

        Note:
            Only valid for axes configured with a brake (has_brake=True)
        """
        if axis is None:
            axis = self._current_axis

        config = self.get_axis_config(axis)
        if not config.has_brake:
            logger.warning(f"Axis {axis.value} has no brake configured")
            return

        motor = self.get_motor(axis)
        motor.engage_brake(
            do_number=config.brake_do_number, logic_high_release=(config.brake_do_logic == 1)
        )
        logger.info(f"Axis {axis.value} brake engaged")

    def is_brake_released(self, axis: Optional[AxisName] = None) -> bool:
        """
        Check whether the brake is released

        Args:
            axis: axis name

        Returns:
            True=released, False=engaged
        """
        if axis is None:
            axis = self._current_axis

        config = self.get_axis_config(axis)
        if not config.has_brake:
            return True  # no brake is treated as released

        motor = self.get_motor(axis)
        do_state = motor.read_do_physical_state()
        do_bit = (do_state >> (config.brake_do_number - 1)) & 1

        # Determine based on logic
        if config.brake_do_logic == 1:
            return do_bit == 1  # release on high level
        else:
            return do_bit == 0  # release on low level

    def wait_for_brake_release(
        self, axis: Optional[AxisName] = None, delay_ms: Optional[int] = None
    ) -> None:
        """
        Wait for the brake to release

        Args:
            axis: axis name
            delay_ms: delay time (milliseconds); if None, uses the axis configuration's delay time

        Note:
            In automatic brake mode, call this function after enabling the motor to wait
            for the brake to fully release
        """
        if axis is None:
            axis = self._current_axis

        config = self.get_axis_config(axis)
        if not config.has_brake:
            return  # no brake, no need to wait

        if delay_ms is None:
            delay_ms = config.brake_release_delay_ms

        motor = self.get_motor(axis)
        motor.wait_for_brake_release(delay_ms)

    # ==================== Homed State ====================

    def is_homed(self, axis: Optional[AxisName] = None) -> bool:
        """
        Whether an axis has been homed on this connection and has kept its
        reference since. Sends nothing.

        The axis is homed when a homing run on it ends well: a blocking
        home(), a run started with home(wait=False) and polled to its end, or
        set_home_position(). That is lost when the drive reports a fault;
        when the drive is found no longer enabled without having been
        disabled through the library (it was switched off and on); when it
        leaves a whole request's worth of attempts in a row unanswered; when a
        homing run starts or the zero is being set; when setting the axis up
        writes anything but the motion profile; and on disconnect. The motor
        keeps it: see Motor.is_homed for what this cannot see.

        Args:
            axis: axis name
        """
        if axis is None:
            axis = self._current_axis
        motor = self._motors.get(axis)
        return motor is not None and self.is_connected and motor.is_homed

    # ==================== Without Waiting ====================

    def motion_state(self, axis: Optional[AxisName] = None) -> MotionState:
        """
        How the axis' last move stands, for a caller that started it with
        wait=False: one poll, applying the rules a blocking move applies

        It does not time out. The caller owns the deadline, and calls stop()
        when it runs out.

        Args:
            axis: axis name

        Returns:
            MotionState.IDLE (no move under way), MOVING, or DONE

        Raises:
            What a blocking move raises when it ends badly: MotorStateError on
            a fault, LimitSwitchError, MoveIncompleteError,
            MotionInterruptedError after a stop. The move is then over, and
            the next call returns IDLE.
        """
        if axis is None:
            axis = self._current_axis
        return self.get_motor(axis).poll_motion()

    def homing_state(self, axis: Optional[AxisName] = None) -> HomingState:
        """
        How the axis' last homing run stands, for a caller that started it
        with home(wait=False): one poll, applying the rules a blocking home()
        applies. When the run ends well the axis is homed.

        Args:
            axis: axis name

        Returns:
            HomingState.IDLE (no run under way), RUNNING, SETTLING, or DONE

        Raises:
            What a blocking home() raises when it ends badly: MotorStateError
            on a fault or a homing error, MotionInterruptedError after a stop.
            The run is then over, and the next call returns IDLE.
        """
        if axis is None:
            axis = self._current_axis
        return self.get_motor(axis).poll_homing()

    # ==================== Motion Control ====================

    def _speed_counts(
        self, axis: AxisName, velocity: Optional[float], unhomed: bool = False
    ) -> int:
        """
        A speed as the drive takes it, checked first

        Args:
            axis: axis name
            velocity: speed (axis units/s). None is the axis' default: what
                set_velocity() last set, or the configuration's default_velocity.
            unhomed: the axis is not homed, so it may only creep: no faster
                than its homing_velocity_high

        Returns:
            speed (pulse/s), at least 1

        Raises:
            ValueError: the speed is not positive, is above the axis'
                max_velocity (or, unhomed, its homing speed), or is less than
                one pulse per second
        """
        config = self.get_axis_config(axis)
        if velocity is None:
            velocity = self._default_speeds.get(axis, config.default_velocity)

        unit = f"{config.unit}/s"
        if not 0 < velocity <= config.max_velocity:
            raise ServoValueError(
                f"Axis {axis.value}: a speed of {velocity} {unit} is not allowed; "
                f"it must be above 0 and at most {config.max_velocity} {unit}"
            )
        if unhomed and velocity > config.homing_velocity_high:
            raise ServoValueError(
                f"Axis {axis.value} is not homed: it may move no faster than its homing "
                f"speed, {config.homing_velocity_high} {unit}, and {velocity} {unit} was "
                f"asked. Home it first."
            )
        counts = config.velocity_mm_to_pulses(velocity)
        if counts < 1:
            raise ServoValueError(
                f"Axis {axis.value}: a speed of {velocity} {unit} is less than one count "
                f"per second ({config.mm_per_pulse:.3g} {unit})"
            )
        return counts

    def move_to(
        self,
        position_mm: float,
        velocity_mm_s: Optional[float] = None,
        axis: Optional[AxisName] = None,
        wait: bool = True,
        timeout: Optional[float] = None,
        require_homed: bool = True,
    ) -> None:
        """
        Move to the specified position (absolute position)

        The axis must have been homed on this connection: before that its
        position means nothing, and neither does a target or the stroke check.

        Args:
            position_mm: target position (axis units)
            velocity_mm_s: movement velocity (axis units/s); None is the axis'
                default speed, not the speed of the move before
            axis: axis name
            wait: whether to wait for completion
            timeout: how long to wait (seconds). Default: 1.5 times what the
                move takes at its speed and acceleration, plus 5 s. When the
                wait runs out the axis is halted and MotorTimeoutError raised.
            require_homed: False moves an axis that is not homed: the caller
                vouches that the drive's position is the axis' position

        Raises:
            NotHomedError: the axis is not homed (and require_homed is True)
        """
        if axis is None:
            axis = self._current_axis

        motor = self.get_motor(axis)
        token = motor.stop_token()  # before any request: a stop from here on cancels this
        self._require_set_up(axis)

        config = self.get_axis_config(axis)

        if require_homed and not self.is_homed(axis):
            raise NotHomedError(
                f"Axis {axis.value} is not homed, so its position means nothing yet. "
                f"Home it first (home(), or set_home_position()), or pass "
                f"require_homed=False if the drive's position is known to be right."
            )

        # Check position validity
        if not config.is_position_valid(position_mm):
            raise ServoValueError(
                f"Position {position_mm}mm is outside the stroke range "
                f"[{config.stroke_min}, {config.stroke_max}]"
            )

        # Convert units
        position_pulses = config.mm_to_pulses(position_mm)
        velocity_pulses = self._speed_counts(axis, velocity_mm_s)

        logger.info(f"Axis {axis.value} moving to {position_mm}mm")

        motor.move_absolute(
            position_pulses, velocity_pulses, wait=wait, timeout=timeout, token=token
        )

    def move_by(
        self,
        distance_mm: float,
        velocity_mm_s: Optional[float] = None,
        axis: Optional[AxisName] = None,
        wait: bool = True,
        timeout: Optional[float] = None,
        require_homed: bool = True,
    ) -> None:
        """
        Relative move: by a distance from where the axis is when this is called

        On a homed axis the target is worked out here, checked against the
        stroke and sent as an absolute position. (The drive adds a relative
        set-point to the move in progress, not to where the axis is: a target
        that had passed the check could lie beyond the stroke.)

        An axis that is not homed may only creep (no faster than its
        homing_velocity_high), and its target is not checked against the
        stroke, which means nothing before homing. It gets a relative
        set-point.

        Args:
            distance_mm: movement distance (axis units)
            velocity_mm_s: movement velocity (axis units/s); None is the axis'
                default speed, not the speed of the move before
            axis: axis name
            wait: whether to wait for completion
            timeout: how long to wait (seconds); see move_to
            require_homed: False treats the axis as homed (full speed, the
                stroke checked): the caller vouches that the drive's position
                is the axis' position
        """
        if axis is None:
            axis = self._current_axis

        motor = self.get_motor(axis)
        token = motor.stop_token()  # before any request: a stop from here on cancels this
        self._require_set_up(axis)

        config = self.get_axis_config(axis)

        homed = self.is_homed(axis) or not require_homed
        velocity_pulses = self._speed_counts(axis, velocity_mm_s, unhomed=not homed)

        distance_pulses = config.mm_to_pulses(distance_mm)
        logger.info(f"Axis {axis.value} relative move {distance_mm}mm")
        if not homed:
            logger.info(f"Axis {axis.value} is not homed: the stroke is not checked")
            motor.move_relative(
                distance_pulses, velocity_pulses, wait=wait, timeout=timeout, token=token
            )
            return
        # Check the target in pulses: a position read back at the end of the
        # stroke is still inside it
        target_pulses = motor.read_position() + distance_pulses
        if not config.is_pulses_valid(target_pulses):
            raise ServoValueError(
                f"Target position {config.pulses_to_mm(target_pulses):.4f}mm is outside "
                f"the stroke range [{config.stroke_min}, {config.stroke_max}]"
            )
        motor.move_absolute(target_pulses, velocity_pulses, wait=wait, timeout=timeout, token=token)

    def jog(
        self,
        velocity_mm_s: float,
        axis: Optional[AxisName] = None,
        require_homed: bool = True,
    ) -> None:
        """
        Jog: move toward the end of the stroke until stop() is called

        A positive velocity moves toward stroke_max, a negative one toward
        stroke_min; the move ends there if it is never stopped. An axis already
        at or past that end (homing can leave it short of stroke_min) is only
        halted: it never moves against the jog direction. Returns at once.

        An axis that is not homed may only creep: a jog faster than its
        homing_velocity_high is refused.

        Args:
            velocity_mm_s: velocity (axis units/s, positive=forward, negative=reverse)
            axis: axis name
            require_homed: False treats the axis as homed (no creep limit):
                the caller vouches that the drive's position is the axis' position
        """
        if axis is None:
            axis = self._current_axis

        if velocity_mm_s == 0:
            self.stop(axis=axis, wait=False)  # a stop: never refused
            return

        motor = self.get_motor(axis)
        token = motor.stop_token()  # before any request: a stop from here on cancels this
        self._require_set_up(axis)

        config = self.get_axis_config(axis)
        # A jog faster than the axis allows runs at the limit
        homed = self.is_homed(axis) or not require_homed
        speed_pulses = self._speed_counts(
            axis, min(abs(velocity_mm_s), config.max_velocity), unhomed=not homed
        )
        target_mm = config.stroke_max if velocity_mm_s > 0 else config.stroke_min

        if (target_mm - self.get_position(axis)) * velocity_mm_s <= 0:
            logger.info(f"Axis {axis.value} jog: already at or past {target_mm}mm")
            self.stop(axis=axis, wait=False)
            return

        logger.info(f"Axis {axis.value} jog: {velocity_mm_s}mm/s toward {target_mm}mm")

        motor.move_absolute(
            config.mm_to_pulses(target_mm),
            speed_pulses,
            wait=False,
            token=token,
        )

    def stop(self, axis: Optional[AxisName] = None, wait: bool = True) -> None:
        """
        Stop motion

        Args:
            axis: axis name
            wait: whether to wait for the stop to complete
        """
        if axis is None:
            axis = self._current_axis

        logger.info(f"Stopping axis {axis.value}")
        motor = self.get_motor(axis)
        motor.request_stop()  # end a wait in progress (e.g. move_to in another thread)
        motor.stop(wait=wait)

    # ==================== Homing Control ====================

    def home(
        self,
        axis: Optional[AxisName] = None,
        method: Optional[HomingMethod] = None,
        wait: bool = True,
    ) -> None:
        """
        Perform homing

        Args:
            axis: axis name
            method: homing method (if not specified, uses the default from the axis configuration)
            wait: whether to wait for completion
        """
        if axis is None:
            axis = self._current_axis

        motor = self.get_motor(axis)
        token = motor.stop_token()  # before any request: a stop from here on cancels this
        self._require_set_up(axis)

        config = self.get_axis_config(axis)

        # If no homing method is specified, use the default from the configuration.
        # An axis without one (the T5 tilt) refuses: the drive's stored method
        # (20 on a new STM28) would search for a switch that is not there.
        if method is None:
            if config.homing_method is None:
                raise ServoValueError(
                    f"Axis {axis.value} has no homing method; set its zero with "
                    "set_home_position()"
                )
            method = HomingMethod(config.homing_method)

        # Set homing speeds
        motor.set_homing_speeds(
            high_speed=config.velocity_mm_to_pulses(config.homing_velocity_high),
            low_speed=config.velocity_mm_to_pulses(config.homing_velocity_low),
            acceleration=config.velocity_mm_to_pulses(config.homing_acceleration),
        )

        logger.info(f"Axis {axis.value} performing homing (method: {method})")
        motor.home(
            method=method,
            wait=wait,
            # as long as the drive's own homing timeout (2005h:1Ch), plus margin
            timeout=config.homing_timeout / 1000 + 5,
            token=token,
            rest_distance=max(1, abs(config.mm_to_pulses(config.homing_rest_distance))),
        )

    def home_all(self, wait: bool = True) -> None:
        """
        Home all connected axes, in the order of their home_order

        One axis at a time, lowest home_order first (on the XYG321-A stage:
        Z3, then X1 and Y2). If an axis fails, the error is raised and the
        axes after it are not started.

        Args:
            wait: whether to wait for completion. False starts every axis
                and returns, which is only possible when they all have the
                same home_order: nothing would hold the later ones back.

        Raises:
            ValueError: wait is False and the axes have different home_order
        """
        axes = []
        for axis in self.connected_axes:
            if self._axis_configs[axis].homing_method is None:
                logger.info(f"Axis {axis.value} has no homing method; not homed")
            else:
                axes.append(axis)
        axes.sort(key=lambda axis: self._axis_configs[axis].home_order)  # stable

        if not wait and len({self._axis_configs[axis].home_order for axis in axes}) > 1:
            orders = ", ".join(
                f"{axis.value}: {self._axis_configs[axis].home_order}" for axis in axes
            )
            raise ServoValueError(
                f"home_all(wait=False) cannot keep the home_order ({orders}): it would "
                f"start every axis at once. Use wait=True, or home the axes one by one."
            )

        for axis in axes:
            self.home(axis, wait=wait)

    def set_home_position(self, axis: Optional[AxisName] = None) -> None:
        """
        Set the current position as the origin (homing method 35, no motion)

        Refuses while an input configured as home switch (function 31) reads
        active, then writes the home offset 607Ch = 0 and reads it back, so
        "here" reads 0 rather than an offset left in the drive. The homing run
        enables the drive, and it stays enabled.

        Args:
            axis: axis name

        Raises:
            MotorStateError: a home switch input reads active
            MotorError: 607Ch did not read back 0
        """
        if axis is None:
            axis = self._current_axis

        motor = self.get_motor(axis)
        token = motor.stop_token()  # before any request: a stop from here on cancels this
        self._require_set_up(axis)
        active = self._active_home_switch_inputs(axis)
        if active:
            inputs = ", ".join(f"DI{n}" for n in active)
            raise MotorStateError(
                f"Home switch input {inputs} reads active on axis {axis.value}; "
                "the zero was not set"
            )
        motor.clear_homed("its zero is being set")  # the old one is gone from here on
        motor.set_home_offset(0)
        offset = motor.read_home_offset()
        if offset != 0:
            raise MotorError(f"Home offset 607Ch reads {offset} after writing 0")
        motor.set_homing_method(HomingMethod.CURRENT_POSITION_AS_HOME)
        motor.home(wait=True, token=token)

        # The run involves no motion, so nothing else tells a drive that set
        # the zero from one that took the start words and did nothing. The
        # position must read 0 as closely as the drive itself calls "there"
        # (its position window, 6067h).
        position = motor.read_position()
        config = self.get_axis_config(axis)
        if abs(position) > max(1, motor.read_register(Registers.POSITION_WINDOW)):
            motor.clear_homed("its drive did not set the zero")
            raise MotorStateError(
                f"The drive did not set the zero of axis {axis.value}: the position still "
                f"reads {config.pulses_to_mm(position):g} {config.unit}. Look for an alarm "
                "on the drive."
            )
        logger.info(f"Axis {axis.value} current position set as origin")

    def _active_home_switch_inputs(self, axis: AxisName) -> List[int]:
        """DI numbers configured as home switch (function 31) that read active now"""
        config = self.get_axis_config(axis)
        inputs = [
            (n, getattr(config, f"di{n}_logic"))
            for n in (1, 2, 3)
            if getattr(config, f"di{n}_function") == DIFunction.HOME_SWITCH
        ]
        if not inputs:
            return []
        levels = self.get_motor(axis).read_di_physical_state()
        active = []
        for n, logic in inputs:
            high = bool(levels & (1 << (n - 1)))
            if high == (logic in (1, 2)):  # 1 active high, 2 rising edge; 0 and 3 active low
                active.append(n)
        return active

    # ==================== Parameter Storage ====================

    def save_parameters(self, axis: Optional[AxisName] = None) -> None:
        """
        Save the drive's current parameters to its flash, so they survive a
        power cycle. The motor must be disabled.

        Args:
            axis: axis name
        """
        if axis is None:
            axis = self._current_axis

        logger.info(f"Saving parameters on axis {axis.value}")
        self.get_motor(axis).save_parameters()

    # ==================== Parameter Settings ====================

    def set_velocity(
        self,
        velocity_mm_s: float,
        axis: Optional[AxisName] = None,
    ) -> None:
        """
        Set the default velocity: the speed of a move that names none

        Args:
            velocity_mm_s: velocity (axis units/s)
            axis: axis name

        Raises:
            ValueError: the speed is not positive, is above the axis'
                max_velocity, or is less than one pulse per second
        """
        if axis is None:
            axis = self._current_axis

        velocity_pulses = self._speed_counts(axis, velocity_mm_s)

        motor = self.get_motor(axis)
        motor.set_profile_velocity(velocity_pulses)
        self._default_speeds[axis] = velocity_mm_s

    def set_acceleration(
        self,
        acceleration_mm_s2: float,
        axis: Optional[AxisName] = None,
    ) -> None:
        """
        Set the acceleration

        Args:
            acceleration_mm_s2: acceleration (mm/s²)
            axis: axis name
        """
        if axis is None:
            axis = self._current_axis

        config = self.get_axis_config(axis)
        acceleration_pulses = config.velocity_mm_to_pulses(acceleration_mm_s2)

        motor = self.get_motor(axis)
        motor.set_profile_acceleration(acceleration_pulses)

    def set_deceleration(
        self,
        deceleration_mm_s2: float,
        axis: Optional[AxisName] = None,
    ) -> None:
        """
        Set the deceleration

        Args:
            deceleration_mm_s2: deceleration (mm/s²)
            axis: axis name
        """
        if axis is None:
            axis = self._current_axis

        config = self.get_axis_config(axis)
        deceleration_pulses = config.velocity_mm_to_pulses(deceleration_mm_s2)

        motor = self.get_motor(axis)
        motor.set_profile_deceleration(deceleration_pulses)

    def get_profile_velocity(
        self,
        axis: Optional[AxisName] = None,
    ) -> float:
        """
        Read the profile velocity

        Args:
            axis: axis name

        Returns:
            velocity (mm/s)
        """
        if axis is None:
            axis = self._current_axis

        config = self.get_axis_config(axis)
        motor = self.get_motor(axis)
        velocity_pulses = motor.get_profile_velocity()

        return config.velocity_pulses_to_mm(velocity_pulses)

    def get_profile_acceleration(
        self,
        axis: Optional[AxisName] = None,
    ) -> float:
        """
        Read the profile acceleration

        Args:
            axis: axis name

        Returns:
            acceleration (mm/s²)
        """
        if axis is None:
            axis = self._current_axis

        config = self.get_axis_config(axis)
        motor = self.get_motor(axis)
        acceleration_pulses = motor.get_profile_acceleration()

        return config.velocity_pulses_to_mm(acceleration_pulses)

    def get_profile_deceleration(
        self,
        axis: Optional[AxisName] = None,
    ) -> float:
        """
        Read the profile deceleration

        Args:
            axis: axis name

        Returns:
            deceleration (mm/s²)
        """
        if axis is None:
            axis = self._current_axis

        config = self.get_axis_config(axis)
        motor = self.get_motor(axis)
        deceleration_pulses = motor.get_profile_deceleration()

        return config.velocity_pulses_to_mm(deceleration_pulses)

    # ==================== Context Management ====================

    def __enter__(self) -> "ServoService":
        """Context manager entry"""
        if self._port:
            self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:  # type: ignore
        """Context manager exit: halts the enabled axes and closes the port, also on an error"""
        self.disconnect()

    def __repr__(self) -> str:
        status = "connected" if self.is_connected else "disconnected"
        return f"ServoService({self._port}, {status})"
