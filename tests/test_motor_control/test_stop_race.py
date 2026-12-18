"""
A stop is never lost: whenever it arrives, the axis ends at rest and the
command it interrupted raises

The moves run in real time (time_scale=1.0), so that a scheduling delay is
not multiplied into distance.
"""

import dataclasses
import threading
import time

import pytest

from servo_service import AxisName
from servo_service.modbus_rtu import NoResponseError
from servo_service.motor_control import MotionInterruptedError, MotorStateError, MotorTimeoutError
from servo_service.motor_control.registers import Registers as R
from servo_service.motor_control.state_machine import DriveState

Y2, Z4 = AxisName.Y2, AxisName.Z4
NEW_SET_POINT = 0x0010
HALT = 0x0100
ENABLE_OPERATION = 0x000F


class Call:
    """A blocking call on its own thread, and what became of it"""

    def __init__(self, fn):
        self.error = None
        self.returned = False

        def run():
            try:
                fn()
                self.returned = True
            except BaseException as e:
                self.error = e

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def join(self, timeout=15.0):
        self.thread.join(timeout)
        assert not self.thread.is_alive(), "the call did not return"
        return self


def test_stop_during_the_handshake_halts_the_move(make_service, on_control_word):
    service, _ = make_service(time_scale=1.0)
    service.enable()
    motor = service.get_motor(Y2)
    p0 = service.get_position()
    stop = on_control_word(
        motor, lambda word: word & NEW_SET_POINT, lambda: service.stop(wait=False)
    )

    move = Call(lambda: service.move_to(p0 + 40, velocity_mm_s=5))
    stop.join()
    time.sleep(1.0)

    assert service.get_velocity() == 0
    assert service.get_position() < p0 + 5
    assert motor.read_control_word() & HALT
    assert isinstance(move.join().error, MotionInterruptedError)


def test_stop_during_the_handshake_with_wait_false(make_service, on_control_word):
    service, _ = make_service(time_scale=1.0)
    service.enable()
    p0 = service.get_position()
    stop = on_control_word(
        service.get_motor(Y2),
        lambda word: word & NEW_SET_POINT,
        lambda: service.stop(wait=False),
    )

    Call(lambda: service.move_to(p0 + 40, velocity_mm_s=5, wait=False))
    stop.join()
    time.sleep(1.0)

    assert service.get_velocity() == 0
    assert service.get_position() < p0 + 5


def test_stop_during_home_enable_delay_cancels_homing(make_service, on_control_word):
    service, _ = make_service(axes=(Z4,), time_scale=1.0, homed=False)
    motor = service.get_motor(Z4)
    p0 = motor.read_position()
    stop = on_control_word(
        motor, lambda word: word == ENABLE_OPERATION, lambda: service.stop(wait=False)
    )

    home = Call(lambda: service.home()).join(timeout=30.0)
    stop.join()

    assert isinstance(home.error, MotionInterruptedError)
    assert abs(motor.read_position() - p0) <= 1
    assert not service.get_axis_status(Z4).is_homed


def test_stop_with_wait_does_not_let_a_relative_move_succeed(make_service, on_control_word):
    service, _ = make_service(time_scale=1.0)
    service.enable()
    seen_set_point = []

    def last_word_of_the_handshake(word):
        if word & NEW_SET_POINT:
            seen_set_point.append(word)
            return False
        return bool(seen_set_point)  # bit 4 released again: the move is under way

    # On the old code the whole stop (halt, rest, hold position) ran before that
    # last write, and the move then returned normally. Now the stop waits for
    # the handshake's lock, and the move's wait sees it.
    stop = on_control_word(
        service.get_motor(Y2),
        last_word_of_the_handshake,
        lambda: service.stop(wait=True),
        give=2.0,
    )

    move = Call(lambda: service.move_by(40, velocity_mm_s=5))
    stop.join()

    assert isinstance(move.join().error, MotionInterruptedError)
    assert not move.returned


def test_two_stops_at_once(make_service):
    service, _ = make_service(time_scale=1.0)
    service.enable()
    service.jog(20.0)
    time.sleep(0.2)

    first = Call(lambda: service.stop(wait=True))
    second = Call(lambda: service.stop(wait=True))
    first.join(timeout=5.0)
    second.join(timeout=5.0)

    assert first.error is None and second.error is None
    assert service.get_velocity() == 0


def test_stop_on_a_disabled_drive_does_not_enable_it(make_service):
    service, _ = make_service(time_scale=1.0)
    motor = service.get_motor(Y2)
    before = motor.get_state()

    service.stop(wait=True)

    assert before != DriveState.OPERATION_ENABLED
    assert motor.get_state() == before


def test_stop_is_prompt_when_the_drive_withholds_the_acknowledge(make_service, on_control_word):
    service, bus = make_service(time_scale=1.0)
    service.enable()
    p0 = service.get_position()
    # Operation Enabled, and bit 12 (set-point acknowledge) never comes
    bus.drive(2).read_overrides[R.STATUS_WORD.address] = 0x0227
    took = []

    def timed_stop():
        start = time.monotonic()
        service.stop(wait=False)
        took.append(time.monotonic() - start)

    stop = on_control_word(
        service.get_motor(Y2), lambda word: word & NEW_SET_POINT, timed_stop, give=0.0
    )

    move = Call(lambda: service.move_to(p0 + 40, velocity_mm_s=5))
    stop.join()

    assert took[0] < 0.25
    assert isinstance(move.join().error, MotionInterruptedError)


def test_a_move_started_while_a_stop_waits_for_rest_is_left_alone(make_service, monkeypatch):
    service, _ = make_service(time_scale=1.0)
    service.enable()
    motor = service.get_motor(Y2)
    p0 = service.get_position()
    service.jog(20.0)
    time.sleep(0.2)
    read_position = motor.read_position
    started = []

    def reading():
        # The stop's first look at the position, as it waits for rest: a new
        # move begins right then
        if not started:
            started.append(Call(lambda: service.move_to(p0 + 30, velocity_mm_s=5, wait=False)))
            started[0].join()
        return read_position()

    monkeypatch.setattr(motor, "read_position", reading)

    motor.stop(wait=True, timeout=0.5)
    time.sleep(1.0)

    assert started[0].error is None
    assert abs(service.get_velocity()) == 5.0  # still on its way: not replaced by a hold
    assert not motor.read_control_word() & HALT


def test_enable_cannot_land_inside_a_save(make_service, monkeypatch):
    service, _ = make_service(time_scale=1.0)
    motor = service.get_motor(Y2)
    write32 = motor._client.write_register_32bit
    enable = []

    def intercepted(slave_id, address, *args, **kwargs):
        # save_parameters has checked that the drive is disabled and is about
        # to send the save command, which the drive refuses while enabled
        if address == R.SAVE_PARAMETERS.address and not enable:
            enable.append(Call(motor.enable))
            enable[0].thread.join(0.3)
        return write32(slave_id, address, *args, **kwargs)

    monkeypatch.setattr(motor._client, "write_register_32bit", intercepted)

    motor.save_parameters(timeout=1.0)  # confirmed: the drive was not enabled under it

    # The enable waited for the save command, then was refused: the drive is
    # writing its flash
    assert isinstance(enable[0].join().error, MotorStateError)
    assert motor.get_state() != DriveState.OPERATION_ENABLED
    motor.enable()  # and is accepted once the save is over
    assert motor.get_state() == DriveState.OPERATION_ENABLED


# ---------------------------------------------------------------- review fixes


def stop_at_the_first_request(monkeypatch, service):
    """
    The first bus request the calling (main) thread makes from now on is held
    back until a stop from another thread has run (or 0.3 s have passed).
    """
    client = service.get_modbus_client()
    send_request = client.send_request
    stops = []

    def intercepted(request, expected_length=None):
        if threading.current_thread() is threading.main_thread() and not stops:
            stops.append(Call(lambda: service.stop(wait=False)))
            stops[0].thread.join(0.3)
        return send_request(request, expected_length)

    monkeypatch.setattr(client, "send_request", intercepted)
    return stops


@pytest.mark.parametrize(
    "command",
    [
        lambda service, p0: service.move_to(p0 + 20, velocity_mm_s=20),
        lambda service, p0: service.move_by(20, velocity_mm_s=20),
        lambda service, p0: service.jog(20.0),
        lambda service, p0: service.home(),
    ],
    ids=["move_to", "move_by", "jog", "home"],
)
def test_stop_during_a_commands_first_requests_cancels_it(make_service, monkeypatch, command):
    # Go, then Stop a few milliseconds later: the stop lands while the command
    # is still reading the position or the profile, before its handshake
    service, _ = make_service(time_scale=1.0)
    service.enable()
    p0 = service.get_position()
    stops = stop_at_the_first_request(monkeypatch, service)

    with pytest.raises(MotionInterruptedError):
        command(service, p0)
    time.sleep(0.5)

    assert stops and stops[0].join().error is None
    assert service.get_velocity() == 0
    assert abs(service.get_position() - p0) < 1.0


def test_a_move_rides_out_a_short_bus_outage(make_service):
    service, bus = make_service(time_scale=1.0)
    service.enable()
    p0 = service.get_position()

    def outage():
        time.sleep(0.3)
        bus.set_online(2, False)
        time.sleep(0.5)  # longer than one request's three attempts
        bus.set_online(2, True)

    glitch = threading.Thread(target=outage, daemon=True)
    glitch.start()

    service.move_to(p0 + 20, velocity_mm_s=10)  # 2 s

    glitch.join()
    assert service.get_position() == pytest.approx(p0 + 20, abs=0.01)


def test_a_move_that_loses_the_bus_for_good_is_halted(make_service, monkeypatch):
    service, _ = make_service(time_scale=1.0)
    service.enable()
    motor = service.get_motor(Y2)
    p0 = service.get_position()
    monkeypatch.setattr(motor, "_timing", dataclasses.replace(motor._timing, outage_limit=0.3))
    read_status_word = motor.read_status_word
    halt_if_enabled = getattr(motor, "_halt_if_enabled", None)
    gave_up = []

    def reading():
        # No answer from 0.3 s into the move, for as long as the wait keeps
        # trying. The bus answers again for the Halt that follows.
        if time.monotonic() - started >= 0.3 and not gave_up:
            raise NoResponseError(2, 2)
        return read_status_word()

    def halting(*args, **kwargs):
        gave_up.append(True)
        return halt_if_enabled(*args, **kwargs)

    monkeypatch.setattr(motor, "read_status_word", reading)
    monkeypatch.setattr(motor, "_halt_if_enabled", halting, raising=False)
    started = time.monotonic()

    with pytest.raises(NoResponseError):
        service.move_to(p0 + 40, velocity_mm_s=5)
    time.sleep(0.3)

    assert motor.read_control_word() & HALT
    assert service.get_velocity() == 0
    assert service.get_position() < p0 + 10


def test_a_withheld_acknowledge_does_not_leave_the_axis_moving(make_service):
    service, bus = make_service(time_scale=1.0)
    service.enable()
    motor = service.get_motor(Y2)
    # Operation Enabled, and bit 12 (set-point acknowledge) never shows
    bus.drive(2).read_overrides[R.STATUS_WORD.address] = 0x0227

    with pytest.raises(MotorTimeoutError, match="acknowledge"):
        service.jog(10.0)
    del bus.drive(2).read_overrides[R.STATUS_WORD.address]
    time.sleep(0.3)

    assert motor.read_control_word() & HALT
    assert service.get_velocity() == 0


def test_disable_during_the_brake_delay_cancels_homing(make_service, on_control_word):
    service, _ = make_service(axes=(Z4,), time_scale=1.0)
    motor = service.get_motor(Z4)
    p0 = motor.read_position()
    # Fired as home() enables the drive; it lands once enable() lets go of the
    # lock, while home() sleeps the 0.5 s brake release delay
    disable = on_control_word(
        motor, lambda word: word == ENABLE_OPERATION, lambda: service.disable(Z4)
    )

    home = Call(lambda: service.home()).join(timeout=30.0)
    disable.join()
    time.sleep(1.0)

    assert isinstance(home.error, (MotionInterruptedError, MotorStateError))
    assert motor.get_state() != DriveState.OPERATION_ENABLED  # still disabled
    assert abs(motor.read_position() - p0) <= 1


def test_a_stop_is_not_held_up_by_an_enable_that_waits(make_service):
    service, bus = make_service(time_scale=1.0)
    motor = service.get_motor(Y2)
    # The drive never reports Operation Enabled: enable() waits 2 s for it
    bus.drive(2).read_overrides[R.STATUS_WORD.address] = 0x0231

    enable = Call(motor.enable)
    time.sleep(0.3)
    start = time.monotonic()
    motor.quick_stop()
    took = time.monotonic() - start

    assert took < 0.5
    assert isinstance(enable.join().error, MotorTimeoutError)


def test_a_stop_is_not_held_up_by_a_save(make_service):
    service, bus = make_service(time_scale=1.0)
    motor = service.get_motor(Y2)
    address = R.SAVE_PARAMETERS.address  # the read-back never shows 1
    bus.drive(2).read_overrides.update({address: 0, address + 1: 0})

    save = Call(lambda: motor.save_parameters(timeout=2.0))
    time.sleep(0.5)
    start = time.monotonic()
    motor.stop(wait=False)
    took = time.monotonic() - start

    assert took < 0.5
    assert save.join().error is not None  # not confirmed


def test_enable_is_refused_while_a_save_is_running(make_service):
    service, bus = make_service(time_scale=1.0)
    motor = service.get_motor(Y2)
    address = R.SAVE_PARAMETERS.address
    bus.drive(2).read_overrides.update({address: 0, address + 1: 0})

    save = Call(lambda: motor.save_parameters(timeout=1.5))
    time.sleep(0.5)
    with pytest.raises(MotorStateError, match="sav"):
        motor.enable()

    save.join()
    assert motor.get_state() != DriveState.OPERATION_ENABLED
