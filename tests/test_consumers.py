"""
The two programs that use this library, as they call it: through the import
paths they use, with the arguments they pass, and with a real homing run (the
other tests mark their axes homed to save the time)
"""

import itertools
import time

import pytest

# The ISS instrument's imports: these paths are part of the interface
from servo_service.high_level_api.axis_config import AxisName
from servo_service.high_level_api.servo_service import ServoService
from servo_service.motor_control import DriveState, HomingState, MotionState
from servo_service.motor_control.registers import Registers as R
from servo_service.rigs import ISS_AXES, XYG321A_AXES
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

X1, Y2, Z3, Z4 = AxisName.X1, AxisName.Y2, AxisName.Z3, AxisName.Z4

_urls = itertools.count()


@pytest.fixture(autouse=True)
def _fresh_buses():
    yield
    reset_buses()


def brake_released(bus, slave):
    """DO1's level: Z4's brake is released while the output is on"""
    return bool(bus.drive(slave).read(R.DO_PHYSICAL_STATE.address, 1)[0] & 0b1)


def test_iss_sequence_on_z4():
    # One braked axis, the default table, every call on the current axis
    url = f"sim://consumer{next(_urls)}"
    bus = install_bus(url, SimulatedBus(time_scale=20.0))
    for slave in (1, 2, 3):
        bus.set_online(slave, False)  # the instrument has no XY stage

    service = ServoService(url)
    with pytest.warns(DeprecationWarning):
        service.connect()
    try:
        assert not brake_released(bus, 4)

        service.enable()
        assert brake_released(bus, 4)  # the drive releases it when enabled

        service.home()
        service.move_to(30.0, velocity_mm_s=50.0, axis=AxisName.Z4)

        assert service.get_position(AxisName.Z4) == pytest.approx(30.0, abs=0.01)
        assert service.get_axis_status(AxisName.Z4).state == DriveState.OPERATION_ENABLED
        assert brake_released(bus, 4)
    finally:
        service.disconnect()

    # Left enabled and holding by disconnect(): the brake stays released
    assert not service.is_connected
    assert brake_released(bus, 4)


def test_iss_sequence_survives_a_second_run():
    # The instrument's script is run again without the drive losing power
    url = f"sim://consumer{next(_urls)}"
    bus = install_bus(url, SimulatedBus(time_scale=20.0))
    for slave in (1, 2, 3):
        bus.set_online(slave, False)

    for target in (30.0, 12.0):
        service = ServoService(url)
        with pytest.warns(DeprecationWarning):
            service.connect()  # the second time: the drive is enabled, and nothing differs
        service.enable()
        service.home()
        service.move_to(target, velocity_mm_s=50.0, axis=AxisName.Z4)
        assert service.get_position(AxisName.Z4) == pytest.approx(target, abs=0.01)
        service.disconnect()


def test_stage_sequence():
    # Squid-Fluidics, blocking: connect, enable each, home all, a move each, stop, disconnect
    url = f"sim://consumer{next(_urls)}"
    install_bus(url, SimulatedBus(XYG321A_AXES.values(), time_scale=20.0))
    service = ServoService(port=url, baudrate=115200, axis_configs=dict(XYG321A_AXES))
    service.connect()
    try:
        assert service.connected_axes == [X1, Y2, Z3]
        for axis in (X1, Y2, Z3):
            service.enable(axis)

        service.home_all()
        assert all(service.is_homed(axis) for axis in (X1, Y2, Z3))

        for axis, target in ((Z3, 7.2), (X1, 102.5), (Y2, 1.5)):
            service.move_to(target, velocity_mm_s=50.0, axis=axis)
            assert service.get_position(axis) == pytest.approx(target, abs=0.01)

        service.move_to(180.0, velocity_mm_s=20.0, axis=X1, wait=False)
        time.sleep(0.05)
        service.stop(X1, wait=True)
        at_stop = service.get_position(X1)
        assert 102.5 < at_stop < 180.0
        time.sleep(0.05)
        assert service.get_position(X1) == at_stop
    finally:
        service.disconnect()


def test_stage_sequence_without_blocking():
    # Squid-Fluidics as its robot adapter drives it: nothing waits, everything is polled
    url = f"sim://consumer{next(_urls)}"
    install_bus(url, SimulatedBus(XYG321A_AXES.values(), time_scale=20.0))
    service = ServoService(port=url, baudrate=115200, axis_configs=dict(XYG321A_AXES))
    service.connect()
    try:
        for axis in (X1, Y2, Z3):
            service.initialize_motor_parameters(axis, verbose=False)  # finds nothing to write
            service.enable(axis)

        service.home(Z3, wait=False)
        poll_until(lambda: service.homing_state(Z3), HomingState.DONE)
        for axis in (X1, Y2):
            service.home(axis, wait=False)
        for axis in (X1, Y2):
            poll_until(lambda a=axis: service.homing_state(a), HomingState.DONE)
        assert all(service.is_homed(axis) for axis in (X1, Y2, Z3))

        # Two axes travel at once, each polled for its own end
        service.move_to(102.5, velocity_mm_s=50.0, axis=X1, wait=False)
        service.move_to(1.5, velocity_mm_s=50.0, axis=Y2, wait=False)
        for axis in (X1, Y2):
            poll_until(lambda a=axis: service.motion_state(a), MotionState.DONE)
        assert service.get_position(X1) == pytest.approx(102.5, abs=0.01)
        assert service.get_position(Y2) == pytest.approx(1.5, abs=0.01)

        status = service.get_motor(Z3).get_status(fields=("state", "position"))
        assert status.position is not None and status.velocity is None
    finally:
        service.disconnect()


def test_the_tables_are_what_the_consumers_get():
    assert list(ISS_AXES) == [Z4] and ISS_AXES[Z4].has_brake
    assert ServoService().current_axis == Z4  # what a call without `axis` acts on
    assert ServoService(axis_configs=dict(XYG321A_AXES)).current_axis == X1


def poll_until(poll, wanted, timeout=20.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if poll() is wanted:
            return
        time.sleep(0.005)
    raise AssertionError(f"never {wanted}")
