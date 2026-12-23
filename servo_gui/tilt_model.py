"""
T5 Tilt Bring-up: readings and checks

The parts of the tilt bring-up window that do not need Qt: what the drive
reports (identity and live readings), the angle at the drive's own scaling,
the read-back check after Apply, and the CSV log.
"""

import csv
import dataclasses
import math
import time
from dataclasses import dataclass
from typing import IO, Dict, List, Optional, Sequence, Tuple

from servo_service import AxisConfig, AxisName, DriveState, Motor
from servo_service.motor_control import Registers, decode_status_word
from servo_service.rigs import TILTER_AXES

from .i18n import tr
from .register_catalog import BY_NAME, expected_values

T5 = AxisName.T5
T5_ADDRESS = 5
STANDSTILL_INTERVAL_S = 0.2
STANDSTILL_COUNTS = 1  # 6064h may dither by a count at rest; 0.1 °/s moves 7 in 0.2 s


class ApplyRefused(Exception):
    """Apply did not start: the drive is in no state to take new parameters"""


def tilt_config(address: int = T5_ADDRESS, open_limits: bool = False) -> AxisConfig:
    """The T5 configuration at an address; open_limits replaces the drive limits by ±inf"""
    config = dataclasses.replace(TILTER_AXES[T5], slave_id=address)
    if open_limits:
        config = dataclasses.replace(config, drive_limit_min=-math.inf, drive_limit_max=math.inf)
    return config


@dataclass(frozen=True)
class Scale:
    """The drive's own position scaling, as read back from it"""

    resolution: Tuple[int, int]  # 608Fh:01h, :02h
    gear: Tuple[int, int]  # 6091h:01h, :02h
    polarity: int  # 607Eh

    @property
    def counts_per_turn(self) -> Optional[float]:
        """6064h user units per motor (= tilt) revolution; None if a register reads 0"""
        res_num, res_den = self.resolution
        gear_num, gear_den = self.gear
        if not (res_num and res_den and gear_num and gear_den):
            return None
        return res_num / res_den * gear_den / gear_num

    def angle(self, position: int) -> Optional[float]:
        """6064h as degrees of tilt (direct drive)"""
        per_turn = self.counts_per_turn
        return None if per_turn is None else 360.0 * position / per_turn

    def describe(self) -> str:
        return f"{self.resolution[0]}/{self.resolution[1]}"


@dataclass(frozen=True)
class Identity:
    """What the drive holds: read on connect and after anything that changes it"""

    address: int  # 200Ch:02h, the stored address
    encoder_bits: int
    scale: Scale
    control_mode: int
    restore_mode: int
    blocking_position: int
    firmware: int
    position_range: Tuple[int, int]
    home_offset: int
    software_limits: Tuple[int, int]
    inputs: Tuple[Tuple[int, int], ...]  # (function, logic) of DI1..DI3
    input_levels: int  # 200Bh:05h, bit 0 = DI1
    rated_voltage: int
    under_voltage: int
    over_voltage: int
    bus_voltage: float


def read_identity(motor: Motor) -> Identity:
    return Identity(
        address=motor.read_register(Registers.SLAVE_ADDRESS),
        encoder_bits=motor.read_register(Registers.ENCODER_BITS),
        scale=Scale(
            motor.read_encoder_resolution(),
            motor.read_gear_ratio(),
            motor.read_register(Registers.POLARITY),
        ),
        control_mode=motor.read_raw(Registers.CONTROL_MODE.address),
        restore_mode=motor.read_register(Registers.POSITION_RESTORE_MODE),
        blocking_position=motor.read_register(Registers.RESTORE_BLOCKING_POSITION),
        firmware=motor.read_register(Registers.FIRMWARE_VERSION),
        position_range=motor.read_position_range(),
        home_offset=motor.read_home_offset(),
        software_limits=motor.read_software_limits(),
        inputs=tuple(motor.read_di_config(n) for n in (1, 2, 3)),
        input_levels=motor.read_di_physical_state(),
        rated_voltage=motor.read_register(Registers.RATED_VOLTAGE),
        under_voltage=motor.read_register(Registers.UNDER_VOLTAGE_POINT),
        over_voltage=motor.read_register(Registers.OVER_VOLTAGE_POINT),
        bus_voltage=motor.read_bus_voltage(),
    )


def identity_warnings(identity: Identity, config: AxisConfig) -> List[str]:
    """What the window flags on the identity panel (spec section 10, rule 1)"""
    warnings = []
    expected = (config.encoder_resolution, config.encoder_resolution_denominator)
    if identity.scale.resolution != expected:
        warnings.append(
            tr(
                "tilt.warn_scale",
                actual=identity.scale.describe(),
                expected=f"{expected[0]}/{expected[1]}",
            )
        )
    bus = identity.bus_voltage
    if identity.rated_voltage and bus < 0.8 * identity.rated_voltage:
        warnings.append(
            tr("tilt.warn_save_voltage", bus=f"{bus:.1f}", rated=identity.rated_voltage)
        )
    if identity.under_voltage and bus - identity.under_voltage < 1.0:
        warnings.append(
            tr("tilt.warn_under_voltage", point=identity.under_voltage, bus=f"{bus:.1f}")
        )
    return warnings


@dataclass(frozen=True)
class Reading:
    """One poll of the drive"""

    status_word: int
    state: DriveState
    error_code: int
    position: int  # 6064h
    internal: int  # 6063h
    rpm: int  # 606Ch
    bus_voltage: float

    @property
    def enabled(self) -> bool:
        return self.state in (DriveState.OPERATION_ENABLED, DriveState.QUICK_STOP_ACTIVE)


def read_reading(motor: Motor) -> Reading:
    status_word = motor.read_status_word()
    return Reading(
        status_word=status_word,
        state=decode_status_word(status_word),
        error_code=motor.read_error_code(),
        position=motor.read_position(),
        internal=motor.read_register(Registers.POSITION_ACTUAL_INTERNAL),
        rpm=motor.read_velocity(),
        bus_voltage=motor.read_bus_voltage(),
    )


def is_stationary(motor: Motor, interval: float = STANDSTILL_INTERVAL_S) -> bool:
    """
    Whether 6064h stays within STANDSTILL_COUNTS over `interval` (and 606Ch is
    0). 606Ch alone cannot tell: it is whole rpm (1 rpm = 6 °/s), so slow motion
    and the end of every deceleration read 0.
    """
    before = motor.read_position()
    time.sleep(interval)
    moved = abs(motor.read_position() - before)
    return moved <= STANDSTILL_COUNTS and motor.read_velocity() == 0


def wait_for_standstill(
    motor: Motor, timeout: float, interval: float = STANDSTILL_INTERVAL_S
) -> bool:
    """Repeat is_stationary() until it holds; False if it has not within timeout"""
    deadline = time.monotonic() + timeout
    while not is_stationary(motor, interval):
        if time.monotonic() > deadline:
            return False
    return True


def apply_refusal(reading: Reading, identity: Identity, config: AxisConfig) -> Optional[str]:
    """Why Apply must not run now, or None. config is what Apply would write."""
    if reading.enabled:
        return tr("tilt.refuse_enabled")
    if reading.rpm != 0:
        return tr("tilt.refuse_moving")
    low, high = config.drive_limit_min, config.drive_limit_max
    if low is not None and high is not None and not (math.isinf(low) and math.isinf(high)):
        angle = identity.scale.angle(reading.position)
        if angle is None or not low <= angle <= high:
            shown = "?" if angle is None else f"{angle:.2f}"
            return tr("tilt.refuse_outside", angle=shown, low=f"{low:g}", high=f"{high:g}")
    return None


@dataclass(frozen=True)
class Check:
    """One register Apply writes, and the value it writes"""

    name: str
    address: int
    size: int
    signed: bool
    expected: int


def apply_checks(config: AxisConfig, include_limits: bool = True) -> List[Check]:
    """Every register initialize_motor_parameters() writes for this config (spec section 8)"""
    checks = []
    for name, value in expected_values(config).items():
        info = BY_NAME[name]
        checks.append(Check(name, info.address, info.size, info.signed, value))
    profile = (
        ("PROFILE_VELOCITY", Registers.PROFILE_VELOCITY, config.default_velocity),
        ("PROFILE_ACCELERATION", Registers.PROFILE_ACCELERATION, config.default_acceleration),
        ("PROFILE_DECELERATION", Registers.PROFILE_DECELERATION, config.default_deceleration),
        (
            "QUICK_STOP_DECELERATION",
            Registers.QUICK_STOP_DECELERATION,
            config.quick_stop_deceleration,
        ),
    )
    for name, reg, speed in profile:
        checks.append(Check(name, reg.address, 2, False, config.velocity_mm_to_pulses(speed)))
    if config.position_restore_mode is not None:
        reg = Registers.POSITION_RESTORE_MODE
        checks.append(
            Check("POSITION_RESTORE_MODE", reg.address, 1, False, config.position_restore_mode)
        )
    if config.restore_blocking_position is not None:
        reg = Registers.RESTORE_BLOCKING_POSITION
        checks.append(
            Check(
                "RESTORE_BLOCKING_POSITION", reg.address, 1, False, config.restore_blocking_position
            )
        )
    if include_limits and config.drive_limit_min is not None and config.drive_limit_max is not None:
        for name, reg, limit in (
            ("SOFTWARE_LIMIT_MIN", Registers.SOFTWARE_LIMIT_MIN, config.drive_limit_min),
            ("SOFTWARE_LIMIT_MAX", Registers.SOFTWARE_LIMIT_MAX, config.drive_limit_max),
        ):
            checks.append(Check(name, reg.address, 2, True, config.limit_to_counts(limit)))
    return checks


def readback_mismatches(motor: Motor, checks: Sequence[Check]) -> List[str]:
    """One line per register whose value differs from what Apply wrote"""
    found = []
    for check in checks:
        actual = motor.read_raw(check.address, check.size, signed=check.signed)
        if actual != check.expected:
            found.append(
                tr(
                    "tilt.mismatch",
                    name=check.name,
                    address=f"0x{check.address:04X}",
                    actual=actual,
                    expected=check.expected,
                )
            )
    return found


CSV_COLUMNS = (
    "time",
    "note",
    "address",
    "6064h",
    "6063h",
    "608Fh:01",
    "608Fh:02",
    "6091h:01",
    "6091h:02",
    "607Eh",
    "607Ch",
    "angle_deg",
    "scale",
    "status_word",
    "state",
    "603Fh",
    "2005h:18h",
    "2005h:1Dh",
    "607Dh:01",
    "607Dh:02",
    "enabled",
    "applied",
)


def record_row(
    time_text: str,
    note: str,
    address: int,
    identity: Identity,
    reading: Reading,
    applied: Optional[str],
) -> Dict[str, object]:
    """One log row: raw values and the scale used, so the angle can be recomputed later"""
    angle = identity.scale.angle(reading.position)
    return {
        "time": time_text,
        "note": note,
        "address": address,
        "6064h": reading.position,
        "6063h": reading.internal,
        "608Fh:01": identity.scale.resolution[0],
        "608Fh:02": identity.scale.resolution[1],
        "6091h:01": identity.scale.gear[0],
        "6091h:02": identity.scale.gear[1],
        "607Eh": f"0x{identity.scale.polarity:02X}",
        "607Ch": identity.home_offset,
        "angle_deg": "" if angle is None else f"{angle:.4f}",
        "scale": identity.scale.describe(),
        "status_word": f"0x{reading.status_word:04X}",
        "state": reading.state.value,
        "603Fh": f"0x{reading.error_code:04X}",
        "2005h:18h": identity.restore_mode,
        "2005h:1Dh": identity.blocking_position,
        "607Dh:01": identity.software_limits[0],
        "607Dh:02": identity.software_limits[1],
        "enabled": reading.enabled,
        "applied": applied or "no",
    }


def write_csv(rows: Sequence[Dict[str, object]], stream: IO[str]) -> None:
    writer = csv.DictWriter(stream, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
