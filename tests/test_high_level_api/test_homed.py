"""
Before homing, a position means nothing: an absolute move is refused, and a
jog or a relative move may only creep. "Homed" does not outlive a fault, a
drive that stopped answering, or a set-up that changed the drive.
"""

import dataclasses
import time

import pytest
from serial import SerialException

from servo_service import AxisName, ConnectError, HomingState, ServoError
from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
from servo_service.motor_control import MotorError, MotorStateError
from servo_service.motor_control.motor import NotHomedError
from servo_service.motor_control.registers import Registers as R
from servo_service.serial_comm import PortDisconnectedError
from tests.simtools import power_cycle

X1, Y2 = AxisName.X1, AxisName.Y2
CREEP = DEFAULT_AXIS_CONFIGS[Y2].homing_velocity_high  # 10 mm/s
ENCODER_FAULT = 0x7306


@pytest.fixture
def unhomed(make_service):
    service, bus = make_service(homed=False)
    service.enable()
    return service, bus


def test_move_to_needs_a_homed_axis(unhomed):
    service, _ = unhomed
    start = service.get_position()

    with pytest.raises(NotHomedError, match="Y2") as failure:
        service.move_to(60.0)
    assert isinstance(failure.value, MotorStateError)
    assert service.get_position() == pytest.approx(start, abs=0.01)

    service.move_to(start + 2.0, require_homed=False)
    assert service.get_position() == pytest.approx(start + 2.0, abs=0.01)

    service.home()
    service.move_to(60.0)
    assert service.get_position() == pytest.approx(60.0, abs=0.01)


def test_a_fault_clears_homed(unhomed):
    service, bus = unhomed
    service.home()
    assert service.get_axis_status(Y2).is_homed

    bus.inject_fault(2, ENCODER_FAULT)

    assert not service.get_axis_status(Y2).is_homed  # was: still homed
    service.fault_reset()
    service.enable()
    assert not service.get_axis_status(Y2).is_homed
    with pytest.raises(NotHomedError):
        service.move_to(60.0)


def test_an_axis_that_stopped_answering_is_no_longer_homed(unhomed):
    service, bus = unhomed
    service.home()

    bus.set_online(2, False)  # a power cycle, say
    with pytest.raises(Exception):
        service.get_position()
    bus.set_online(2, True)

    assert not service.get_axis_status(Y2).is_homed


def test_unhomed_jog_is_speed_limited(unhomed):
    service, _ = unhomed
    start = service.get_position()

    with pytest.raises(ValueError, match="not homed"):
        service.jog(CREEP + 1)
    with pytest.raises(ValueError, match="not homed"):
        service.jog(-(CREEP + 1))

    service.jog(CREEP)
    try:
        assert_moves_from(service, start)
    finally:
        service.stop()


def test_unhomed_relative_move_is_speed_limited(unhomed):
    service, _ = unhomed
    start = service.get_position()

    with pytest.raises(ValueError, match="not homed"):
        service.move_by(1.0, velocity_mm_s=CREEP + 1)
    with pytest.raises(ValueError, match="not homed"):
        service.move_by(1.0)  # the default speed is above the limit too

    service.move_by(1.0, velocity_mm_s=CREEP)
    assert service.get_position() == pytest.approx(start + 1.0, abs=0.01)


def test_unhomed_relative_move_is_not_checked_against_the_stroke(make_service):
    # X1 reads 100.25 mm before homing, which means nothing: 100 mm toward the
    # origin may well be inside the travel
    service, _ = make_service(axes=(X1,), homed=False)
    service.enable()

    service.move_by(-100.0, velocity_mm_s=10.0, wait=False)
    service.stop()

    service.home()
    service.move_to(100.0)
    with pytest.raises(ValueError, match="stroke"):
        service.move_by(-100.0)  # homed: 0 mm is outside 0.5 .. 200


def test_a_homed_axis_jogs_at_full_speed(unhomed):
    service, _ = unhomed
    service.home()
    start = service.get_position()

    service.jog(50.0)
    try:
        assert_moves_from(service, start)
    finally:
        service.stop()


def test_setting_up_again_keeps_homed_unless_the_drive_was_changed(unhomed):
    service, bus = unhomed
    service.home()
    service.move_to(20.0, velocity_mm_s=5.0)  # leaves 5 mm/s in 6081h

    service.initialize_motor_parameters(Y2, verbose=False)  # restores the profile only
    assert service.get_axis_status(Y2).is_homed

    service.disable()
    bus.drive(2).write(R.POLARITY.address, [0x00])
    service.initialize_motor_parameters(Y2, verbose=False)  # writes 607Eh: the frame changed
    assert not service.get_axis_status(Y2).is_homed


def test_set_home_position_homes(unhomed):
    service, _ = unhomed

    service.set_home_position()

    assert service.get_axis_status(Y2).is_homed


def test_a_new_connection_starts_unhomed(unhomed):
    service, _ = unhomed
    service.home()

    service.disconnect()
    service.connect()

    assert not service.get_axis_status(Y2).is_homed
    with pytest.raises(NotHomedError):
        service.move_to(60.0)


def assert_moves_from(service, start):
    import time

    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        if abs(service.get_position() - start) > 0.5:
            return
        time.sleep(0.01)
    raise AssertionError("the axis did not move")


def test_vouching_for_the_position_lifts_the_creep_limit_and_keeps_the_stroke_check(unhomed):
    # A caller with its own reason to trust the position (the tilt window: the
    # drive restores T5's zero) says so on each call
    service, _ = unhomed
    start = service.get_position()

    service.move_by(2.0, velocity_mm_s=50.0, require_homed=False)
    assert service.get_position() == pytest.approx(start + 2.0, abs=0.01)

    with pytest.raises(ValueError, match="stroke"):
        service.move_by(100.0, velocity_mm_s=50.0, require_homed=False)

    service.jog(50.0, require_homed=False)
    try:
        assert_moves_from(service, start + 2.0)
    finally:
        service.stop()
    assert not service.get_axis_status(Y2).is_homed  # vouching does not home it


# ---------------------------------------------------------------- found by review


def test_a_reconnect_after_a_lost_port_starts_unhomed(unhomed, monkeypatch):
    # The adapter was unplugged, the drive switched off and on, and the caller
    # connects again without having called disconnect()
    service, bus = unhomed
    service.home()

    def gone(size=1):
        raise SerialException("device reports readiness to read but returned no data")

    monkeypatch.setattr(service._serial_port._serial, "read", gone)
    with pytest.raises(PortDisconnectedError):
        service.get_position()
    power_cycle(bus, service.get_axis_config(Y2))

    service.connect()

    assert not service.is_homed(Y2)  # was: still homed, on a position that restarted at 0
    service.enable()
    with pytest.raises(NotHomedError):
        service.move_to(10.0)


def test_connect_is_refused_while_connected(unhomed):
    service, _ = unhomed
    service.home()

    with pytest.raises(ConnectError, match="Already connected"):
        service.connect()  # was: a second port object, and the first one leaked

    assert service.is_connected and service.is_homed(Y2)  # the live session is untouched


def test_a_power_cycle_nobody_polled_through_is_noticed(unhomed):
    # The motor supply's E-stop relay opens and closes between two requests:
    # no reply is missed and the drive reports no fault
    service, bus = unhomed
    service.home()
    service.move_to(60.0)

    power_cycle(bus, service.get_axis_config(Y2))

    status = service.get_axis_status(Y2)  # finds a drive that is no longer enabled
    assert not status.is_enabled
    assert not status.is_homed  # was: homed, reading 0 mm with the carriage at 60
    service.initialize_motor_parameters()
    service.enable()
    with pytest.raises(NotHomedError):
        service.move_to(10.0)


def test_an_axis_whose_drive_lost_its_power_must_be_set_up_again(unhomed):
    # Measured on Z4 (2026-12-22): after a power cycle the drive holds its
    # stored values again. The polarity and the ramps that connect wrote are
    # gone, so a move would run mirrored. Nobody polled through this one.
    service, bus = unhomed
    service.home()
    drive = power_cycle(bus, service.get_axis_config(Y2))
    drive._words[R.POLARITY.address] = 0x00  # what a drive that never stored 0x80 starts with

    commands = (
        service.enable,  # was: enabled the drive on its stored polarity
        service.home,
        lambda: service.move_to(10.0, require_homed=False),
        lambda: service.jog(1.0),
    )
    for command in commands:
        with pytest.raises(MotorStateError, match="initialize_motor_parameters"):
            command()
    assert not service.get_axis_status(Y2).is_enabled

    service.initialize_motor_parameters()
    assert service.get_motor(Y2).read_register(R.POLARITY) == 0x80
    service.enable()
    service.home()
    service.move_to(10.0)
    assert service.get_position() == pytest.approx(10.0, abs=0.01)


def test_an_axis_whose_drive_fell_silent_must_be_set_up_again(unhomed):
    # A disabled drive that is switched off and on while something is reading
    # it: no enable is lost, but its replies are
    service, bus = unhomed
    service.disable()
    bus.drive(2).online = False
    with pytest.raises(ServoError):
        service.get_position()
    bus.drive(2).online = True

    with pytest.raises(MotorStateError, match="initialize_motor_parameters"):
        service.enable()

    service.initialize_motor_parameters()
    service.enable()
    assert service.get_axis_status(Y2).is_enabled


def test_a_fault_or_a_stop_does_not_ask_for_a_new_set_up(unhomed):
    # The drive stayed powered through these: what connect wrote is still there
    service, bus = unhomed
    service.quick_stop()
    service.enable()
    service.disable()
    service.enable()
    bus.inject_fault(2, ENCODER_FAULT)
    service.get_axis_status(Y2)
    service.fault_reset()

    service.enable()

    assert service.get_axis_status(Y2).is_enabled


def test_disabling_and_enabling_keeps_homed(unhomed):
    # The drive stays powered: its position stays true
    service, _ = unhomed
    service.home()

    service.disable()
    assert service.get_axis_status(Y2).state.name == "SWITCHED_ON"
    service.enable()
    service.quick_stop()
    service.get_axis_status(Y2)
    service.enable()

    assert service.is_homed(Y2)
    service.move_to(20.0)


def test_one_lost_reply_to_a_single_attempt_poll_keeps_homed(unhomed, monkeypatch):
    # The stage window polls with one attempt: a glitch on the line is a missed
    # poll, not a drive that was switched off
    service, bus = unhomed
    service.home()
    client = service.get_modbus_client()
    handle_frame = bus.handle_frame
    dropped = []

    def lossy(frame):
        reply = handle_frame(frame)
        if not dropped:
            dropped.append(frame)
            return b""
        return reply

    monkeypatch.setattr(bus, "handle_frame", lossy)
    with client.attempts(1):
        with pytest.raises(Exception):
            service.get_axis_status(Y2)
        service.get_axis_status(Y2)  # the next poll is answered

    assert dropped and service.is_homed(Y2)  # was: un-homed by the one missed reply


def test_single_attempt_polls_that_stay_unanswered_do_unhome(unhomed):
    # Three attempts in a row without a reply are a silent drive, whoever made them
    service, bus = unhomed
    service.home()
    client = service.get_modbus_client()

    bus.set_online(2, False)
    for _ in range(3):
        with client.attempts(1):
            with pytest.raises(Exception):
                service.get_motor(Y2).read_status_word()
    bus.set_online(2, True)

    assert not service.is_homed(Y2)


def test_a_fault_reset_with_no_fault_keeps_homed(unhomed):
    # The Reset button, pressed when there is nothing to reset
    service, _ = unhomed
    service.home()

    service.fault_reset()

    assert service.is_homed(Y2)


def test_a_fault_nobody_polled_is_seen_by_the_reset(unhomed):
    service, bus = unhomed
    service.home()
    bus.inject_fault(2, ENCODER_FAULT)

    service.fault_reset()  # its own look at the drive finds the fault

    assert not service.is_homed(Y2)


# ------------------------------------------------- found by the third review


@pytest.mark.parametrize("first_call", ["disable", "quick_stop"])
def test_a_power_cycle_found_by_switching_the_axis_off_is_noticed(unhomed, first_call):
    # The motor supply was cut and restored while nothing was polling, and the
    # program's first call afterwards switches the axis off, as an abort does
    service, bus = unhomed
    service.home()
    service.move_to(60.0)
    power_cycle(bus, service.get_axis_config(Y2))

    getattr(service, first_call)()

    # was: the drive being off counted as the library's own doing, and the
    # axis stayed homed on a position that had restarted
    assert not service.is_homed(Y2)
    service.initialize_motor_parameters()
    service.enable()
    with pytest.raises(NotHomedError):
        service.move_to(10.0)


def test_a_quick_stop_does_not_wait_for_a_drive_that_is_silent(unhomed):
    # The look before a quick stop is one attempt, and the stop is sent whatever it finds
    service, bus = unhomed
    service.home()
    bus.set_online(2, False)

    started = time.monotonic()
    with pytest.raises(ServoError):
        service.quick_stop()

    assert time.monotonic() - started < 0.6  # was 0.3 s: three attempts of the write
    assert not service.is_homed(Y2)


def lose_homed_by_power_cycle(service, bus):
    power_cycle(bus, service.get_axis_config(Y2))
    assert not service.get_axis_status(Y2).is_homed
    service.initialize_motor_parameters(Y2, verbose=False)  # the drive starts on what it saved
    service.enable()


def lose_homed_by_fault(service, bus):
    bus.inject_fault(2, 0x7305)
    assert not service.get_axis_status(Y2).is_homed
    service.fault_reset()


def lose_homed_by_set_up(service, bus):
    service.disable()
    bus.drive(2).write(R.POLARITY.address, [0x00])  # Y2's table says 0x80
    service.initialize_motor_parameters(Y2, verbose=False)
    assert not service.is_homed(Y2)


@pytest.mark.parametrize(
    "lose", [lose_homed_by_power_cycle, lose_homed_by_fault, lose_homed_by_set_up]
)
@pytest.mark.parametrize("homed_by", ["home", "set_home_position"])
def test_polling_a_finished_homing_run_does_not_give_homed_back(unhomed, lose, homed_by):
    service, bus = unhomed
    getattr(service, homed_by)()
    lose(service, bus)

    service.homing_state(Y2)

    # was: any finished run not yet credited made the axis homed, and neither
    # a blocking home() nor set_home_position() recorded its own
    assert not service.is_homed(Y2)


def poll_the_motor_until_done(service):
    motor = service.get_motor(Y2)
    deadline = time.monotonic() + 30
    while motor.poll_homing() is not HomingState.DONE:  # the caller polls the motor itself
        assert time.monotonic() < deadline
        time.sleep(0.01)


def test_a_homing_run_homes_the_axis_whoever_polls_it(unhomed):
    service, _ = unhomed
    service.home(wait=False)

    poll_the_motor_until_done(service)

    # was: not homed until homing_state() was called on the finished run
    assert service.is_homed(Y2)


def test_a_run_polled_on_the_motor_does_not_give_homed_back_after_a_power_cycle(unhomed):
    service, bus = unhomed
    service.home(wait=False)
    poll_the_motor_until_done(service)
    power_cycle(bus, service.get_axis_config(Y2))
    assert not service.get_axis_status(Y2).is_enabled

    service.homing_state(Y2)  # the old run still stands finished

    # was: homed, on a run the service had not credited before the power went
    assert not service.is_homed(Y2)


def test_a_run_under_way_when_homed_was_cleared_does_not_home_the_axis(unhomed):
    service, _ = unhomed
    service.home(wait=False)

    service.get_motor(Y2).clear_homed("its set-up was changed meanwhile")
    poll_the_motor_until_done(service)

    assert not service.is_homed(Y2)
    service.home()  # the next run does
    assert service.is_homed(Y2)


def test_a_refused_connect_leaves_the_port_name_alone(unhomed):
    service, _ = unhomed
    port = service._port

    with pytest.raises(ConnectError):
        service.connect("sim://elsewhere", baudrate=9600)

    # was: the refused name, so the next plain connect() went to the other port
    assert service._port == port
    assert service._baudrate == 115200
    assert port in repr(service)


def test_a_set_up_that_changed_the_drive_and_then_failed_leaves_the_axis_unhomed(unhomed):
    service, bus = unhomed
    service.home()
    service.disable()
    config = service.get_axis_config(Y2)
    # Polarity is written first and turns the position round; the input logic
    # after it, and the drive refuses that write
    other = dataclasses.replace(config, driver_polarity=0x00, di2_logic=1 - config.di2_logic)
    bus.drive(2).rejected_writes.add(R.DI2_LOGIC.address)

    with pytest.raises(MotorError):
        service.initialize_motor_parameters(Y2, config=other, verbose=False)

    assert bus.drive(2).read(R.POLARITY.address, 1)[0] == 0x00  # it was written
    assert not service.is_homed(Y2)  # was: homed, on a position that changed sign


def test_lost_replies_with_answers_in_between_do_not_add_up(unhomed, monkeypatch):
    # A drive is silent when it leaves a whole request's worth of attempts in a
    # row unanswered. An answer in between starts the count again.
    service, bus = unhomed
    service.home()
    client = service.get_modbus_client()
    handle_frame = bus.handle_frame
    drop = []

    def lossy(frame):
        reply = handle_frame(frame)
        return b"" if drop and drop.pop() else reply

    monkeypatch.setattr(bus, "handle_frame", lossy)
    with client.attempts(1):
        for _ in range(6):
            drop.append(True)
            with pytest.raises(Exception):
                service.get_axis_status(Y2)
            service.get_axis_status(Y2)  # answered

    assert client.no_response_count(2) == 0
    assert service.is_homed(Y2)


# ------------------------------------------------ found by the fourth review


@pytest.mark.parametrize("reply", ["lost", "garbled"])
def test_a_quick_stop_that_could_not_look_at_the_drive_un_homes_the_axis(
    unhomed, monkeypatch, reply
):
    # The power was cut and restored, and the one status read before the stop
    # word gets no usable reply
    service, bus = unhomed
    service.home()
    service.move_to(60.0)
    power_cycle(bus, service.get_axis_config(Y2))
    handle_frame = bus.handle_frame
    spoil = [True]

    def lossy(frame):
        answer = handle_frame(frame)
        status_read = frame[1] == 3 and int.from_bytes(frame[2:4], "big") == R.STATUS_WORD.address
        if status_read and spoil:
            spoil.pop()
            return b"" if reply == "lost" else answer[:-1] + bytes([answer[-1] ^ 0xFF])
        return answer

    monkeypatch.setattr(bus, "handle_frame", lossy)

    service.quick_stop()

    # was: nothing counted it, and the axis stayed homed on a position that had restarted
    assert not service.is_homed(Y2)
    service.enable()
    with pytest.raises(NotHomedError):
        service.move_to(10.0)


def test_a_quick_stop_on_a_port_that_is_gone_says_so(unhomed):
    service, _ = unhomed
    service.home()

    def gone(size=1):
        raise SerialException("device reports readiness to read but returned no data")

    service._serial_port._serial.read = gone

    # was: ModbusError "Not connected to slave", from the stop word sent after the look
    with pytest.raises(PortDisconnectedError):
        service.quick_stop()


def test_a_fault_before_the_first_poll_of_a_finished_run_is_not_forgotten(unhomed):
    service, bus = unhomed
    service.home(wait=False)
    time.sleep(1.5)  # 30 s simulated: the run is over on the drive, and nobody has polled
    bus.inject_fault(2, 0x7305)
    assert not service.get_axis_status(Y2).is_homed
    service.fault_reset()
    service.enable()

    deadline = time.monotonic() + 15
    while service.homing_state(Y2) is not HomingState.DONE:
        assert time.monotonic() < deadline
        time.sleep(0.01)

    # was: homed, although a fault had been seen since the run began
    assert not service.is_homed(Y2)


def test_a_zero_the_drive_did_not_set_is_not_reported_as_set(unhomed):
    # "Homing attained" shows from an earlier zeroing, and the drive takes
    # the start words without acting (an alarm locks it, say)
    service, bus = unhomed
    service.set_home_position()
    service.move_to(20.0)
    bus.drive(2)._start_homing = lambda: None

    with pytest.raises(MotorStateError, match="did not start homing"):
        service.set_home_position()  # was: returned, the axis homed and reading 20 mm

    assert not service.is_homed(Y2)
    assert service.get_position(Y2) == pytest.approx(20.0, abs=0.01)


def test_a_power_cycle_found_by_disabling_the_voltage_is_noticed(unhomed):
    service, bus = unhomed
    service.home()
    power_cycle(bus, service.get_axis_config(Y2))

    service.get_motor(Y2).disable_voltage()

    assert not service.is_homed(Y2)


def test_a_zero_that_could_not_be_set_leaves_the_axis_unhomed(unhomed, monkeypatch):
    service, _ = unhomed
    service.home()
    monkeypatch.setattr(service.get_motor(Y2), "read_home_offset", lambda: 5)

    with pytest.raises(MotorError, match="607Ch reads 5"):
        service.set_home_position()

    assert not service.is_homed(Y2)  # the old zero is gone once 607Ch is written


def test_a_fault_on_a_drive_that_was_switched_off_un_homes_the_axis(unhomed):
    # Disabled through the library, so "found switched off" does not apply:
    # the fault itself must count
    service, bus = unhomed
    service.home()
    service.disable()
    bus.inject_fault(2, ENCODER_FAULT)

    service.get_axis_status(Y2)  # a status read shows the fault
    service.fault_reset()
    service.enable()

    assert not service.is_homed(Y2)


def test_a_zero_not_set_close_to_the_old_one_is_not_reported_as_set(unhomed):
    # 0.6 mm from the old zero: inside the 1 mm a switch homing may rest from
    # home, which says nothing about whether this drive reset its position
    service, bus = unhomed
    service.set_home_position()
    service.move_to(0.6)
    bus.drive(2)._start_homing = lambda: None

    with pytest.raises(MotorStateError, match="did not start homing"):
        service.set_home_position()

    assert not service.is_homed(Y2)
