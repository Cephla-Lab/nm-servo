"""
NiMotion servo motor register definitions

Register addresses defined based on the CiA402 standard and the NiMotion
servo motor manual. Register addresses use the Modbus mapping format.
"""

from dataclasses import dataclass
from enum import IntEnum
from typing import Dict, Optional


class RegisterAccess(IntEnum):
    """Register access type"""

    READ_ONLY = 0
    READ_WRITE = 1
    WRITE_ONLY = 2


@dataclass
class RegisterDef:
    """Register definition"""

    address: int
    """Modbus address"""

    name: str
    """Register name"""

    description: str
    """Description"""

    size: int = 1
    """Number of registers (1=16-bit, 2=32-bit)"""

    access: RegisterAccess = RegisterAccess.READ_WRITE
    """Access type"""

    signed: bool = False
    """Whether the value is signed"""

    object_index: Optional[int] = None
    """Object index (CiA402)"""

    object_subindex: Optional[int] = None
    """Object sub-index"""


_RO = RegisterAccess.READ_ONLY


def _reg(
    address: int,
    name: str,
    description: str,
    index: Optional[int] = None,
    subindex: Optional[int] = None,
    *,
    size: int = 1,
    access: RegisterAccess = RegisterAccess.READ_WRITE,
    signed: bool = False,
) -> RegisterDef:
    """One catalogue entry: Modbus address, name, description, CiA402 index and sub-index"""
    return RegisterDef(
        address=address,
        name=name,
        description=description,
        size=size,
        access=access,
        signed=signed,
        object_index=index,
        object_subindex=subindex,
    )


class Registers:
    """
    NiMotion servo motor register address definitions

    There is no formula from object index to Modbus address; every address
    here must match the object dictionary in the NiMotion Modbus manual
    (documents/, revision B06, chapter 10).
    """

    # ==================== Control mode ====================
    # Control mode selection (2002h:01h): 0 = CiA402; 1-4 = NiMotion modes
    CONTROL_MODE = _reg(0x00B1, "ControlMode", "Control mode selection (0 = CiA402)", 0x2002, 0x01)

    # ==================== CiA402 control registers ====================
    CONTROL_WORD = _reg(0x0380, "ControlWord", "Control word", 0x6040, 0x00)
    STATUS_WORD = _reg(0x0381, "StatusWord", "Status word", 0x6041, 0x00, access=_RO)
    # Modes of operation setting (6060h)
    # Note: Per the NiMotion manual, 6060h maps to Modbus address 0x03C2
    MODES_OF_OPERATION = _reg(
        0x03C2, "ModesOfOperation", "Modes of operation setting", 0x6060, 0x00
    )
    # Modes of operation display (6061h)
    # Note: Per the NiMotion manual, 6061h maps to Modbus address 0x03C3
    MODES_OF_OPERATION_DISPLAY = _reg(
        0x03C3, "ModesOfOperationDisplay", "Modes of operation display", 0x6061, 0x00, access=_RO
    )

    # ==================== Position control registers ====================
    # Target position (607Ah) - 32-bit
    # Per the NiMotion manual: 607Ah → Modbus 0x03E7
    TARGET_POSITION = _reg(
        0x03E7, "TargetPosition", "Target position", 0x607A, 0x00, size=2, signed=True
    )
    # Actual position (6064h) - 32-bit
    # Per the NiMotion manual: 6064h → Modbus 0x03C8
    POSITION_ACTUAL_VALUE = _reg(
        0x03C8,
        "PositionActualValue",
        "Actual position",
        0x6064,
        0x00,
        size=2,
        access=_RO,
        signed=True,
    )
    # Position following error (60F4h) - 32-bit
    # Per the NiMotion manual: 60F4h → Modbus 0x0440
    FOLLOWING_ERROR_ACTUAL = _reg(
        0x0440,
        "FollowingErrorActual",
        "Position following error",
        0x60F4,
        0x00,
        size=2,
        access=_RO,
        signed=True,
    )

    # ==================== Velocity control registers ====================
    # Target velocity (60FFh) - 32-bit
    # Per the NiMotion manual: 60FFh → Modbus 0x0448
    TARGET_VELOCITY = _reg(
        0x0448, "TargetVelocity", "Target velocity", 0x60FF, 0x00, size=2, signed=True
    )
    # Actual velocity (606Ch) - 32-bit
    # Per the NiMotion manual: 606Ch → Modbus 0x03D5
    VELOCITY_ACTUAL_VALUE = _reg(
        0x03D5,
        "VelocityActualValue",
        "Actual velocity",
        0x606C,
        0x00,
        size=2,
        access=_RO,
        signed=True,
    )
    # Profile velocity (6081h) - 32-bit
    # Per the NiMotion manual: 6081h → Modbus 0x03F8
    PROFILE_VELOCITY = _reg(0x03F8, "ProfileVelocity", "Profile velocity", 0x6081, 0x00, size=2)

    # ==================== Acceleration/deceleration registers ====================
    # Profile acceleration (6083h) - 32-bit
    # Per the NiMotion manual: 6083h → Modbus 0x03FC
    PROFILE_ACCELERATION = _reg(
        0x03FC, "ProfileAcceleration", "Profile acceleration", 0x6083, 0x00, size=2
    )
    # Profile deceleration (6084h) - 32-bit
    # Per the NiMotion manual: 6084h → Modbus 0x03FE
    PROFILE_DECELERATION = _reg(
        0x03FE, "ProfileDeceleration", "Profile deceleration", 0x6084, 0x00, size=2
    )
    # Quick stop deceleration (6085h) - 32-bit
    # Per the NiMotion manual: 6085h → Modbus 0x0400
    QUICK_STOP_DECELERATION = _reg(
        0x0400, "QuickStopDeceleration", "Quick stop deceleration", 0x6085, 0x00, size=2
    )

    # ==================== Motion limits ====================
    # B06 5.3: 6081h is limited by 607Fh, 6083h by 60C5h, 6084h by 60C6h, and
    # 500000 is the factory setting of all three. The X stage's drive capped
    # 6083h-6085h when they were written, but kept a 6081h above its 607Fh.
    # Max profile velocity (607Fh) - 32-bit
    MAX_PROFILE_VELOCITY = _reg(
        0x03F4, "MaxProfileVelocity", "Max profile velocity", 0x607F, 0x00, size=2
    )
    # Max acceleration (60C5h) - 32-bit
    MAX_ACCELERATION = _reg(0x043B, "MaxAcceleration", "Max acceleration", 0x60C5, 0x00, size=2)
    # Max deceleration (60C6h) - 32-bit
    MAX_DECELERATION = _reg(0x043D, "MaxDeceleration", "Max deceleration", 0x60C6, 0x00, size=2)

    # ==================== Torque control registers ====================
    # Target torque (6071h)
    # Per the NiMotion manual: 6071h → Modbus 0x03DB
    TARGET_TORQUE = _reg(0x03DB, "TargetTorque", "Target torque", 0x6071, 0x00, signed=True)
    # Actual torque (6077h)
    # Per the NiMotion manual: 6077h → Modbus 0x03E3
    TORQUE_ACTUAL_VALUE = _reg(
        0x03E3, "TorqueActualValue", "Actual torque", 0x6077, 0x00, access=_RO, signed=True
    )

    # ==================== Homing control registers ====================
    # Homing method (6098h)
    # Per the NiMotion manual: 6098h → Modbus 0x0416
    HOMING_METHOD = _reg(0x0416, "HomingMethod", "Homing method", 0x6098, 0x00, signed=True)
    # Homing high speed (6099h:01) - 32-bit
    # Per the NiMotion manual: 6099h:01 → Modbus 0x0417
    HOMING_SPEED_HIGH = _reg(
        0x0417, "HomingSpeedHigh", "Homing high speed (search for switch)", 0x6099, 0x01, size=2
    )
    # Homing low speed (6099h:02) - 32-bit
    # Per the NiMotion manual: 6099h:02 → Modbus 0x0419
    HOMING_SPEED_LOW = _reg(
        0x0419,
        "HomingSpeedLow",
        "Homing low speed (search for home)",
        0x6099,
        0x02,
        size=2,
        signed=True,
    )
    # Homing acceleration (609Ah) - 32-bit
    # Per the NiMotion manual: 609Ah → Modbus 0x041B
    HOMING_ACCELERATION = _reg(
        0x041B, "HomingAcceleration", "Homing acceleration", 0x609A, 0x00, size=2
    )
    # Homing timeout (2005h:1Ch)
    # Per the NiMotion manual: 2005h:1Ch → Modbus 0x012E
    # Important: a default value of 0 causes homing to time out immediately!
    HOMING_TIMEOUT = _reg(0x012E, "HomingTimeout", "Homing timeout (ms)", 0x2005, 0x1C)
    # Blocking homing torque threshold (2007h:13h)
    # Per the NiMotion manual: 2007h:13h → Modbus 0x0170
    BLOCKING_TORQUE = _reg(
        0x0170, "BlockingTorque", "Blocking homing torque threshold (0.1% units)", 0x2007, 0x13
    )
    # Blocking detection time (2007h:15h)
    # Per the NiMotion manual: 2007h:15h → Modbus 0x0172
    BLOCKING_TIME = _reg(0x0172, "BlockingTime", "Blocking detection time (ms)", 0x2007, 0x15)

    # ==================== DI configuration registers ====================
    DI1_FUNCTION = _reg(0x00D5, "DI1Function", "DI1 function number", 0x2003, 0x03)
    DI1_LOGIC = _reg(0x00D6, "DI1Logic", "DI1 logic (0=active low, 1=active high)", 0x2003, 0x04)
    DI2_FUNCTION = _reg(0x00D7, "DI2Function", "DI2 function number", 0x2003, 0x05)
    DI2_LOGIC = _reg(0x00D8, "DI2Logic", "DI2 logic", 0x2003, 0x06)
    DI3_FUNCTION = _reg(0x00D9, "DI3Function", "DI3 function number", 0x2003, 0x07)
    DI3_LOGIC = _reg(0x00DA, "DI3Logic", "DI3 logic", 0x2003, 0x08)
    # DI physical state monitor (200Bh:05h)
    DI_PHYSICAL_STATE = _reg(
        0x01E2,
        "DIPhysicalState",
        "DI physical state (bit0=DI1, bit1=DI2, bit2=DI3)",
        0x200B,
        0x05,
        access=_RO,
    )

    # ==================== DO configuration registers ====================
    DO1_FUNCTION = _reg(
        0x00F8, "DO1Function", "DO1 function number (0=input, 1=output, 5=brake)", 0x2004, 0x01
    )
    DO1_LOGIC = _reg(0x00F9, "DO1Logic", "DO1 logic (0=active low, 1=active high)", 0x2004, 0x02)
    # DO physical state monitor (200Bh:06h)
    DO_PHYSICAL_STATE = _reg(
        0x01E3, "DOPhysicalState", "DO physical state (bit0=DO1)", 0x200B, 0x06, access=_RO
    )
    DO_CONTROL = _reg(
        0x0374, "DOControl", "Communication DO output control (bit0=DO1)", 0x2031, 0x02
    )

    # ==================== Digital inputs/outputs ====================
    # Digital inputs (60FDh) → Modbus 0x044C
    DIGITAL_INPUTS = _reg(
        0x044C, "DigitalInputs", "Digital input state", 0x60FD, 0x00, size=2, access=_RO
    )
    # Digital outputs (60FEh) → Modbus 0x044E
    DIGITAL_OUTPUTS = _reg(
        0x044E, "DigitalOutputs", "Physical output state", 0x60FE, 0x01, size=2, access=_RO
    )

    # ==================== Parameter storage / supply ====================
    # Save all parameters (1010h:01): write 0x65766173 ("save"); reads 1 when done
    SAVE_PARAMETERS = _reg(
        0x0026, "SaveParameters", "Save all parameters to flash", 0x1010, 0x01, size=2
    )
    # Rated voltage (2000h:07h), 1 V
    RATED_VOLTAGE = _reg(0x0063, "RatedVoltage", "Rated supply voltage (V)", 0x2000, 0x07)
    BUS_VOLTAGE = _reg(0x01F7, "BusVoltage", "DC bus voltage (0.1 V)", 0x200B, 0x15, access=_RO)

    # ==================== Error code ====================
    ERROR_CODE = _reg(0x037F, "ErrorCode", "Error code", 0x603F, 0x00, access=_RO)

    # ==================== Communication configuration ====================
    SLAVE_ADDRESS = _reg(0x0230, "SlaveAddress", "Modbus slave address", 0x200C, 0x02)
    BAUDRATE = _reg(0x0231, "Baudrate", "Communication baud rate", 0x200C, 0x03)

    # ==================== Encoder configuration ====================
    # Encoder resolution - increment (608Fh:01) - 32-bit
    # Per the NiMotion manual: 608Fh:01 → Modbus 0x0406
    ENCODER_RESOLUTION_NUM = _reg(
        0x0406,
        "EncoderResolutionNum",
        "Encoder resolution numerator (encoder_increment)",
        0x608F,
        0x01,
        size=2,
    )
    # Encoder resolution - motor turns (608Fh:02) - 32-bit
    # Per the NiMotion manual: 608Fh:02 → Modbus 0x0408
    ENCODER_RESOLUTION_DEN = _reg(
        0x0408,
        "EncoderResolutionDen",
        "Encoder resolution denominator (motor_turns)",
        0x608F,
        0x02,
        size=2,
    )
    # Gear ratio - motor turns (6091h:01) - 32-bit → Modbus 0x040E
    GEAR_RATIO_NUM = _reg(
        0x040E, "GearRatioNum", "Gear ratio numerator (motor_revolutions)", 0x6091, 0x01, size=2
    )
    # Gear ratio - shaft turns (6091h:02) - 32-bit → Modbus 0x0410
    GEAR_RATIO_DEN = _reg(
        0x0410, "GearRatioDen", "Gear ratio denominator (shaft_revolutions)", 0x6091, 0x02, size=2
    )
    # Position window (6067h) - 32-bit → Modbus 0x03CD
    POSITION_WINDOW = _reg(
        0x03CD,
        "PositionWindow",
        "Position window: target reached when within this many user units",
        0x6067,
        0x00,
        size=2,
    )
    # Polarity (607Eh) - 16-bit → Modbus 0x03F3
    # Bit7: position polarity (0=forward, 1=reverse)
    # Bit6: velocity polarity (0=forward, 1=reverse)
    POLARITY = _reg(
        0x03F3, "Polarity", "Polarity setting (bit7=position, bit6=velocity)", 0x607E, 0x00
    )

    # ==================== Stepper bring-up (T5 tilt, manual B03) ====================
    # Absolute position in encoder units (6063h); 6064h x 6091h = 6063h
    POSITION_ACTUAL_INTERNAL = _reg(
        0x03C6,
        "PositionActualInternal",
        "Absolute position (encoder units)",
        0x6063,
        0x00,
        size=2,
        access=_RO,
        signed=True,
    )
    POSITION_RANGE_MIN = _reg(
        0x03E9,
        "PositionRangeMin",
        "Position range limit, minimum (user units)",
        0x607B,
        0x01,
        size=2,
        signed=True,
    )
    POSITION_RANGE_MAX = _reg(
        0x03EB,
        "PositionRangeMax",
        "Position range limit, maximum (user units)",
        0x607B,
        0x02,
        size=2,
        signed=True,
    )
    # Home offset (607Ch): where homing puts 0; method 35 makes "here" read this value
    HOME_OFFSET = _reg(
        0x03ED, "HomeOffset", "Home offset (user units)", 0x607C, 0x00, size=2, signed=True
    )
    # Software position limits (607Dh); exceeding one raises 0x8613, which pauses
    # and locks the axis without entering the Fault state (B03 table 8-1)
    SOFTWARE_LIMIT_MIN = _reg(
        0x03EF,
        "SoftwareLimitMin",
        "Software position limit, minimum (user units)",
        0x607D,
        0x01,
        size=2,
        signed=True,
    )
    SOFTWARE_LIMIT_MAX = _reg(
        0x03F1,
        "SoftwareLimitMax",
        "Software position limit, maximum (user units)",
        0x607D,
        0x02,
        size=2,
        signed=True,
    )
    # Position restore after power-up (2005h:18h, B03 6.7; not in the object
    # dictionary): 0 multi-turn absolute, 1 within a single turn
    POSITION_RESTORE_MODE = _reg(
        0x012A, "PositionRestoreMode", "Position restore: 0 multi-turn, 1 single turn", 0x2005, 0x18
    )
    # Cut point of single-turn restore (2005h:1Dh, B03 6.7); size and units unconfirmed
    RESTORE_BLOCKING_POSITION = _reg(
        0x012F,
        "RestoreBlockingPosition",
        "Single-turn restore blocking position (cut point)",
        0x2005,
        0x1D,
    )
    ENCODER_BITS = _reg(0x0075, "EncoderBits", "Encoder absolute bits", 0x2000, 0x19, size=2)
    UNDER_VOLTAGE_POINT = _reg(
        0x0094, "UnderVoltagePoint", "DC bus under-voltage point (1 V)", 0x2001, 0x10
    )
    OVER_VOLTAGE_POINT = _reg(
        0x0092, "OverVoltagePoint", "DC bus over-voltage point (1 V)", 0x2001, 0x0E
    )
    FIRMWARE_VERSION = _reg(
        0x0053, "FirmwareVersion", "Firmware version", 0x1018, 0x03, size=2, access=_RO
    )


class ControlWordBits:
    """Control word bit definitions"""

    SWITCH_ON = 0x0001  # Bit 0: switch on
    ENABLE_VOLTAGE = 0x0002  # Bit 1: enable voltage
    QUICK_STOP = 0x0004  # Bit 2: quick stop (0=active)
    ENABLE_OPERATION = 0x0008  # Bit 3: enable operation
    NEW_SET_POINT = 0x0010  # Bit 4: new set-point / PP mode start
    CHANGE_SET_IMMEDIATELY = 0x0020  # Bit 5: change set-point immediately
    ABS_REL = 0x0040  # Bit 6: absolute/relative position
    FAULT_RESET = 0x0080  # Bit 7: fault reset
    HALT = 0x0100  # Bit 8: halt

    # Control word command combinations
    CMD_SHUTDOWN = 0x0006  # Shutdown
    CMD_SWITCH_ON = 0x0007  # Switch on
    CMD_ENABLE_OPERATION = 0x000F  # Enable operation
    CMD_DISABLE_OPERATION = 0x0007  # Disable operation
    CMD_DISABLE_VOLTAGE = 0x0000  # Disable voltage
    CMD_QUICK_STOP = 0x0002  # Quick stop


class StatusWordBits:
    """Status word bit definitions"""

    READY_TO_SWITCH_ON = 0x0001  # Bit 0: ready to switch on
    SWITCHED_ON = 0x0002  # Bit 1: switched on
    OPERATION_ENABLED = 0x0004  # Bit 2: operation enabled
    FAULT = 0x0008  # Bit 3: fault
    VOLTAGE_ENABLED = 0x0010  # Bit 4: voltage enabled
    QUICK_STOP = 0x0020  # Bit 5: quick stop active
    SWITCH_ON_DISABLED = 0x0040  # Bit 6: switch on disabled
    WARNING = 0x0080  # Bit 7: warning
    REMOTE = 0x0200  # Bit 9: remote control
    TARGET_REACHED = 0x0400  # Bit 10: target reached
    INTERNAL_LIMIT_ACTIVE = 0x0800  # Bit 11: internal limit active
    SET_POINT_ACK = 0x1000  # Bit 12: set-point acknowledge (PP mode)
    FOLLOWING_ERROR = 0x2000  # Bit 13: following error

    # The meaning of bits 12/13 varies with the operation mode (CiA 402):
    #   PP mode: bit12=set-point acknowledge, bit13=following error
    #   HM mode: bit12=homing attained, bit13=homing error
    HOMING_ATTAINED = 0x1000  # Bit 12 (in homing mode): homing attained
    HOMING_ERROR = 0x2000  # Bit 13 (in homing mode): homing error

    # State machine state mask
    STATE_MASK = 0x006F  # Bits 0-3, 5, 6

    # State machine state values
    STATE_NOT_READY_TO_SWITCH_ON = 0x0000
    STATE_SWITCH_ON_DISABLED = 0x0040
    STATE_READY_TO_SWITCH_ON = 0x0021
    STATE_SWITCHED_ON = 0x0023
    STATE_OPERATION_ENABLED = 0x0027
    STATE_QUICK_STOP_ACTIVE = 0x0007
    STATE_FAULT_REACTION_ACTIVE = 0x000F
    STATE_FAULT = 0x0008


class DIFunction(IntEnum):
    """What a digital input does (2003h): the function numbers of manual B06"""

    UNDEFINED = 0
    MOTOR_ENABLE = 1  # NiMotion control mode only
    ALARM_RESET = 2
    POSITIVE_LIMIT = 14
    NEGATIVE_LIMIT = 15
    HOME_SWITCH = 31


class DOFunction(IntEnum):
    """What a digital output does (2004h)"""

    GENERAL = 1  # switched over the bus
    BRAKE = 5  # the drive releases the brake when enabled, engages it when disabled


class OperationMode(IntEnum):
    """Operation mode definitions (6060h)"""

    PROFILE_POSITION = 1  # PP: profile position mode
    VELOCITY = 2  # VL: velocity mode
    PROFILE_VELOCITY = 3  # PV: profile velocity mode
    PROFILE_TORQUE = 4  # PT: profile torque mode
    HOMING = 6  # HM: homing mode
    INTERPOLATED_POSITION = 7  # IP: interpolated position mode
    CYCLIC_SYNC_POSITION = 8  # CSP: cyclic synchronous position mode
    CYCLIC_SYNC_VELOCITY = 9  # CSV: cyclic synchronous velocity mode
    CYCLIC_SYNC_TORQUE = 10  # CST: cyclic synchronous torque mode


class HomingMethod(IntEnum):
    """
    Homing methods supported by the drive (6098h)

    NiMotion Modbus manual B06, section 5.7.4, tables 5-24 and 5-25. Methods
    19-30 follow CiA402; after homing the drive moves to the zero position.
    """

    NEGATIVE_LIMIT_SWITCH = 17
    POSITIVE_LIMIT_SWITCH = 18

    # Home switch only (19, 20 start in the positive direction; 21, 22 negative)
    HOME_SWITCH_19 = 19
    HOME_SWITCH_20 = 20
    HOME_SWITCH_21 = 21
    HOME_SWITCH_22 = 22

    # Home switch + positive limit switch
    HOME_SWITCH_POSITIVE_LIMIT_23 = 23
    HOME_SWITCH_POSITIVE_LIMIT_24 = 24
    HOME_SWITCH_POSITIVE_LIMIT_25 = 25
    HOME_SWITCH_POSITIVE_LIMIT_26 = 26

    # Home switch + negative limit switch
    HOME_SWITCH_NEGATIVE_LIMIT_27 = 27
    HOME_SWITCH_NEGATIVE_LIMIT_28 = 28
    HOME_SWITCH_NEGATIVE_LIMIT_29 = 29
    HOME_SWITCH_NEGATIVE_LIMIT_30 = 30

    CURRENT_POSITION_AS_HOME = 35

    # Blocking (stall) detection at the 6099h:02 speed; threshold 2007h:13h,
    # detection time 2007h:15h
    BLOCKING_POSITIVE = 37
    BLOCKING_NEGATIVE = 38


# Register address index
REGISTER_MAP: Dict[int, RegisterDef] = {
    reg.address: reg for name, reg in Registers.__dict__.items() if isinstance(reg, RegisterDef)
}
