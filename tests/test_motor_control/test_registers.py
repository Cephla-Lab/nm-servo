"""
Register definition tests

Addresses are checked against the object dictionary of the NiMotion Modbus
manual, revision B06 (documents/NiMotion_Modbus_Communication_Manual_B06_zh.pdf,
chapter 10). There is no formula from object index to Modbus address.
"""

import re

import pytest

from servo_service.motor_control.registers import RegisterDef, Registers

# (register, Modbus address, object index, sub-index) per manual B06
MANUAL_ADDRESSES = [
    (Registers.CONTROL_WORD, 0x0380, 0x6040, 0x00),
    (Registers.STATUS_WORD, 0x0381, 0x6041, 0x00),
    (Registers.ERROR_CODE, 0x037F, 0x603F, 0x00),  # 0x0382 is 6042h (VM target velocity)
    (Registers.MODES_OF_OPERATION, 0x03C2, 0x6060, 0x00),
    (Registers.MODES_OF_OPERATION_DISPLAY, 0x03C3, 0x6061, 0x00),
    (Registers.POSITION_ACTUAL_VALUE, 0x03C8, 0x6064, 0x00),
    (Registers.VELOCITY_ACTUAL_VALUE, 0x03D5, 0x606C, 0x00),
    (Registers.TARGET_POSITION, 0x03E7, 0x607A, 0x00),
    (Registers.PROFILE_VELOCITY, 0x03F8, 0x6081, 0x00),
    (Registers.PROFILE_ACCELERATION, 0x03FC, 0x6083, 0x00),
    (Registers.PROFILE_DECELERATION, 0x03FE, 0x6084, 0x00),
    (Registers.QUICK_STOP_DECELERATION, 0x0400, 0x6085, 0x00),
    (Registers.MAX_PROFILE_VELOCITY, 0x03F4, 0x607F, 0x00),
    (Registers.MAX_ACCELERATION, 0x043B, 0x60C5, 0x00),
    (Registers.MAX_DECELERATION, 0x043D, 0x60C6, 0x00),
    (Registers.ENCODER_RESOLUTION_NUM, 0x0406, 0x608F, 0x01),
    (Registers.ENCODER_RESOLUTION_DEN, 0x0408, 0x608F, 0x02),
    (Registers.GEAR_RATIO_NUM, 0x040E, 0x6091, 0x01),
    (Registers.GEAR_RATIO_DEN, 0x0410, 0x6091, 0x02),
    (Registers.HOMING_METHOD, 0x0416, 0x6098, 0x00),
    (Registers.HOMING_SPEED_HIGH, 0x0417, 0x6099, 0x01),
    (Registers.HOMING_SPEED_LOW, 0x0419, 0x6099, 0x02),
    (Registers.HOMING_ACCELERATION, 0x041B, 0x609A, 0x00),
    (Registers.DIGITAL_INPUTS, 0x044C, 0x60FD, 0x00),
    (Registers.DIGITAL_OUTPUTS, 0x044E, 0x60FE, 0x01),
    (Registers.TARGET_VELOCITY, 0x0448, 0x60FF, 0x00),
]


@pytest.mark.parametrize(
    "reg, address, index, subindex",
    MANUAL_ADDRESSES,
    ids=[r[0].name for r in MANUAL_ADDRESSES],
)
def test_address_matches_manual(reg: RegisterDef, address: int, index: int, subindex: int) -> None:
    assert (reg.address, reg.object_index, reg.object_subindex) == (address, index, subindex)


def test_gui_register_table_agrees_with_library() -> None:
    """The GUI's register catalog must not drift from Registers"""
    pytest.importorskip("PyQt5")
    from servo_gui.register_catalog import REGISTERS

    library = {
        (reg.object_index, reg.object_subindex): reg
        for reg in vars(Registers).values()
        if isinstance(reg, RegisterDef)
    }
    mismatches = []
    for info in REGISTERS:
        m = re.fullmatch(r"([0-9A-F]{4})h(?::([0-9A-F]{2})h?)?", info.index)
        assert m, info.index
        key = (int(m.group(1), 16), int(m.group(2) or "0", 16))
        reg = library.get(key)
        if reg is not None and reg.address != info.address:
            mismatches.append(
                f"{info.name} ({info.index}): GUI 0x{info.address:04X}, "
                f"library 0x{reg.address:04X}"
            )
    assert mismatches == []
