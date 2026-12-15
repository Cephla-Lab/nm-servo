"""
What the library knows about the drive is the library's to offer: the fault
codes, and the list of registers a set-up makes sure of
"""

import dataclasses

from servo_service import AxisName, ServoService
from servo_service.motor_control import FAULT_CODES, Registers, describe_fault
from servo_service.rigs import ISS_AXES, XYG321A_AXES

Y2, Z4 = AxisName.Y2, AxisName.Z4


def test_fault_table_is_importable_from_the_library():
    # A headless caller names a fault without importing the GUI package
    assert describe_fault(0x8611) == "Following error"
    assert describe_fault(0) == ""
    assert describe_fault(0x1234) == "Unknown fault"
    assert FAULT_CODES[0x7306].startswith("Encoder fault")


def test_the_gui_module_still_offers_the_table():
    from servo_gui import fault_codes

    assert fault_codes.describe_fault is describe_fault
    assert fault_codes.FAULT_CODES is FAULT_CODES


def test_a_fault_error_names_the_fault(make_service):
    service, bus = make_service()
    bus.inject_fault(2, 0x8611)

    try:
        service.enable()
    except Exception as e:
        assert "Following error" in str(e)  # was: the number only
    else:
        raise AssertionError("enable() did not refuse a drive in Fault")


def test_planned_writes_is_what_connect_makes_sure_of(make_service):
    service, bus = make_service()

    planned = service.planned_writes(Y2)

    assert (Registers.POLARITY, 0x80) in planned
    assert planned[0] == (Registers.CONTROL_MODE, 0)
    # Every one of them holds on a drive that connect() has set up
    motor = service.get_motor(Y2)
    assert [motor.read_register(register) for register, _ in planned] == [v for _, v in planned]


def test_planned_writes_takes_another_config():
    service = ServoService(axis_configs={**ISS_AXES, **XYG321A_AXES})
    changed = dataclasses.replace(XYG321A_AXES[Y2], homing_timeout=4321)

    assert (Registers.HOMING_TIMEOUT, 4321) in service.planned_writes(Y2, config=changed)
    assert (Registers.HOMING_TIMEOUT, 60000) in service.planned_writes(Y2)
    assert (Registers.DO1_FUNCTION, 5) in service.planned_writes(Z4)  # needs no connection
