"""
connect() sets up every axis it was given and verifies each one: an axis that
does not answer, a drive scaled differently from the configuration, or a value
the drive does not keep ends the connect with the port closed. A drive that
already holds its values receives no write.
"""

import dataclasses
import itertools

import pytest

from servo_service import AxisConfig, AxisName, ConnectError, ServoService
from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
from servo_service.motor_control import MotorError
from servo_service.motor_control.motor import AxisConfigMismatchError, MotorStateError
from servo_service.motor_control.registers import Registers as R
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

X1, Y2, Z3, Z4 = AxisName.X1, AxisName.Y2, AxisName.Z3, AxisName.Z4
STAGE = (X1, Y2, Z3)
PROFILE = (
    R.PROFILE_VELOCITY,
    R.PROFILE_ACCELERATION,
    R.PROFILE_DECELERATION,
    R.QUICK_STOP_DECELERATION,
)

_urls = itertools.count()


@pytest.fixture(autouse=True)
def _fresh_buses():
    yield
    reset_buses()


@pytest.fixture
def stage():
    """stage(axes=STAGE, commissioned=True) -> (service, bus), not yet connected"""
    services = []

    def make(axes=STAGE, commissioned=True):
        url = f"sim://connect{next(_urls)}"
        configs = {axis: DEFAULT_AXIS_CONFIGS[axis] for axis in axes}
        bus = install_bus(
            url, SimulatedBus(configs.values(), time_scale=20.0, commissioned=commissioned)
        )
        service = ServoService(port=url, axis_configs=configs)
        services.append(service)
        return service, bus

    yield make
    for service in services:
        service.disconnect(halt=False)


def record(bus, monkeypatch):
    """Every request frame the bus receives from here on"""
    frames = []
    handle_frame = bus.handle_frame

    def recording(frame):
        frames.append(bytes(frame))
        return handle_frame(frame)

    monkeypatch.setattr(bus, "handle_frame", recording)
    return frames


def written(frames):
    """The register addresses written (functions 0x06 and 0x10)"""
    return sorted(int.from_bytes(f[2:4], "big") for f in frames if f[1] in (0x06, 0x10))


def read32(bus, slave, register):
    high, low = bus.drive(slave).read(register.address, 2)
    return (high << 16) | low


def polarity(bus, slave):
    return bus.drive(slave).read(R.POLARITY.address, 1)[0]


def test_connect_configures_every_axis(stage):
    service, bus = stage()
    assert [polarity(bus, slave) for slave in (1, 2, 3)] == [0, 0, 0]

    service.connect()

    for axis in STAGE:
        config = DEFAULT_AXIS_CONFIGS[axis]
        assert polarity(bus, config.slave_id) == config.driver_polarity == 0x80
        limit = config.velocity_mm_to_pulses(config.max_velocity)
        assert read32(bus, config.slave_id, R.MAX_PROFILE_VELOCITY) == limit


def test_service_without_z4_connects(stage):
    service, _ = stage()

    assert service.current_axis == X1  # the first configured axis, not Z4
    service.connect()

    assert service.is_connected
    assert service.connected_axes == [X1, Y2, Z3]


def test_connect_fails_on_a_silent_axis_and_closes_the_port(stage):
    service, bus = stage()
    bus.set_online(3, False)

    with pytest.raises(RuntimeError) as failure:
        service.connect()

    assert "Z3" in str(failure.value) and "slave 3" in str(failure.value)
    assert not service.is_connected
    assert service._serial_port is None
    assert service.connected_axes == []


def test_scale_mismatch_stops_before_any_write(stage, monkeypatch):
    service, bus = stage(commissioned=False)  # drives at the factory 608Fh = 10000
    frames = record(bus, monkeypatch)

    with pytest.raises(AxisConfigMismatchError) as failure:
        service.connect()

    message = str(failure.value)
    assert "X1" in message and "10000" in message and "131072" in message
    assert "set_encoder_resolution" in message
    assert written(frames) == []
    assert not service.is_connected


def test_overwrite_scaling_writes_the_scale(stage):
    service, bus = stage(commissioned=False)

    service.connect(overwrite_scaling=True)

    for slave in (1, 2, 3):
        assert read32(bus, slave, R.ENCODER_RESOLUTION_NUM) == 131072


def test_reconnect_to_enabled_axes_writes_nothing(stage, monkeypatch):
    first, bus = stage(axes=(Y2,))
    first.connect()
    first.enable()
    first.move_to(60.0, require_homed=False)
    first.disconnect()  # halts; the drive stays enabled and holding

    second = ServoService(port=first._port, axis_configs={Y2: DEFAULT_AXIS_CONFIGS[Y2]})
    frames = record(bus, monkeypatch)
    try:
        second.connect()

        assert frames and written(frames) == []
        # The drive kept its position, which the caller vouches for; the move clears Halt
        second.move_to(50.0, require_homed=False)
        assert second.get_position() == pytest.approx(50.0, abs=0.01)
    finally:
        second.disconnect(halt=False)


def test_reconnect_to_an_enabled_axis_restores_only_the_profile(stage, monkeypatch):
    first, bus = stage(axes=(Y2,))
    first.connect()
    first.enable()
    first.move_to(56.0, velocity_mm_s=2.0, require_homed=False)  # leaves 2 mm/s in 6081h
    first.disconnect()

    second = ServoService(port=first._port, axis_configs={Y2: DEFAULT_AXIS_CONFIGS[Y2]})
    frames = record(bus, monkeypatch)
    try:
        second.connect()  # every move writes the profile; an enabled drive takes it

        assert written(frames) == [R.PROFILE_VELOCITY.address]
        assert second.get_profile_velocity() == pytest.approx(100.0, rel=1e-3)
    finally:
        second.disconnect(halt=False)


def test_rejected_write_names_axis_and_register(stage):
    service, bus = stage()
    bus.drive(2).rejected_writes.add(R.POLARITY.address)

    with pytest.raises(MotorError) as failure:
        service.connect()

    assert "Y2" in str(failure.value) and "607E" in str(failure.value)
    assert not service.is_connected
    assert service._serial_port is None


def test_enabled_drive_with_a_different_value_is_refused(stage):
    first, bus = stage(axes=(Y2,))
    first.connect()
    first.enable()
    first.disconnect(halt=False)
    bus.drive(2).write(R.POLARITY.address, [0x00])  # as if configured by something else

    second = ServoService(port=first._port, axis_configs={Y2: DEFAULT_AXIS_CONFIGS[Y2]})
    with pytest.raises(MotorStateError) as failure:
        second.connect()

    assert "Y2" in str(failure.value) and "607E" in str(failure.value)
    assert polarity(bus, 2) == 0x00
    assert not second.is_connected


def test_default_table_configures_only_the_current_axis():
    # The ISS instrument's case: ServoService(port), and only Z4 on the bus
    url = f"sim://connect{next(_urls)}"
    bus = install_bus(url, SimulatedBus(time_scale=20.0))
    for slave in (1, 2, 3):
        bus.set_online(slave, False)
    service = ServoService(port=url)
    try:
        with pytest.warns(DeprecationWarning, match="axis_configs"):
            service.connect()

        assert service.current_axis == Z4
        assert service.connected_axes == [Z4]
        assert polarity(bus, 4) == DEFAULT_AXIS_CONFIGS[Z4].driver_polarity
    finally:
        service.disconnect(halt=False)


def test_connect_with_no_axes_touches_no_drive(stage, monkeypatch):
    service, bus = stage()
    frames = record(bus, monkeypatch)

    service.connect(axes=())

    assert service.is_connected
    assert frames == []
    assert service.connected_axes == []


def test_connect_with_some_axes_leaves_the_others_alone(stage, monkeypatch):
    service, bus = stage()
    bus.set_online(3, False)
    frames = record(bus, monkeypatch)

    service.connect(axes=[X1, Y2])

    assert service.connected_axes == [X1, Y2]
    assert {frame[0] for frame in frames} == {1, 2}


def test_connect_without_initialize_only_reads(stage, monkeypatch):
    service, bus = stage()
    frames = record(bus, monkeypatch)

    service.connect(initialize=False)

    assert written(frames) == []
    assert service.connected_axes == [X1, Y2, Z3]
    assert polarity(bus, 2) == 0  # nothing was configured


def test_selecting_an_axis_writes_nothing(stage, monkeypatch):
    service, bus = stage()
    service.connect(axes=[X1])
    frames = record(bus, monkeypatch)

    service.current_axis = Y2
    assert service.switch_axis(Z3)

    assert service.current_axis == Z3
    assert frames == []
    assert polarity(bus, 2) == 0 and polarity(bus, 3) == 0


def test_switch_axis_refuses_an_axis_that_is_not_configured(stage):
    service, _ = stage()

    assert service.switch_axis(Z4) is False
    assert service.current_axis == X1
    with pytest.raises(ValueError, match="Z4"):
        service.current_axis = Z4


def test_a_given_config_replaces_the_axis_own(stage):
    # The bring-up window sets an axis up from a changed copy of its configuration
    service, bus = stage(axes=(Y2,))
    service.connect()
    override = dataclasses.replace(DEFAULT_AXIS_CONFIGS[Y2], homing_timeout=4321)

    service.initialize_motor_parameters(Y2, verbose=False, config=override)

    assert bus.drive(2).read(R.HOMING_TIMEOUT.address, 1)[0] == 4321


def test_the_all_helpers_use_the_connected_axes(stage):
    service, bus = stage()
    bus.set_online(3, False)
    service.connect(axes=[X1, Y2])

    service.enable_all()  # was: "Enable failed on Z3"

    assert service.get_axis_status(X1).is_enabled and service.get_axis_status(Y2).is_enabled
    service.disable_all()


def test_initializing_an_axis_later_adds_it(stage):
    service, bus = stage()
    service.connect(axes=[X1])

    service.initialize_motor_parameters(axis=Y2, verbose=False)

    assert service.connected_axes == [X1, Y2]
    assert polarity(bus, 2) == 0x80


def test_ensure_writes_only_what_differs(stage, monkeypatch):
    service, bus = stage(axes=(Y2,))
    service.connect()
    motor = service.get_motor(Y2)
    frames = record(bus, monkeypatch)

    assert motor.ensure(R.POLARITY, 0x80) is False
    assert written(frames) == []

    assert motor.ensure(R.HOMING_TIMEOUT, 12345) is True
    assert written(frames) == [R.HOMING_TIMEOUT.address]
    assert bus.drive(2).read(R.HOMING_TIMEOUT.address, 1)[0] == 12345


def test_ensure_says_what_the_drive_kept(stage):
    service, bus = stage(axes=(Y2,))
    service.connect()
    motor = service.get_motor(Y2)
    limit = read32(bus, 2, R.MAX_ACCELERATION)

    with pytest.raises(MotorError) as failure:
        motor.ensure(R.PROFILE_ACCELERATION, limit + 1000)  # the drive caps it at 60C5h

    assert "6083" in str(failure.value)
    assert str(limit) in str(failure.value) and str(limit + 1000) in str(failure.value)


def test_axis_config_needs_an_encoder_resolution():
    fields = dataclasses.asdict(DEFAULT_AXIS_CONFIGS[Y2])
    del fields["encoder_resolution"]

    with pytest.raises(TypeError, match="encoder_resolution"):
        AxisConfig(**fields)


# ---------------------------------------------------------------- found by review


def test_connect_does_not_change_the_speed_of_an_axis_that_is_moving(stage, monkeypatch):
    # The program was killed during a slow move; the operator starts it again
    first, bus = stage(axes=(Y2,))
    first.connect()
    first.enable()
    first.move_to(100.0, velocity_mm_s=2.0, wait=False, require_homed=False)
    first.disconnect(halt=False)  # as a killed process leaves it: moving
    assert velocity_mm_s(bus, 2) == pytest.approx(2.0, abs=0.2)

    second = ServoService(port=first._port, axis_configs={Y2: DEFAULT_AXIS_CONFIGS[Y2]})
    frames = record(bus, monkeypatch)
    try:
        second.connect()

        # was: 6081h set to the default 100 mm/s, which the move took up at once
        assert written(frames) == []
        assert velocity_mm_s(bus, 2) == pytest.approx(2.0, abs=0.2)
    finally:
        second.stop(Y2, wait=False)
        second.disconnect(halt=False)


def test_a_drive_holding_torque_in_quick_stop_is_not_written_its_set_up(stage):
    # Quick Stop Active has the power stage on, like Operation Enabled
    first, bus = stage(axes=(Y2,))
    first.connect()
    bus.drive(2).write(0x03BF, [6])  # 605Ah: stay in Quick Stop Active at rest
    first.enable()
    first.quick_stop()
    first.disconnect(halt=False)
    bus.drive(2).write(R.POLARITY.address, [0x00])

    second = ServoService(port=first._port, axis_configs={Y2: DEFAULT_AXIS_CONFIGS[Y2]})
    with pytest.raises(MotorStateError, match="607E"):
        second.connect()

    assert polarity(bus, 2) == 0x00  # was: written, with the motor holding torque


def test_an_axis_that_was_not_set_up_refuses_commands(stage):
    # Selecting an axis no longer sets it up: enabling one that was skipped
    # would run a drive with factory polarity and no limit inputs
    service, bus = stage()
    service.connect(axes=[X1])
    service.current_axis = Y2

    for command in (
        lambda: service.enable(),
        lambda: service.home(),
        lambda: service.move_to(10.0, require_homed=False),
        lambda: service.move_by(1.0, require_homed=False),
        lambda: service.jog(5.0),
        lambda: service.set_home_position(),
    ):
        with pytest.raises(MotorStateError, match="not set up"):
            command()
    assert bus.drive(2).status_word() & 0x006F == 0x0040  # still Switch On Disabled

    service.stop()  # stopping and reading are never refused
    service.get_axis_status(Y2)

    service.initialize_motor_parameters(Y2, verbose=False)
    service.enable()
    assert service.get_axis_status(Y2).is_enabled


def test_a_connect_without_initialize_still_lets_the_caller_command(stage):
    # initialize=False is the caller saying the drives are set up already
    service, _ = stage(axes=(Y2,))
    service.connect(initialize=False, overwrite_scaling=True)

    service.initialize_motor_parameters(Y2, verbose=False)
    service.enable()
    service.disable()


def velocity_mm_s(bus, slave):
    drive = bus.drive(slave)
    return abs(drive._velocity) / drive.config.pulses_per_mm


def test_a_jog_of_zero_is_a_stop_and_is_not_refused(stage):
    # Stops are never refused, also on an axis this connection did not set up
    service, bus = stage(axes=(X1, Y2))
    service.connect(axes=[X1])
    with pytest.raises(MotorStateError):
        service.jog(5.0, axis=Y2)  # a move is refused

    service.jog(0, axis=Y2)  # was: MotorStateError, the axis is not set up


def test_connect_leaves_the_profile_of_an_axis_creeping_below_one_rpm(stage, monkeypatch):
    # 606Ch is whole rpm: at 0.05 mm/s it reads 0. Only "target reached" being
    # clear says that the axis is under way.
    first, bus = stage(axes=(Y2,))
    first.connect()
    first.enable()
    first.move_to(100.0, velocity_mm_s=0.05, wait=False, require_homed=False)
    assert first.get_motor(Y2).read_velocity() == 0
    first.disconnect(halt=False)

    second = ServoService(port=first._port, axis_configs={Y2: DEFAULT_AXIS_CONFIGS[Y2]})
    frames = record(bus, monkeypatch)
    try:
        second.connect()

        assert written(frames) == []
    finally:
        second.stop(Y2, wait=False)
        second.disconnect(halt=False)


def test_connect_leaves_the_profile_of_an_axis_that_is_homing(stage, monkeypatch):
    # These drives keep "target reached" set through a homing run: only the
    # speed says that the axis is under way.
    first, bus = stage(axes=(Y2,))
    first.connect()
    first.enable()
    first.move_to(60.0, velocity_mm_s=5.0, require_homed=False)  # leaves 6081h at 5 mm/s
    first.home(wait=False)
    status = first.get_motor(Y2).get_status(fields=("state", "velocity"))
    assert status.is_target_reached and status.velocity != 0
    first.disconnect(halt=False)

    second = ServoService(port=first._port, axis_configs={Y2: DEFAULT_AXIS_CONFIGS[Y2]})
    frames = record(bus, monkeypatch)
    try:
        second.connect()

        assert written(frames) == []
    finally:
        second.stop(Y2, wait=False)
        second.disconnect(halt=False)


def test_a_scale_mismatch_on_a_later_axis_leaves_the_earlier_ones_alone(stage, monkeypatch):
    service, bus = stage()  # the right 608Fh, everything else as from the factory
    bus.drive(3).write(R.ENCODER_RESOLUTION_NUM.address, [0, 10000])  # Z3 was never commissioned
    frames = record(bus, monkeypatch)

    with pytest.raises(AxisConfigMismatchError, match="Z3"):
        service.connect()

    # was: X1 and Y2 had been set up by then, under an error saying nothing was written
    assert written(frames) == []


def test_a_later_axis_that_does_not_answer_leaves_the_earlier_ones_alone(stage, monkeypatch):
    service, bus = stage()
    bus.set_online(3, False)
    frames = record(bus, monkeypatch)

    with pytest.raises(ConnectError, match="Z3"):
        service.connect()

    assert written(frames) == []
