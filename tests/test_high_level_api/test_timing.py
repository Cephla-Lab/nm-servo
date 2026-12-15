"""
How long the library waits is the caller's to set: ServoService(timing=Timing(...))
"""

import dataclasses
import inspect
import time

import pytest

from servo_service import AxisName, ServoService, Timing
from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
from servo_service.motor_control import MotorTimeoutError
from servo_service.motor_control import motor as motor_module
from servo_service.motor_control.registers import Registers as R
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

Y2 = AxisName.Y2


@pytest.fixture
def service_with():
    """service_with(timing) -> (service, bus): Y2 enabled, in real time"""
    services = []

    def make(timing=None, **arguments):
        url = f"sim://timing{len(services)}"
        configs = {Y2: DEFAULT_AXIS_CONFIGS[Y2]}
        bus = install_bus(url, SimulatedBus(configs.values(), time_scale=1.0))
        service = ServoService(port=url, axis_configs=configs, timing=timing, **arguments)
        service.connect()
        services.append(service)
        service.enable()
        return service, bus

    yield make
    for service in services:
        service.disconnect(halt=False)
    reset_buses()


def withhold_acknowledge(bus):
    # Operation Enabled, and bit 12 (set-point acknowledge) never shows
    bus.drive(2).read_overrides[R.STATUS_WORD.address] = 0x0227


def test_the_defaults_are_the_values_the_library_always_used():
    assert dataclasses.asdict(Timing()) == {
        "state_timeout": 2.0,
        "poll_interval": 0.01,
        "set_point_timeout": 0.5,
        "homing_settle_time": 0.3,
        "homing_settle_timeout": 5.0,
        "homing_unseen_time": 1.0,
        "stop_timeout": 5.0,
        "standstill_timeout": 2.0,
        "save_timeout": 5.0,
        "motion_timeout_factor": 1.5,
        "motion_timeout_margin": 5.0,
        "outage_limit": 2.0,
    }


def test_timing_reaches_the_motor(service_with):
    service, bus = service_with(Timing(set_point_timeout=0.05))
    withhold_acknowledge(bus)

    start = time.monotonic()
    with pytest.raises(MotorTimeoutError, match="acknowledge"):
        service.jog(10.0)

    assert time.monotonic() - start < 0.3  # the default waits 0.5 s


def test_without_timing_the_default_applies(service_with):
    service, bus = service_with()
    withhold_acknowledge(bus)

    start = time.monotonic()
    with pytest.raises(MotorTimeoutError, match="acknowledge"):
        service.jog(10.0)

    assert time.monotonic() - start >= 0.5


def test_the_move_timeout_follows_the_timing(service_with):
    service, _ = service_with(Timing(motion_timeout_factor=3.0, motion_timeout_margin=1.0))
    motor = service.get_motor(Y2)
    config = DEFAULT_AXIS_CONFIGS[Y2]

    # 20 mm at 10 mm/s with 500 mm/s2 ramps: 2.02 s
    timeout = motor._move_timeout(config.mm_to_pulses(20.0), config.velocity_mm_to_pulses(10.0))

    assert timeout == pytest.approx(3.0 * 2.02 + 1.0, abs=0.01)


def test_timing_is_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        Timing().poll_interval = 1.0


def test_the_bus_timeout_keeps_its_own_arguments(service_with):
    service, _ = service_with(timeout=0.2, retries=0)
    client = service.get_modbus_client()

    assert (client._timeout, client._retries) == (0.2, 0)
    assert not hasattr(Timing(), "retries")  # one way to set each number


def test_every_field_is_read_by_the_motor():
    # A knob the motor never reads would be a lie
    source = inspect.getsource(motor_module)
    for field in dataclasses.fields(Timing):
        assert f"_timing.{field.name}" in source, field.name
