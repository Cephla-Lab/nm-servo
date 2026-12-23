"""
A caller that does not block asks how a move or a homing run is going:
motion_state() and homing_state() apply the rules of the blocking waits, one
poll at a time, and raise what the waits raise
"""

import dataclasses
import itertools
import time

import pytest

from servo_service import AxisName, HomingState, MotionState, ServoService
from servo_service.motor_control import (
    LimitSwitchError,
    MotionInterruptedError,
    MotorStateError,
    MoveIncompleteError,
)
from servo_service.motor_control.motor import Motor
from servo_service.motor_control.registers import Registers as R
from servo_service.motor_control.tracking import HomingRun
from servo_service.rigs import TILTER_AXES, XYG321A_AXES
from servo_service.simulation import SimulatedBus, install_bus, reset_buses
from servo_service.timing import Timing

X1, Y2, Z3, T5 = AxisName.X1, AxisName.Y2, AxisName.Z3, AxisName.T5
FOLLOWING_ERROR = 0x8611

_urls = itertools.count()


@pytest.fixture(autouse=True)
def _fresh_buses():
    yield
    reset_buses()


def poll_until(poll, wanted, timeout=10.0):
    """Poll until `wanted` is returned; every state seen on the way"""
    seen = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = poll()
        if not seen or seen[-1] is not state:
            seen.append(state)
        if state is wanted:
            return seen
        time.sleep(0.005)
    raise AssertionError(f"never {wanted}: saw {seen}")


def record(bus, monkeypatch):
    frames = []
    handle_frame = bus.handle_frame

    def recording(frame):
        frames.append(bytes(frame))
        return handle_frame(frame)

    monkeypatch.setattr(bus, "handle_frame", recording)
    return frames


def test_idle_before_any_command(make_service):
    service, _ = make_service()

    assert service.motion_state(Y2) is MotionState.IDLE
    assert service.homing_state(Y2) is HomingState.IDLE


def test_non_blocking_move_reports_moving_then_done(make_service):
    service, _ = make_service()
    service.enable()
    target = service.get_position() + 20.0

    service.move_to(target, velocity_mm_s=10.0, wait=False)

    assert service.motion_state(Y2) is MotionState.MOVING
    assert poll_until(lambda: service.motion_state(Y2), MotionState.DONE) == [
        MotionState.MOVING,
        MotionState.DONE,
    ]
    assert service.get_position() == pytest.approx(target, abs=0.01)
    assert service.motion_state(Y2) is MotionState.DONE  # until the next command


def test_homing_state_ends_done_and_homed(make_service):
    service, _ = make_service(homed=False)
    service.enable()

    service.home(wait=False)

    assert not service.is_homed(Y2)
    seen = poll_until(lambda: service.homing_state(Y2), HomingState.DONE)
    assert seen[0] is HomingState.RUNNING and HomingState.SETTLING in seen
    assert service.is_homed(Y2)  # was: only a blocking home() set it
    service.move_to(30.0)
    assert service.motion_state(Y2) is MotionState.DONE
    assert service.homing_state(Y2) is HomingState.IDLE  # the move replaced the run


def test_a_later_poll_does_not_home_the_axis_again(make_service):
    service, bus = make_service(homed=False)
    service.enable()
    service.home(wait=False)
    poll_until(lambda: service.homing_state(Y2), HomingState.DONE)

    bus.inject_fault(2, FOLLOWING_ERROR)
    assert not service.get_axis_status(Y2).is_homed

    assert service.homing_state(Y2) is HomingState.DONE  # that run did end
    assert not service.is_homed(Y2)  # and the fault since still counts


def test_poll_raises_what_the_wait_raises():
    # The far switch is at 110 mm; this service believes the stroke goes on to 120
    url = f"sim://motion{next(_urls)}"
    install_bus(url, SimulatedBus([XYG321A_AXES[Y2]], time_scale=20.0))
    config = dataclasses.replace(XYG321A_AXES[Y2], stroke_max=120.0)
    service = ServoService(port=url, axis_configs={Y2: config})
    service.connect()
    try:
        service.enable()
        service.move_to(118.0, velocity_mm_s=50.0, wait=False, require_homed=False)

        with pytest.raises(LimitSwitchError):
            poll_until(lambda: service.motion_state(Y2), MotionState.DONE)

        assert service.motion_state(Y2) is MotionState.IDLE  # that move is over
    finally:
        service.disconnect(halt=False)


def test_a_fault_ends_the_poll(make_service):
    service, bus = make_service()
    service.enable()
    service.move_to(service.get_position() + 30.0, velocity_mm_s=5.0, wait=False)
    assert service.motion_state(Y2) is MotionState.MOVING

    bus.inject_fault(2, FOLLOWING_ERROR)

    with pytest.raises(MotorStateError, match="8611"):
        service.motion_state(Y2)
    assert service.motion_state(Y2) is MotionState.IDLE


def test_a_stop_ends_the_poll(make_service):
    service, _ = make_service()
    service.enable()
    service.move_to(service.get_position() + 30.0, velocity_mm_s=5.0, wait=False)

    service.stop()

    with pytest.raises(MotionInterruptedError):
        service.motion_state(Y2)
    assert service.motion_state(Y2) is MotionState.IDLE


def test_status_reads_only_what_was_asked(make_service, monkeypatch):
    service, bus = make_service()
    motor = service.get_motor(Y2)
    frames = record(bus, monkeypatch)

    state_only = motor.get_status(fields=("state",))
    assert len(frames) == 2  # the status word and the error code
    assert state_only.status_word is not None and state_only.error_code == 0
    assert (state_only.position, state_only.velocity, state_only.torque) == (None, None, None)
    assert state_only.operation_mode is None

    del frames[:]
    with_position = motor.get_status(fields=("state", "position"))
    assert len(frames) == 3
    assert with_position.position == motor.read_position()

    del frames[:]
    everything = motor.get_status()
    assert len(frames) == 6  # as before
    assert None not in dataclasses.astuple(everything)

    with pytest.raises(ValueError, match="speed"):
        motor.get_status(fields=("speed",))


def test_stop_with_wait_on_the_tilter_waits_for_rest():
    # 20 deg/s is 3.3 rpm: "below 10 rpm" called that at rest
    url = f"sim://motion{next(_urls)}"
    install_bus(url, SimulatedBus([TILTER_AXES[T5]], time_scale=1.0))
    service = ServoService(port=url, axis_configs=TILTER_AXES)
    service.connect()
    try:
        service.set_home_position()
        service.move_to(-60.0, velocity_mm_s=20.0, wait=False)
        time.sleep(0.5)

        service.stop(wait=True)

        first = service.get_motor(T5).read_position()
        time.sleep(0.1)
        assert service.get_motor(T5).read_position() == first
    finally:
        service.disconnect(halt=False)


def test_arrival_tolerance_is_the_axis_own():
    url = f"sim://motion{next(_urls)}"
    bus = install_bus(url, SimulatedBus([XYG321A_AXES[Y2]], time_scale=20.0))
    strict = dataclasses.replace(XYG321A_AXES[Y2], arrival_tolerance=0.001)  # 13 counts
    service = ServoService(port=url, axis_configs={Y2: strict})
    service.connect()
    try:
        service.enable()
        target = strict.mm_to_pulses(60.0)
        # The drive says it arrived, 50 counts (4 um) away
        bus.drive(2).read_overrides[R.POSITION_ACTUAL_VALUE.address] = (target + 50) >> 16
        bus.drive(2).read_overrides[R.POSITION_ACTUAL_VALUE.address + 1] = (target + 50) & 0xFFFF

        with pytest.raises(MoveIncompleteError):
            service.move_to(60.0, require_homed=False)  # the default allows 1000 counts
    finally:
        service.disconnect(halt=False)


def test_the_default_arrival_tolerance_is_unchanged(make_service):
    service, bus = make_service()
    service.enable()
    config = service.get_axis_config(Y2)
    assert config.arrival_tolerance is None
    target = config.mm_to_pulses(60.0)
    bus.drive(2).read_overrides[R.POSITION_ACTUAL_VALUE.address] = (target + 50) >> 16
    bus.drive(2).read_overrides[R.POSITION_ACTUAL_VALUE.address + 1] = (target + 50) & 0xFFFF

    service.move_to(60.0)  # 50 counts is inside max(20 x window, 1000)


def test_a_homing_run_first_polled_after_it_ended_is_done(make_service):
    # Two axes are homed and polled in turn: the second has long finished when
    # it is first asked. "Homing attained" is already set then, as it was from
    # the run before: the poll must still tell this run's from that one's.
    service, _ = make_service(homed=False)
    service.enable()
    service.home()  # leaves "homing attained" set
    service.move_to(20.0)

    service.home(wait=False)
    time.sleep(1.0)  # 20 mm at 10 mm/s, twenty times faster: it is over

    seen = poll_until(lambda: service.homing_state(Y2), HomingState.DONE, timeout=3.0)
    assert seen[-1] is HomingState.DONE  # was: RUNNING for ever
    assert service.is_homed(Y2)


def test_homing_again_at_the_switch_is_seen_to_finish(make_service):
    # The axis is already home: the second run is short, and starts with the
    # first run's "homing attained" still showing
    service, _ = make_service(homed=False)
    service.enable()
    service.home()

    service.home(wait=False)
    time.sleep(0.5)

    poll_until(lambda: service.homing_state(Y2), HomingState.DONE, timeout=3.0)


def slow_replies(bus, monkeypatch, seconds):
    """Every reply reaches the PC `seconds` after the drive acted on the request"""
    handle_frame = bus.handle_frame

    def late(frame):
        reply = handle_frame(frame)
        time.sleep(seconds)
        return reply

    monkeypatch.setattr(bus, "handle_frame", late)


def stand_inside_the_origin_switch(bus, config, mm):
    drive = bus.drive(config.slave_id)
    drive._carriage = -mm * config.pulses_per_mm
    drive._velocity = 0.0


def test_homing_too_short_to_be_seen_is_still_done(make_service, monkeypatch):
    # An axis standing 20 um inside its origin switch only backs off it: over
    # before the first status read comes back through a USB adapter (16 ms).
    # "Homing attained" then shows exactly as the last run left it.
    service, bus = make_service(homed=False, time_scale=1.0)
    config = service.get_axis_config(Y2)
    service.enable()
    stand_inside_the_origin_switch(bus, config, 0.5)
    service.home()  # an ordinary run first: it leaves "homing attained" set
    slow_replies(bus, monkeypatch, 0.016)
    stand_inside_the_origin_switch(bus, config, 0.02)

    start = time.monotonic()
    service.home()  # was: MotorTimeoutError after the whole homing timeout (65 s)

    assert time.monotonic() - start < 5.0
    assert service.is_homed(Y2)


def test_a_poller_sees_a_homing_too_short_to_be_seen(make_service, monkeypatch):
    service, bus = make_service(homed=False, time_scale=1.0)
    config = service.get_axis_config(Y2)
    service.enable()
    stand_inside_the_origin_switch(bus, config, 0.5)
    service.home()
    slow_replies(bus, monkeypatch, 0.016)
    stand_inside_the_origin_switch(bus, config, 0.02)

    service.home(wait=False)

    # was: RUNNING for ever
    poll_until(lambda: service.homing_state(Y2), HomingState.DONE, timeout=5.0)
    assert service.is_homed(Y2)


# ------------------------------------------------- found by the third review


def ignore_the_homing_start(bus, slave):
    """The drive takes the start words and does not run (an alarm locks it, say)"""
    bus.drive(slave)._start_homing = lambda: None


def test_a_drive_that_ignores_the_homing_start_is_not_homed(make_service):
    # "Homing attained" shows from the run before, and never clears. The axis
    # stands at 20 mm: no homing run has ended there.
    service, bus = make_service(homed=False)
    service.enable()
    service.home()
    service.move_to(20.0)
    ignore_the_homing_start(bus, 2)

    start = time.monotonic()
    with pytest.raises(MotorStateError, match="did not start homing"):
        service.home()  # was: returned within 2 s, the axis homed where it stood

    assert time.monotonic() - start < 10.0  # and not the homing timeout either (65 s)
    assert not service.is_homed(Y2)
    assert service.get_position(Y2) == pytest.approx(20.0, abs=0.01)


def test_an_axis_whose_drive_ignored_the_homing_start_is_left_halted(make_service):
    service, bus = make_service(homed=False)
    service.enable()
    service.home()
    service.move_to(20.0)
    ignore_the_homing_start(bus, 2)

    with pytest.raises(MotorStateError, match="did not start homing.*halted"):
        service.home()

    # was 0x001F: enabled in homing mode with the start bit set, and nobody watching
    assert service.get_motor(Y2).read_control_word() == 0x010F


def test_a_poller_is_told_that_the_drive_ignored_the_homing_start(make_service):
    service, bus = make_service(homed=False)
    service.enable()
    service.home()
    service.move_to(20.0)
    ignore_the_homing_start(bus, 2)

    service.home(wait=False)

    with pytest.raises(MotorStateError, match="did not start homing"):
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            assert service.homing_state(Y2) is not HomingState.DONE
            time.sleep(0.01)
    assert not service.is_homed(Y2)


def test_home_all_stops_at_an_axis_whose_drive_ignores_the_start(make_service):
    # Z3 homes first so that it is clear before X1 and Y2 travel
    service, bus = make_service(axes=(X1, Y2, Z3), homed=False)
    service.enable_all()
    service.home_all()
    for axis, position in ((Z3, 20.0), (X1, 50.0), (Y2, 50.0)):
        service.move_to(position, axis=axis)
    ignore_the_homing_start(bus, 3)

    with pytest.raises(MotorStateError, match="did not start homing"):
        service.home_all()  # was: Z3 "homed" at 20 mm, then X1 and Y2 ran

    assert service.get_position(X1) == pytest.approx(50.0, abs=0.01)
    assert service.get_position(Y2) == pytest.approx(50.0, abs=0.01)
    assert not service.is_homed(Z3)


def test_a_homing_run_that_was_stopped_leaves_the_axis_unhomed(make_service):
    # The axis was homed, and is being homed again. Whether the drive keeps
    # its old reference through a run that did not finish is not known.
    service, _ = make_service(homed=False)
    service.enable()
    service.home()
    service.move_to(40.0)

    service.home(wait=False)
    service.stop()

    assert not service.is_homed(Y2)


def test_a_relative_move_during_a_move_ends_where_its_check_said(make_service):
    service, _ = make_service()
    service.enable()
    service.move_to(10.0)
    service.move_to(105.0, velocity_mm_s=5.0, wait=False)

    service.move_by(8.0, velocity_mm_s=50.0)  # checked against where the axis is: about 18 mm

    # was: the drive added the distance to the move in progress and went for
    # 113 mm, past the end of the stroke (109 mm)
    assert service.get_position(Y2) == pytest.approx(18.5, abs=1.5)


def test_a_run_seen_under_way_that_ends_away_from_home_is_done_with_a_warning(make_service, caplog):
    # Y2 comes to rest about 0.1 mm from home after backing off its switch.
    # An axis table that allows less than that says: this is not home. The run
    # was seen to run, so it counts, and the log carries the numbers.
    service, bus = make_service(homed=False)
    config = dataclasses.replace(service.get_axis_config(Y2), homing_rest_distance=0.001)
    service._axis_configs[Y2] = config
    service.enable()

    with caplog.at_level("WARNING", logger="servo_service.motor_control.motor"):
        service.home()

    assert service.is_homed(Y2)
    position = service.get_motor(Y2).read_position()
    messages = [record.getMessage() for record in caplog.records]
    [warning] = [message for message in messages if "from the home position" in message]
    assert f"Homing ended {position:+d} counts from the home position" in warning
    assert "homing_rest_distance" in warning


# ---- when a homing run counts as over: the timing rules, on a scripted drive


class DriveAfterHoming:
    """Stands in for ModbusClient: enabled, in homing mode, "homing attained" showing"""

    is_connected = True

    def __init__(self) -> None:
        self.position = 0

    def no_response_count(self, slave_id):
        return 0

    def read_register(self, slave_id, address):
        if address == R.STATUS_WORD.address:
            return 0x1427  # Operation Enabled, target reached, homing attained
        if address == R.MODES_OF_OPERATION_DISPLAY.address:
            return 6  # homing
        return 0

    def read_register_32bit(self, slave_id, address, signed=False):
        if address == R.POSITION_ACTUAL_VALUE.address:
            return self.position
        if address == R.POSITION_WINDOW.address:
            return 100
        return 0  # the home offset


def test_a_homing_run_is_done_only_when_the_axis_has_come_to_rest():
    drive = DriveAfterHoming()
    motor = Motor(drive, slave_id=2, timing=Timing(homing_settle_time=0.15))
    run = HomingRun(token=0, commands=0)
    run.started = True  # the drive was seen to clear the bit: this run is under way

    for _ in range(4):  # still creeping after the switch: 500 counts a look, the window is 100
        drive.position += 500
        moved = time.monotonic()
        motor._poll_homing(run)
        assert run.state is HomingState.SETTLING
        time.sleep(0.02)
    while run.state is not HomingState.DONE:
        assert time.monotonic() - moved < 2.0
        motor._poll_homing(run)
        time.sleep(0.01)

    assert time.monotonic() - moved >= 0.15  # at rest for the settle time, not before


def test_a_run_not_seen_to_begin_waits_longer_before_it_counts():
    # "Attained" shows as the run before left it. Only time tells a run that
    # was over before anyone looked from one that has not begun to move.
    drive = DriveAfterHoming()
    motor = Motor(drive, slave_id=2, timing=Timing(homing_settle_time=0.05, homing_unseen_time=0.4))
    run = HomingRun(token=0, commands=0)
    start = time.monotonic()

    while time.monotonic() - start < 0.25:  # five settle times, standing still
        motor._poll_homing(run)
        assert run.state is HomingState.RUNNING
        time.sleep(0.01)
    while run.state is not HomingState.DONE:
        assert time.monotonic() - start < 2.0
        motor._poll_homing(run)
        time.sleep(0.01)

    assert time.monotonic() - start >= 0.4
