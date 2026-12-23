"""
enable() does not clear a fault behind the caller's back, and disable() ends
with the power stage off whatever state the drive was in
"""

import pytest

from servo_service import AxisName
from servo_service.motor_control import DriveState, MotorStateError, decode_status_word
from servo_service.motor_control.motor import MotorFaultError
from servo_service.simulation.drive import QUICK_STOP_OPTION  # 605Ah

Y2 = AxisName.Y2
FOLLOWING_ERROR = 0x8611


def state(bus):
    return decode_status_word(bus.drive(2).status_word())


def test_enable_in_fault_raises_with_the_code(make_service):
    service, bus = make_service()
    bus.inject_fault(2, FOLLOWING_ERROR)

    with pytest.raises(MotorFaultError) as failure:
        service.enable(Y2)

    assert failure.value.error_code == FOLLOWING_ERROR
    assert "8611" in str(failure.value)
    assert isinstance(failure.value, MotorStateError)  # what callers caught before
    assert state(bus) == DriveState.FAULT  # was: cleared, and the drive enabled


def test_enable_with_reset_fault(make_service):
    service, bus = make_service()
    bus.inject_fault(2, FOLLOWING_ERROR)

    service.enable(Y2, reset_fault=True)

    assert state(bus) == DriveState.OPERATION_ENABLED


def test_enable_after_a_fault_reset(make_service):
    service, bus = make_service()
    bus.inject_fault(2, FOLLOWING_ERROR)

    service.fault_reset(Y2)
    service.enable(Y2)

    assert state(bus) == DriveState.OPERATION_ENABLED


def test_homing_does_not_clear_a_fault_either(make_service):
    service, bus = make_service()
    bus.inject_fault(2, FOLLOWING_ERROR)

    with pytest.raises(MotorFaultError):
        service.home(Y2)

    assert state(bus) == DriveState.FAULT


def test_disable_leaves_quick_stop_active(make_service):
    service, bus = make_service()
    bus.drive(2).write(QUICK_STOP_OPTION, [6])  # stay in Quick Stop Active at rest
    service.enable()
    service.quick_stop()
    assert state(bus) == DriveState.QUICK_STOP_ACTIVE

    service.disable()

    # was: returned with the drive still in Quick Stop Active, holding torque
    assert state(bus) == DriveState.SWITCH_ON_DISABLED


def test_a_quick_stop_drops_out_by_default(make_service):
    # 605Ah = 2, the factory value: the drive leaves Quick Stop Active once at rest
    service, bus = make_service()
    service.enable()

    service.quick_stop()

    assert state(bus) == DriveState.SWITCH_ON_DISABLED


def test_disable_in_fault_returns(make_service):
    service, bus = make_service()
    bus.inject_fault(2, FOLLOWING_ERROR)

    service.disable()  # the power stage is already off

    assert state(bus) == DriveState.FAULT


def test_disable_when_already_off_returns(make_service):
    service, bus = make_service()
    assert state(bus) == DriveState.SWITCH_ON_DISABLED

    service.disable()

    assert state(bus) == DriveState.SWITCH_ON_DISABLED
