"""
Register Catalog

The drive registers shown in the Registers view, grouped by category.
Addresses follow the object dictionary of the NiMotion Modbus manual (B06);
tests/test_motor_control/test_registers.py checks them against
servo_service.motor_control.Registers.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Dict, List

from servo_service import AxisConfig


class Category(Enum):
    """Register category"""

    CONTROL = "control"
    POSITION = "position"
    VELOCITY = "velocity"
    HOMING = "homing"
    DI_CONFIG = "di_config"
    ENCODER = "encoder"


@dataclass(frozen=True)
class RegisterInfo:
    """One drive register"""

    name: str
    address: int  # Modbus address
    index: str  # CiA402 / NiMotion object index, e.g. "6040h" or "2005h:1Ch"
    size: int  # 1 = 16-bit, 2 = 32-bit
    access: str  # "RO" or "RW"
    signed: bool
    category: Category
    description: str
    unit: str = ""
    critical: bool = False  # writing it can stop the axis working; confirm first


REGISTERS: List[RegisterInfo] = [
    RegisterInfo(
        "CONTROL_WORD",
        0x0380,
        "6040h",
        1,
        "RW",
        False,
        Category.CONTROL,
        "Control Word - State machine control, motion trigger",
        critical=True,
    ),
    RegisterInfo(
        "STATUS_WORD",
        0x0381,
        "6041h",
        1,
        "RO",
        False,
        Category.CONTROL,
        "Status Word - State feedback, target reached detection",
    ),
    RegisterInfo(
        "MODES_OF_OPERATION",
        0x03C2,
        "6060h",
        1,
        "RW",
        False,
        Category.CONTROL,
        "Operation Mode (1=PP, 3=PV, 6=HM)",
        critical=True,
    ),
    RegisterInfo(
        "MODES_OF_OPERATION_DISPLAY",
        0x03C3,
        "6061h",
        1,
        "RO",
        False,
        Category.CONTROL,
        "Operation Mode Display - Current mode readback",
    ),
    RegisterInfo(
        "ERROR_CODE",
        0x037F,
        "603Fh",
        1,
        "RO",
        False,
        Category.CONTROL,
        "Error Code - Current fault code",
    ),
    RegisterInfo(
        "CONTROL_MODE",
        0x00B1,
        "2002h:01h",
        1,
        "RW",
        False,
        Category.CONTROL,
        "Control mode (0 = CiA402; 1-4 = NiMotion modes)",
        critical=True,
    ),
    RegisterInfo(
        "BUS_VOLTAGE",
        0x01F7,
        "200Bh:15h",
        1,
        "RO",
        False,
        Category.CONTROL,
        "DC bus voltage",
        unit="0.1 V",
    ),
    RegisterInfo(
        "TARGET_POSITION",
        0x03E7,
        "607Ah",
        2,
        "RW",
        True,
        Category.POSITION,
        "Target Position",
        unit="units",
        critical=True,
    ),
    RegisterInfo(
        "POSITION_ACTUAL",
        0x03C8,
        "6064h",
        2,
        "RO",
        True,
        Category.POSITION,
        "Actual Position",
        unit="units",
    ),
    RegisterInfo(
        "PROFILE_VELOCITY",
        0x03F8,
        "6081h",
        2,
        "RW",
        False,
        Category.POSITION,
        "Profile Velocity (PP Mode)",
        unit="units/s",
        critical=True,
    ),
    RegisterInfo(
        "PROFILE_ACCELERATION",
        0x03FC,
        "6083h",
        2,
        "RW",
        False,
        Category.POSITION,
        "Profile Acceleration",
        unit="units/s²",
        critical=True,
    ),
    RegisterInfo(
        "PROFILE_DECELERATION",
        0x03FE,
        "6084h",
        2,
        "RW",
        False,
        Category.POSITION,
        "Profile Deceleration",
        unit="units/s²",
        critical=True,
    ),
    RegisterInfo(
        "QUICK_STOP_DECELERATION",
        0x0400,
        "6085h",
        2,
        "RW",
        False,
        Category.POSITION,
        "Quick Stop Deceleration",
        unit="units/s²",
    ),
    RegisterInfo(
        "MAX_PROFILE_VELOCITY",
        0x03F4,
        "607Fh",
        2,
        "RW",
        False,
        Category.POSITION,
        "Max Profile Velocity (caps 6081h)",
        unit="units/s",
    ),
    RegisterInfo(
        "MAX_ACCELERATION",
        0x043B,
        "60C5h",
        2,
        "RW",
        False,
        Category.POSITION,
        "Max Acceleration (caps 6083h)",
        unit="units/s²",
    ),
    RegisterInfo(
        "MAX_DECELERATION",
        0x043D,
        "60C6h",
        2,
        "RW",
        False,
        Category.POSITION,
        "Max Deceleration (caps 6084h, 6085h)",
        unit="units/s²",
    ),
    RegisterInfo(
        "POLARITY",
        0x03F3,
        "607Eh",
        1,
        "RW",
        False,
        Category.POSITION,
        "Polarity (bit 7 = position, bit 6 = velocity inverted)",
        critical=True,
    ),
    RegisterInfo(
        "TARGET_VELOCITY",
        0x0448,
        "60FFh",
        2,
        "RW",
        True,
        Category.VELOCITY,
        "Target Velocity (PV Mode)",
        unit="units/s",
        critical=True,
    ),
    RegisterInfo(
        "VELOCITY_ACTUAL",
        0x03D5,
        "606Ch",
        2,
        "RO",
        True,
        Category.VELOCITY,
        "Actual Velocity",
        unit="rpm",
    ),
    RegisterInfo(
        "HOMING_METHOD",
        0x0416,
        "6098h",
        1,
        "RW",
        True,
        Category.HOMING,
        "Homing Method (17=Neg Limit, 38=Neg Blocking)",
        critical=True,
    ),
    RegisterInfo(
        "HOMING_SPEED_HIGH",
        0x0417,
        "6099h:01",
        2,
        "RW",
        False,
        Category.HOMING,
        "Homing Speed High (Search Switch)",
        unit="units/s",
    ),
    RegisterInfo(
        "HOMING_SPEED_LOW",
        0x0419,
        "6099h:02",
        2,
        "RW",
        True,
        Category.HOMING,
        "Homing Speed Low (Search Zero)",
        unit="units/s",
    ),
    RegisterInfo(
        "HOMING_ACCELERATION",
        0x041B,
        "609Ah",
        2,
        "RW",
        False,
        Category.HOMING,
        "Homing Acceleration",
        unit="units/s²",
    ),
    RegisterInfo(
        "HOMING_TIMEOUT",
        0x012E,
        "2005h:1Ch",
        1,
        "RW",
        False,
        Category.HOMING,
        "Homing Timeout (0 = times out immediately)",
        unit="ms",
        critical=True,
    ),
    RegisterInfo(
        "BLOCKING_TORQUE",
        0x0170,
        "2007h:13h",
        1,
        "RW",
        False,
        Category.HOMING,
        "Blocking Torque Threshold (0.1% unit, 300=30%)",
        unit="0.1%",
    ),
    RegisterInfo(
        "BLOCKING_TIME",
        0x0172,
        "2007h:15h",
        1,
        "RW",
        False,
        Category.HOMING,
        "Blocking Detection Time",
        unit="ms",
    ),
    RegisterInfo(
        "DI1_FUNCTION",
        0x00D5,
        "2003h:03h",
        1,
        "RW",
        False,
        Category.DI_CONFIG,
        "DI1 Function (14=PosLimit, 15=NegLimit, 31=Home)",
        critical=True,
    ),
    RegisterInfo(
        "DI1_LOGIC",
        0x00D6,
        "2003h:04h",
        1,
        "RW",
        False,
        Category.DI_CONFIG,
        "DI1 Logic (0=Active Low, 1=Active High)",
    ),
    RegisterInfo(
        "DI2_FUNCTION",
        0x00D7,
        "2003h:05h",
        1,
        "RW",
        False,
        Category.DI_CONFIG,
        "DI2 Function",
        critical=True,
    ),
    RegisterInfo(
        "DI2_LOGIC",
        0x00D8,
        "2003h:06h",
        1,
        "RW",
        False,
        Category.DI_CONFIG,
        "DI2 Logic",
    ),
    RegisterInfo(
        "DI3_FUNCTION",
        0x00D9,
        "2003h:07h",
        1,
        "RW",
        False,
        Category.DI_CONFIG,
        "DI3 Function",
        critical=True,
    ),
    RegisterInfo(
        "DI3_LOGIC",
        0x00DA,
        "2003h:08h",
        1,
        "RW",
        False,
        Category.DI_CONFIG,
        "DI3 Logic",
    ),
    RegisterInfo(
        "DI_PHYSICAL_STATE",
        0x01E2,
        "200Bh:05h",
        1,
        "RO",
        False,
        Category.DI_CONFIG,
        "DI Physical State (bit0=DI1, bit1=DI2, bit2=DI3)",
    ),
    RegisterInfo(
        "DIGITAL_INPUTS_60FD",
        0x044C,
        "60FDh",
        2,
        "RO",
        False,
        Category.DI_CONFIG,
        "CiA402 Digital Inputs (bit0=NegLimit, bit1=PosLimit)",
    ),
    RegisterInfo(
        "ENCODER_RESOLUTION_NUM",
        0x0406,
        "608Fh:01",
        2,
        "RW",
        False,
        Category.ENCODER,
        "Encoder Resolution Numerator (pulses/rev)",
        critical=True,
    ),
    RegisterInfo(
        "ENCODER_RESOLUTION_DEN",
        0x0408,
        "608Fh:02",
        2,
        "RW",
        False,
        Category.ENCODER,
        "Encoder Resolution Denominator",
    ),
    RegisterInfo(
        "GEAR_RATIO_NUM",
        0x040E,
        "6091h:01",
        2,
        "RW",
        False,
        Category.ENCODER,
        "Gear Ratio Numerator (Motor Revs)",
    ),
    RegisterInfo(
        "GEAR_RATIO_DEN",
        0x0410,
        "6091h:02",
        2,
        "RW",
        False,
        Category.ENCODER,
        "Gear Ratio Denominator (Shaft Revs)",
    ),
]

BY_NAME: Dict[str, RegisterInfo] = {reg.name: reg for reg in REGISTERS}


def expected_values(config: AxisConfig) -> Dict[str, int]:
    """
    Values the drive should hold for this axis: what
    ServoService.initialize_motor_parameters() writes on connect and axis
    switch, plus CiA402 control mode.
    """
    values = {
        "CONTROL_MODE": 0,
        "ENCODER_RESOLUTION_NUM": config.encoder_resolution,
        "ENCODER_RESOLUTION_DEN": config.encoder_resolution_denominator,
        "GEAR_RATIO_NUM": config.gear_ratio_numerator,
        "GEAR_RATIO_DEN": config.gear_ratio_denominator,
        "HOMING_TIMEOUT": config.homing_timeout,
        "BLOCKING_TORQUE": config.blocking_torque,
        "BLOCKING_TIME": config.blocking_time,
        "POLARITY": config.driver_polarity,
        "MAX_PROFILE_VELOCITY": config.velocity_mm_to_pulses(config.max_velocity),
        "MAX_ACCELERATION": config.velocity_mm_to_pulses(config.max_acceleration),
        "MAX_DECELERATION": config.velocity_mm_to_pulses(config.max_acceleration),
    }
    for n in (1, 2, 3):
        function = getattr(config, f"di{n}_function")
        if function is not None:
            values[f"DI{n}_FUNCTION"] = function
            values[f"DI{n}_LOGIC"] = getattr(config, f"di{n}_logic")
    return values
