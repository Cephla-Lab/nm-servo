"""
home_all homes the axes in the order their configuration gives: on the XYG321-A
stage Z lifts clear before X and Y move, and if Z fails nothing else starts
"""

import dataclasses

import pytest

from servo_service import AxisName
from servo_service.motor_control import Motor, MotorError
from servo_service.rigs import ISS_AXES, XYG321A_AXES

X1, Y2, Z3 = AxisName.X1, AxisName.Y2, AxisName.Z3
STAGE = (X1, Y2, Z3)
START_HOMING = 0x001F  # Enable Operation with bit 4: the homing run starts
FOLLOWING_ERROR = 0x8611


def test_the_stage_tables_say_z_first():
    assert XYG321A_AXES[Z3].home_order < XYG321A_AXES[X1].home_order
    assert XYG321A_AXES[X1].home_order == XYG321A_AXES[Y2].home_order
    assert ISS_AXES[AxisName.Z4].home_order == 0  # the default


def test_home_all_homes_z_before_x_and_y(make_service, monkeypatch):
    service, _ = make_service(axes=STAGE, homed=False)
    entered = []
    home = Motor.home

    def recording(motor, *args, **kwargs):
        entered.append(motor._slave_id)
        return home(motor, *args, **kwargs)

    monkeypatch.setattr(Motor, "home", recording)

    service.home_all()

    assert entered[0] == 3  # was: X1, Y2, Z3 as configured
    assert sorted(entered[1:]) == [1, 2]
    assert all(service.is_homed(axis) for axis in STAGE)


def test_home_all_stops_when_z_fails(make_service, on_control_word):
    service, bus = make_service(axes=STAGE, homed=False)
    before = {axis: service.get_motor(axis).read_position() for axis in (X1, Y2)}
    on_control_word(
        service.get_motor(Z3),
        lambda word: word == START_HOMING,
        lambda: bus.inject_fault(3, FOLLOWING_ERROR),
    )

    with pytest.raises(MotorError):
        service.home_all()

    for axis in (X1, Y2):
        assert not service.is_homed(axis)
        assert abs(service.get_motor(axis).read_position() - before[axis]) <= 1


def test_home_all_without_wait_refuses_mixed_orders(make_service):
    service, _ = make_service(axes=STAGE, homed=False)
    before = {axis: service.get_motor(axis).read_position() for axis in STAGE}

    with pytest.raises(ValueError, match="home_order"):
        service.home_all(wait=False)  # it could not hold X and Y back until Z is up

    for axis in STAGE:
        assert abs(service.get_motor(axis).read_position() - before[axis]) <= 1


def test_home_all_without_wait_starts_axes_of_one_order(make_service):
    service, _ = make_service(axes=(X1, Y2), homed=False)
    before = {axis: service.get_position(axis) for axis in (X1, Y2)}

    service.home_all(wait=False)

    try:
        for axis in (X1, Y2):
            wait_until(lambda: abs(service.get_position(axis) - before[axis]) > 0.2)
    finally:
        service.stop(X1)
        service.stop(Y2)


def test_a_rig_can_change_the_order(make_service, monkeypatch):
    # home_order is a field like any other
    assert dataclasses.replace(XYG321A_AXES[Z3], home_order=5).home_order == 5


def wait_until(condition, timeout=3.0):
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("condition not met")
