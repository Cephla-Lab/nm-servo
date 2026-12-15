"""
A blocking move waits as long as the move itself takes, and an axis whose
wait ran out is halted instead of being left moving
"""

import time

import pytest

from servo_service import AxisName, HomingMethod
from servo_service.motor_control import MotorStateError, MotorTimeoutError
from servo_service.motor_control.profile import profile_duration
from servo_service.motor_control.registers import Registers as R

X1, Y2 = AxisName.X1, AxisName.Y2
HALT = 0x0100


def test_profile_duration():
    # 150 mm at 4 mm/s: the fixed 30 s timeout used to cut this move short
    assert profile_duration(150, 4, 500, 500) == pytest.approx(37.508)
    # too short to reach 100 mm/s: a triangle
    assert profile_duration(1, 100, 500, 500) == pytest.approx(0.08944, abs=1e-4)
    assert profile_duration(0, 4, 500, 500) == 0
    assert profile_duration(-150, 4, 500, 500) == pytest.approx(37.508)


def test_profile_duration_refuses_a_profile_that_never_arrives():
    with pytest.raises(ValueError):
        profile_duration(10, 0, 500, 500)
    with pytest.raises(ValueError):
        profile_duration(10, 4, 0, 500)


def test_a_slow_long_move_is_not_cut_short(make_service, monkeypatch):
    service, _ = make_service(axes=(X1,))
    service.enable()
    # 40 mm at 4 mm/s is 10 s for the drive and 0.5 s here (time_scale=20)
    monkeypatch.setattr(service.get_motor(X1), "_motion_timeout", 0.3)

    service.move_to(140, 4.0, X1)

    assert service.get_position() == pytest.approx(140, abs=0.01)


def test_timeout_halts_the_axis(make_service):
    service, _ = make_service(axes=(X1,))
    service.enable()

    with pytest.raises(MotorTimeoutError, match="halted at position"):
        service.move_to(195, 2.0, X1, timeout=0.2)
    time.sleep(0.2)

    assert service.get_velocity() == 0
    assert service.get_position() < 150
    assert service.get_motor(X1).read_control_word() & HALT


def test_homing_timeout_halts_the_axis(make_service):
    service, _ = make_service(time_scale=1.0)
    service.enable()
    method = HomingMethod(service.get_axis_config(Y2).homing_method)

    with pytest.raises(MotorTimeoutError):
        service.get_motor(Y2).home(method, timeout=0.05)
    time.sleep(0.2)

    assert service.get_velocity() == 0


def test_zero_distance_move_returns_at_once(make_service):
    service, _ = make_service(axes=(X1,))
    service.enable()

    start = time.monotonic()
    service.move_to(service.get_position(), axis=X1)

    assert time.monotonic() - start < 1.0


def test_a_profile_register_at_zero_refuses_the_move(make_service):
    service, bus = make_service(axes=(X1,))
    service.enable()
    motor = service.get_motor(X1)
    before = service.get_position()
    control_word = motor.read_control_word()
    address = R.PROFILE_DECELERATION.address  # 32 bits: two registers
    bus.drive(1).read_overrides.update({address: 0, address + 1: 0})

    with pytest.raises(MotorStateError, match="6084h"):
        service.move_to(140, 4.0, X1)

    assert motor.read_control_word() == control_word  # no set-point was sent
    assert service.get_position() == before
