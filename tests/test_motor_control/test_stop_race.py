"""
A stop is never lost: whenever it arrives, the axis ends at rest and the
command it interrupted raises

The moves run in real time (time_scale=1.0), so that a scheduling delay is
not multiplied into distance.
"""

import threading
import time

from servo_service import AxisName
from servo_service.motor_control import MotionInterruptedError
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
    service, _ = make_service(axes=(Z4,), time_scale=1.0)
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

    # The whole stop (halt, rest, hold position) fits before that last write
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
    read_velocity = motor.read_velocity
    started = []

    def reading():
        # The stop's first look at the velocity: a new move begins right then
        if not started:
            started.append(Call(lambda: service.move_to(p0 + 30, velocity_mm_s=5, wait=False)))
            started[0].join()
        return read_velocity()

    monkeypatch.setattr(motor, "read_velocity", reading)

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

    motor.save_parameters(timeout=1.0)

    assert enable[0].join().error is None
    assert motor.get_state() == DriveState.OPERATION_ENABLED
