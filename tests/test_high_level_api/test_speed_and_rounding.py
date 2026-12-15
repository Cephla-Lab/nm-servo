"""
What a caller asks for is checked before it reaches the drive: a speed is
positive, within the axis limit and at least one count per second, and
millimetres become counts by rounding, so the ends of the stroke are inside it
"""

import pytest

from servo_service import AxisName
from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
from servo_service.motor_control.registers import Registers as R

X1 = AxisName.X1  # 6553.6 counts per mm, default 100 mm/s, limit 500 mm/s
CONFIG = DEFAULT_AXIS_CONFIGS[X1]


def profile_velocity(bus):
    return bus.drive(1).read(R.PROFILE_VELOCITY.address, 2)


@pytest.fixture
def x1(make_service):
    service, bus = make_service(axes=(X1,))
    service.enable()
    return service, bus


@pytest.mark.parametrize("speed", [-5.0, 0.0])
def test_negative_and_zero_speed_are_refused(x1, speed):
    service, bus = x1
    before = profile_velocity(bus)

    with pytest.raises(ValueError, match="X1"):
        service.move_to(110.0, velocity_mm_s=speed)

    assert profile_velocity(bus) == before  # was 0xFFFF8000 for -5 mm/s


def test_speed_at_the_limit_is_accepted_and_above_it_refused(x1):
    service, _ = x1

    service.move_to(110.0, velocity_mm_s=500.0)
    assert service.get_position() == pytest.approx(110.0, abs=0.01)

    with pytest.raises(ValueError, match="500"):
        service.move_to(100.0, velocity_mm_s=500.1)


def test_speed_that_rounds_to_zero_counts_is_refused(x1):
    service, _ = x1

    with pytest.raises(ValueError, match="count"):
        service.move_to(110.0, velocity_mm_s=1e-6)
    with pytest.raises(ValueError, match="count"):
        service.move_by(1.0, velocity_mm_s=1e-6)
    with pytest.raises(ValueError, match="count"):
        service.jog(1e-6)


def test_a_move_without_a_speed_uses_the_default(x1):
    service, _ = x1

    service.move_to(101.0, velocity_mm_s=2.0)
    service.move_to(110.0)

    # The drive kept the last move's 2 mm/s
    assert service.get_profile_velocity(X1) == pytest.approx(100.0, rel=1e-3)


def test_a_relative_move_without_a_speed_uses_the_default(x1):
    service, _ = x1

    service.move_to(101.0, velocity_mm_s=2.0)
    service.move_by(5.0)

    assert service.get_profile_velocity(X1) == pytest.approx(100.0, rel=1e-3)


def test_set_velocity_refuses_what_a_move_would_refuse(x1):
    service, bus = x1
    before = profile_velocity(bus)

    for speed in (-5.0, 0.0, 500.1, 1e-6):
        with pytest.raises(ValueError):
            service.set_velocity(speed)

    assert profile_velocity(bus) == before


def test_stroke_edge_rounds_inside_the_stroke(x1):
    service, _ = x1

    assert CONFIG.stroke_min == 0.5
    assert CONFIG.mm_to_pulses(0.5) == 3277  # 3276.8: truncated, it was outside the stroke

    service.move_to(0.5, velocity_mm_s=100.0)
    service.move_by(0.0)  # was refused: 3276 counts read back as 0.49994 mm


def test_a_relative_move_past_the_stroke_is_refused_in_counts(x1):
    service, _ = x1
    service.move_to(199.0, velocity_mm_s=200.0)

    with pytest.raises(ValueError, match="stroke"):
        service.move_by(1.01)

    service.move_by(1.0)
    assert service.get_position() == pytest.approx(200.0, abs=0.001)


def test_speeds_are_rounded_not_truncated():
    # 0.0007 mm/s is 4.6 counts/s
    assert CONFIG.velocity_mm_to_pulses(0.0007) == 5


def test_32_bit_write_refuses_what_does_not_fit(x1):
    service, bus = x1
    client = service.get_modbus_client()
    address = R.PROFILE_VELOCITY.address
    before = profile_velocity(bus)

    for value, signed in ((-1, False), (2**32, False), (2**31, True), (-(2**31) - 1, True)):
        with pytest.raises(ValueError, match="32"):
            client.write_register_32bit(1, address, value, signed=signed)

    assert profile_velocity(bus) == before
    client.write_register_32bit(1, address, 2**32 - 1)
    client.write_register_32bit(1, R.TARGET_POSITION.address, -(2**31), signed=True)


def test_set_velocity_is_the_speed_of_later_moves_that_name_none(x1):
    service, _ = x1

    service.set_velocity(20.0)
    service.move_to(101.0, velocity_mm_s=2.0)
    service.move_to(103.0)

    assert service.get_profile_velocity(X1) == pytest.approx(20.0, rel=1e-3)
