"""
Axis Configuration Module

AxisConfig: everything the library needs to know about one axis. The tables
for the stages it knows are in servo_service/rigs.py.
"""

import math
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Dict, Optional

from ..errors import ServoValueError

if TYPE_CHECKING:
    pass

INT32_MIN = -(2**31)
INT32_MAX = 2**31 - 1


class AxisName(Enum):
    """Axis name enumeration"""

    Z4 = "Z4"
    Y2 = "Y2"
    Z3 = "Z3"
    X1 = "X1"
    T5 = "T5"  # plate tilter tilt motor (STM2851 stepper)


@dataclass(frozen=True)
class AxisConfig:
    """
    The configuration of one axis. Build it by keyword.

    It cannot be changed once built, so a table can be shared safely. A rig
    that differs makes its own copy: dataclasses.replace(config, field=value).
    """

    name: AxisName
    """Axis name"""

    slave_id: int
    """Modbus slave address"""

    model: str
    """Motor model"""

    motor_power: int
    """Motor power (W)"""

    has_brake: bool
    """Whether a brake is present"""

    ball_screw_lead: float
    """
    Travel per motor revolution, in axis units: the ball screw lead (mm/rev),
    or 360 for a direct-drive rotary axis (°/rev)
    """

    max_velocity: float
    """Maximum velocity (mm/s); written to the drive's limit 607Fh on connect"""

    stroke_min: float
    """Minimum stroke value (mm)"""

    stroke_max: float
    """Maximum stroke value (mm)"""

    # Encoder parameters (608Fh)
    encoder_resolution: int
    """
    Encoder resolution numerator - pulses per revolution (608Fh:01). It scales
    every position and speed, so it has no default: connect() refuses a drive
    that holds another value (see tools/set_encoder_resolution.py)
    """

    # Datasheet figures: kept for reference, used by nothing
    positioning_accuracy: Optional[float] = None
    """Positioning accuracy (mm)"""

    repeat_accuracy: Optional[float] = None
    """Repeat positioning accuracy (mm)"""

    max_payload_horizontal: Optional[float] = None
    """Maximum horizontal payload (kg)"""

    max_payload_vertical: Optional[float] = None
    """Maximum vertical payload (kg)"""

    arrival_tolerance: Optional[float] = None
    """
    How far from its target an absolute move may end, axis units. Farther, and
    the move raises MoveIncompleteError although the drive called it done.
    None: 20 times the drive's position window, and at least 1000 counts.
    """

    homing_rest_distance: float = 1.0
    """
    How far from its home position a finished homing run may leave the axis,
    axis units (X1 comes to rest up to 0.3 mm from it). It tells a run that
    was over before anyone looked from a drive that never started one: see
    Motor.home_rest_distance.
    """

    position_window: Optional[float] = None
    """
    6067h, axis units: the drive reports "target reached" within this distance
    of the target. It decides only when the drive says so; the servo holds the
    exact target whatever it is. None: not written, the drive keeps its own.
    """

    encoder_resolution_denominator: int = 1
    """Encoder resolution denominator - motor revolutions (608Fh:02)"""

    # Gear ratio parameters (6091h)
    gear_ratio_numerator: int = 1
    """Gear ratio numerator - motor shaft revolutions (6091h:01)"""

    gear_ratio_denominator: int = 1
    """Gear ratio denominator - drive shaft revolutions (6091h:02)"""

    # Default motion parameters
    default_velocity: float = 100.0
    """Default velocity (mm/s)"""

    default_acceleration: float = 500.0
    """Default acceleration (mm/s²)"""

    default_deceleration: float = 500.0
    """Default deceleration (mm/s²); also used by Halt (Stop, jog release)"""

    quick_stop_deceleration: float = 1000.0
    """Quick stop (E-stop) deceleration (mm/s²)"""

    max_acceleration: float = 5000.0
    """Acceleration and deceleration limit (mm/s²), written to 60C5h / 60C6h on
    connect. The drive caps 6083h-6085h at these limits; the X stage's drive
    held the factory 500000 units/s² (38 mm/s²), so every stop was slow."""

    # Homing parameters
    homing_velocity_high: float = 50.0
    """Homing high speed (mm/s)"""

    homing_velocity_low: float = 10.0
    """Homing low speed (mm/s)"""

    homing_acceleration: float = 100.0
    """Homing acceleration (mm/s²)"""

    homing_method: Optional[int] = None
    """Homing method (HomingMethod enum value)"""

    homing_timeout: int = 60000
    """Homing timeout (ms), default 60 seconds"""

    home_order: int = 0
    """
    Where this axis comes in home_all(): lower homes first, and a higher one is
    not started until every lower one is home. Axes with the same value do not
    depend on each other. On a stage whose Z carries a tip, Z is lower.
    """

    driver_polarity: int = 0x00
    """Driver polarity (607Eh), used to reverse direction in hardware
    - 0x00: position forward, velocity forward
    - 0x40: position forward, velocity reversed
    - 0x80: position reversed, velocity forward
    - 0xC0: position reversed, velocity reversed
    """

    # DI configuration (digital inputs)
    di1_function: Optional[int] = None
    """DI1 function number (None=not configured)"""

    di1_logic: int = 0
    """DI1 logic (0=active low, 1=active high)"""

    di2_function: Optional[int] = None
    """DI2 function number"""

    di2_logic: int = 0
    """DI2 logic"""

    di3_function: Optional[int] = None
    """DI3 function number"""

    di3_logic: int = 0
    """DI3 logic"""

    # Stall homing parameters
    blocking_torque: int = 300
    """Stall homing torque threshold (0.1% units, 300=30%)"""

    blocking_time: int = 500
    """Stall detection time (ms)"""

    # Brake configuration (only valid when has_brake=True)
    brake_do_number: int = 1
    """DO port number used by the brake (default DO1)"""

    brake_do_logic: int = 1
    """Brake DO logic (0=release on low level, 1=release on high level)"""

    brake_release_delay_ms: int = 500
    """Brake release delay (ms)"""

    brake_auto_control: bool = True
    """Whether to enable automatic brake control (True=follows motor enable state)"""

    # Axis unit and the stepper settings (T5 tilt, spec section 5). None leaves
    # the drive's own value untouched, so the servo axes are unaffected.
    unit: str = "mm"
    """Axis unit: positions are in it and speeds in it per second ("mm" or "°")"""

    position_restore_mode: Optional[int] = None
    """2005h:18h position restore at power-up: 0 multi-turn, 1 single turn (None: not written)"""

    restore_blocking_position: Optional[int] = None
    """2005h:1Dh raw value: where single-turn restore cuts the circle (None: not written)"""

    drive_limit_min: Optional[float] = None
    """607Dh:01h drive software limit, axis units; -math.inf means open (None: not written)"""

    drive_limit_max: Optional[float] = None
    """607Dh:02h drive software limit, axis units; math.inf means open (None: not written)"""

    def __post_init__(self) -> None:
        if (self.drive_limit_min is None) != (self.drive_limit_max is None):
            raise ServoValueError("drive_limit_min and drive_limit_max are set together")
        if self.brake_do_number != 1:
            raise ServoValueError(
                f"brake_do_number is {self.brake_do_number}: only DO1 is supported for the brake"
            )

    @property
    def stroke(self) -> float:
        """Effective stroke (mm)"""
        return self.stroke_max - self.stroke_min

    @property
    def mm_per_pulse(self) -> float:
        """Displacement per pulse (mm/pulse)"""
        return self.ball_screw_lead / self.encoder_resolution

    @property
    def pulses_per_mm(self) -> float:
        """Pulses per millimeter (pulse/mm)"""
        return self.encoder_resolution / self.ball_screw_lead

    def mm_to_pulses(self, mm: float) -> int:
        """
        Convert millimeters to pulses, rounded to the nearest pulse

        Args:
            mm: value in millimeters

        Returns:
            value in pulses
        """
        return round(mm * self.pulses_per_mm)

    def pulses_to_mm(self, pulses: int) -> float:
        """
        Convert pulses to millimeters

        Args:
            pulses: value in pulses

        Returns:
            value in millimeters
        """
        return pulses * self.mm_per_pulse

    def limit_to_counts(self, value: float) -> int:
        """
        A drive limit in axis units as INT32 user units (607Dh). Values beyond
        the INT32 range, and ±math.inf ("open"), clamp to it.
        """
        if math.isinf(value):
            return INT32_MAX if value > 0 else INT32_MIN
        return max(INT32_MIN, min(INT32_MAX, self.mm_to_pulses(value)))

    def velocity_mm_to_pulses(self, velocity_mm_s: float) -> int:
        """
        Velocity: convert mm/s to pulse/s, rounded to the nearest pulse/s

        Args:
            velocity_mm_s: velocity (mm/s)

        Returns:
            velocity (pulse/s)
        """
        return round(velocity_mm_s * self.pulses_per_mm)

    def velocity_pulses_to_mm(self, velocity_pulses_s: int) -> float:
        """
        Velocity: convert pulse/s to mm/s

        Args:
            velocity_pulses_s: velocity (pulse/s)

        Returns:
            velocity (mm/s)
        """
        return velocity_pulses_s * self.mm_per_pulse

    def rpm_to_mm_s(self, rpm: float) -> float:
        """
        Convert motor speed to linear speed, signed like the position

        The actual-velocity register 606Ch reports motor rpm (unless 2006h:12h
        is changed), not user units/s, and in the motor's own direction:
        position polarity (607Eh bit 7) does not apply to it. Measured on the
        Y stage with polarity 0x80: -120 rpm while the position increased.
        With 0xC0 (velocity polarity as well) the reading is left as is;
        that case has not been measured.

        Args:
            rpm: motor speed (rpm)

        Returns:
            linear speed (mm/s), positive while the position increases
        """
        sign = -1.0 if (self.driver_polarity & 0xC0) == 0x80 else 1.0
        return sign * rpm * self.ball_screw_lead / 60.0

    def is_position_valid(self, position_mm: float) -> bool:
        """
        Check whether the position is within the valid stroke

        Compared in pulses, as the drive holds it: the two ends of the stroke
        are inside it, and so is a position read back from the drive there.

        Args:
            position_mm: position (mm)

        Returns:
            whether the position is valid
        """
        return self.is_pulses_valid(self.mm_to_pulses(position_mm))

    def is_pulses_valid(self, pulses: int) -> bool:
        """
        Check whether a position in pulses is within the valid stroke

        Args:
            pulses: position (pulses)

        Returns:
            whether the position is valid
        """
        return self.mm_to_pulses(self.stroke_min) <= pulses <= self.mm_to_pulses(self.stroke_max)


# The tables live in servo_service/rigs.py, one per stage. This name stays for
# callers that import it from here: the ISS axis and the XYG321-A stage, every
# axis the library offers by default. rigs.py needs AxisConfig, so the import
# comes after the class.
from ..rigs import ISS_AXES, XYG321A_AXES  # noqa: E402

DEFAULT_AXIS_CONFIGS: Dict[AxisName, AxisConfig] = {**ISS_AXES, **XYG321A_AXES}


def get_axis_config(axis: AxisName) -> AxisConfig:
    """
    The library's own configuration of an axis, from whichever table has it
    (servo_service/rigs.py)

    Args:
        axis: axis name

    Returns:
        axis configuration
    """
    from ..rigs import TILTER_AXES

    if axis in DEFAULT_AXIS_CONFIGS:
        return DEFAULT_AXIS_CONFIGS[axis]
    if axis in TILTER_AXES:
        return TILTER_AXES[axis]
    raise ServoValueError(f"No table has an axis named {axis}")


def get_all_axis_configs() -> Dict[AxisName, AxisConfig]:
    """
    Get all axis configurations

    Returns:
        dictionary of axis configurations
    """
    return DEFAULT_AXIS_CONFIGS.copy()
