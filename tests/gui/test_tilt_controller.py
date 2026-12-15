"""
Tilt bring-up controller, on simulated drives (spec section 10, plan review rules 1-5)
"""

import threading
import time

import pytest

from servo_gui import tilt_controller as module
from servo_gui.i18n import tr
from servo_gui.tilt_model import T5, T5_ADDRESS
from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
from servo_service.motor_control.registers import Registers as R
from servo_service.simulation.drive import QUICK_STOP_OPTION  # 605Ah

from .tilt_bench import NEW_MOTOR

pytestmark = pytest.mark.usefixtures("qapp")

ENABLED, SWITCHED_ON, SWITCH_ON_DISABLED, QUICK_STOP_ACTIVE = 0x27, 0x23, 0x40, 0x07
COUNTS_PER_DEGREE = 131072 / 360  # the T5 config's scale, which Apply writes to 608Fh
OTHER_POLARITY = DEFAULT_AXIS_CONFIGS[T5].driver_polarity ^ 0x80  # not the T5 config's 607Eh


def zeroed_and_enabled(bench) -> None:
    bench.connect()
    bench.apply()
    assert bench.c.set_zero()  # leaves the drive enabled at 0 degrees
    bench.idle()


def jog_until_moving(bench, speed=-1.0) -> None:
    # Negative: toward the tilt, 80 degrees of stroke from the zero (+5 the other way)
    start = bench.drive().position()
    assert bench.c.jog_start(speed)
    bench.qtbot.waitUntil(lambda: bench.drive().position() != start, timeout=3000)


def stays_put(bench) -> bool:
    bench.qtbot.wait(100)
    first = bench.drive().position()
    bench.qtbot.wait(300)
    return bench.drive().position() == first


# ------------------------------------------------------------ connection


def test_connect_only_reads(bench) -> None:
    bench.connect()
    assert bench.writes() == []
    assert bench.c.identity.scale.resolution == (10000, 1)
    assert bench.c.applied is None


def test_a_connect_that_fails_writes_nothing(bench, monkeypatch) -> None:
    # Left enabled by an earlier session. ServoService.disconnect() halts an
    # enabled axis by default, and a Halt is a write.
    for word in (0x06, 0x07, 0x0F):
        bench.drive().write(R.CONTROL_WORD.address, [word])
    assert bench.state() == ENABLED

    def unreadable(motor):
        raise RuntimeError("identity unreadable")

    monkeypatch.setattr(module, "read_identity", unreadable)

    assert bench.c.open_port(bench.url, T5_ADDRESS)
    bench.idle(timeout=15000)

    assert not bench.c.is_connected
    assert bench.writes() == []
    assert bench.state() == ENABLED


def test_connecting_to_an_address_nobody_answers_fails_cleanly(bench) -> None:
    bench.bus.set_online(T5_ADDRESS, False)
    assert bench.c.open_port(bench.url, T5_ADDRESS)
    bench.idle(timeout=15000)
    assert not bench.c.is_connected
    assert bench.errors()


def test_connection_completion_cannot_reopen_after_shutdown(bench, monkeypatch) -> None:
    started, release = threading.Event(), threading.Event()
    real_identity = module.read_identity

    def slow_identity(motor):
        started.set()
        assert release.wait(3)
        return real_identity(motor)

    monkeypatch.setattr(module, "read_identity", slow_identity)
    monkeypatch.setattr(bench.c._runner, "wait_idle", lambda timeout: False)  # drain times out
    assert bench.c.open_port(bench.url, T5_ADDRESS)
    bench.qtbot.waitUntil(started.is_set, timeout=3000)
    assert bench.c.shutdown() is False  # nothing confirmed: the drain timed out
    release.set()
    bench.qtbot.waitUntil(lambda: not bench.c.busy, timeout=5000)
    assert not bench.c.is_connected
    assert bench.c.service is None


# ------------------------------------------------------------ Apply and the lock


def test_motion_is_locked_until_apply(bench) -> None:
    bench.connect()
    assert not bench.c.enable()
    assert not bench.c.jog_start(5.0)
    assert not bench.c.move_to(1.0, 5.0)
    assert not bench.c.move_by(1.0, 5.0)
    assert not bench.c.set_zero()
    assert tr("tilt.locked") in bench.errors()


def test_apply_is_refused_away_from_address_5(bench) -> None:
    bench.connect(NEW_MOTOR)
    assert not bench.c.apply(False)
    assert bench.writes() == []
    assert bench.errors()


def test_apply_open_then_final_unlocks_motion(bench) -> None:
    bench.connect()
    bench.apply(final=False)
    assert bench.c.applied == "open"
    assert bench.drive().read(R.SOFTWARE_LIMIT_MAX.address, 2) == [0x7FFF, 0xFFFF]
    bench.apply(final=True)  # 608Fh is now 131072: the start reads -37.5 degrees
    assert bench.c.applied == "final"
    assert not bench.errors()


def test_final_limits_are_refused_outside_the_range(bench) -> None:
    bench.connect()
    bench.apply(final=True)  # factory scale: the start reads -491.51 degrees
    assert bench.c.applied is None
    assert any("-491.51" in e for e in bench.errors())
    assert bench.writes() == []


def test_apply_is_refused_while_enabled_or_moving(bench) -> None:
    bench.connect()
    bench.apply()
    assert bench.c.enable()
    bench.idle()
    writes = len(bench.writes())
    bench.apply()
    assert bench.c.applied is None  # a refused Apply leaves motion locked
    assert tr("tilt.refuse_enabled") in "\n".join(bench.errors())
    assert len(bench.writes()) == writes
    bench.c.disable()
    # the drive reads Switched On before the Disable task's result reaches the controller
    bench.qtbot.waitUntil(
        lambda: bench.state() == SWITCHED_ON and not bench.c.motion_active, timeout=5000
    )
    velocity = R.VELOCITY_ACTUAL_VALUE.address
    bench.drive().read_overrides.update({velocity: 0, velocity + 1: 3})
    bench.notices.clear()
    bench.apply()
    assert tr("tilt.refuse_moving") in "\n".join(bench.errors())


def test_apply_refuses_a_drive_whose_position_still_changes(bench, monkeypatch) -> None:
    # disabled and 606Ch = 0, yet coasting or back-driven below 1 rpm (rule 5)
    bench.connect()
    monkeypatch.setattr(module, "is_stationary", lambda motor, *args, **kwargs: False)
    bench.apply()
    assert bench.c.applied is None
    assert tr("tilt.refuse_moving") in "\n".join(bench.errors())
    assert bench.writes() == []


def test_failed_write_leaves_motion_locked(bench) -> None:
    bench.connect()
    drive = bench.drive()
    drive.write(
        R.POLARITY.address, [OTHER_POLARITY]
    )  # holds another polarity, refuses the config's
    drive.rejected_writes.add(R.POLARITY.address)
    events = []
    bench.c.identity_read.connect(lambda _identity: events.append("identity"))
    bench.c.notice.connect(lambda level, _text: events.append(level))
    bench.apply()
    assert bench.c.applied is None
    assert bench.errors()
    assert events == ["identity", "error"]  # the window shows the new scale with the message
    message = bench.errors()[-1]
    assert "exception code=0x03" in message  # the original error
    assert "POLARITY (0x03F3)" in message  # the register that failed
    assert "DI1_FUNCTION (0x00D5)" in message  # and one never written after it
    # 608Fh was written before the failure: the identity shows the drive's scale now
    high, low = drive.read(R.ENCODER_RESOLUTION_NUM.address, 2)
    assert bench.c.identity.scale.resolution == ((high << 16) | low, 1) == (131072, 1)
    assert not bench.c.enable()


def test_readback_mismatch_leaves_motion_locked(bench) -> None:
    bench.connect()
    bench.drive().read_overrides[R.POLARITY.address] = 0x40
    bench.apply()
    assert bench.c.applied is None
    assert any("POLARITY" in e for e in bench.errors())


def test_reconnect_clears_the_lock(bench) -> None:
    bench.connect()
    bench.apply()
    assert bench.c.applied == "open"
    assert bench.c.close_port()
    assert not bench.c.is_connected
    assert bench.c.applied is None
    bench.connect()
    assert bench.c.applied is None


def test_raw_write_rechecks_the_lock_except_the_drive_limits(bench) -> None:
    bench.connect()
    bench.apply()
    assert bench.c.write_register(R.SOFTWARE_LIMIT_MAX.address, 2, 3641)
    bench.idle()
    assert bench.c.applied == "open"  # revoked during the write, restored after the check
    assert bench.c.write_register(R.POLARITY.address, 1, OTHER_POLARITY)
    bench.idle()
    assert bench.c.applied is None
    assert any("POLARITY" in e for e in bench.errors())


def test_raw_writes_that_can_start_motion_are_refused(bench) -> None:
    bench.connect()
    bench.apply()
    writes = len(bench.writes())
    refused = (
        (R.CONTROL_WORD.address, 1),  # 6040h
        (R.MODES_OF_OPERATION.address - 1, 2),  # a 32-bit write that covers 6060h
        (R.TARGET_POSITION.address + 1, 1),  # the low word of 607Ah
        (R.TARGET_VELOCITY.address, 2),  # 60FFh
    )
    for address, size in refused:
        assert not bench.c.write_register(address, size, 0x000F)
    assert len(bench.writes()) == writes
    assert bench.c.applied == "open"  # refused before the lock was touched
    assert tr("tilt.raw_motion_refused", address="0x0380") in bench.errors()
    assert len(bench.errors()) == len(refused)


def test_failed_check_after_a_raw_write_revokes_motion(bench, monkeypatch) -> None:
    bench.connect()
    bench.apply()

    def fail(_motor):
        raise RuntimeError("lost reply after write")

    monkeypatch.setattr(module, "read_identity", fail)
    assert bench.c.write_register(R.POLARITY.address, 1, OTHER_POLARITY)
    bench.qtbot.waitUntil(lambda: bool(bench.errors()), timeout=3000)
    bench.idle()
    assert bench.drive().read(R.POLARITY.address, 1) == [OTHER_POLARITY]
    assert bench.c.applied is None


def test_failed_poll_revokes_motion(bench, monkeypatch) -> None:
    bench.connect()
    bench.apply()

    def fail(_motor):
        raise RuntimeError("drive no longer answering")

    monkeypatch.setattr(module, "read_reading", fail)
    failures = []
    bench.c.reading_failed.connect(failures.append)
    bench.qtbot.waitUntil(lambda: bool(failures), timeout=3000)
    assert bench.c.applied is None


def test_a_drive_that_stops_answering_locks_motion(bench) -> None:
    bench.connect()
    bench.apply()
    failures = []
    bench.c.reading_failed.connect(failures.append)
    bench.bus.set_online(T5_ADDRESS, False)
    bench.qtbot.waitUntil(lambda: bool(failures), timeout=15000)
    assert bench.c.applied is None
    assert not bench.c.enable()
    assert tr("tilt.locked") in bench.errors()


# ------------------------------------------------------------ motion and configuration


def test_raw_write_cannot_overlap_an_urgent_jog(bench, monkeypatch) -> None:
    zeroed_and_enabled(bench)
    started, release = threading.Event(), threading.Event()
    real_jog = bench.c.service.jog

    def slow_jog(*args, **kwargs):
        started.set()
        assert release.wait(3)
        return real_jog(*args, **kwargs)

    monkeypatch.setattr(bench.c.service, "jog", slow_jog)
    assert bench.c.jog_start(-1.0)
    bench.qtbot.waitUntil(started.is_set, timeout=3000)
    try:
        assert bench.c.motion_active
        assert not bench.c.write_register(R.ENCODER_RESOLUTION_NUM.address, 2, 10000)
        assert not bench.c.apply(False)
        assert tr("tilt.config_while_moving") in bench.errors()
    finally:
        release.set()
    bench.c.jog_stop()
    bench.qtbot.waitUntil(lambda: not bench.c.motion_active, timeout=5000)


def test_configuration_waits_for_a_confirmed_stop(bench) -> None:
    zeroed_and_enabled(bench)
    jog_until_moving(bench)
    bench.qtbot.wait(200)  # the jog request itself has finished; the axis still moves
    assert bench.c.motion_active
    assert not bench.c.write_register(R.SOFTWARE_LIMIT_MAX.address, 2, 3641)
    bench.c.jog_stop()
    bench.qtbot.waitUntil(lambda: not bench.c.motion_active, timeout=5000)
    assert stays_put(bench)
    assert bench.c.write_register(R.SOFTWARE_LIMIT_MAX.address, 2, 3641)  # enabled, stationary
    bench.idle()
    assert bench.c.applied == "open"


def test_moves_and_jogs_from_outside_the_stroke_are_refused(bench) -> None:
    # Open limits skip Apply's angle check; with no zero yet the angle can read anything,
    # and a move to -10 degrees from +200 would sweep the holder through 210 degrees
    bench.connect()
    bench.apply(final=False)
    drive = bench.drive()
    drive._offset = 200.0 * COUNTS_PER_DEGREE - drive._carriage  # 6064h reads +200 degrees
    assert bench.c.enable()
    bench.idle()
    start = drive.position()
    assert bench.c.move_to(-10.0, 90.0)  # the target is inside the stroke, the start is not
    bench.idle()
    assert bench.c.move_by(-210.0, 90.0)  # the same sweep, as a relative move
    bench.idle()
    assert bench.c.jog_start(-90.0)  # toward -80 degrees
    bench.qtbot.waitUntil(lambda: not bench.c.motion_active, timeout=5000)  # no jog_stop needed
    assert stays_put(bench) and drive.position() == start
    refusal = tr("tilt.refuse_outside_motion", angle="200.00", low="-82", high="7")
    assert len([e for e in bench.errors() if refusal in e]) == 3
    bench.notices.clear()
    assert bench.c.set_zero()  # still available: it is how the angle gets inside
    bench.idle()
    assert drive.position() == 0
    assert bench.c.move_to(1.0, 20.0)
    bench.idle()
    assert drive.position() > 0
    assert not bench.errors()


def test_stop_disable_and_reset_alarm_work_before_apply(bench) -> None:
    bench.connect()
    bench.c.stop()
    bench.c.disable()
    bench.c.reset_alarm()
    bench.qtbot.waitUntil(lambda: bool(bench.c.rows), timeout=5000)
    assert bench.c.rows[-1]["note"].startswith("Reset alarm")
    assert not bench.errors()


def test_reset_alarm_leaves_quick_stop_active_first(bench) -> None:
    bench.connect()
    bench.apply()
    assert bench.c.enable()
    bench.idle()
    # A drive with 605Ah = 5-8 stays in Quick Stop Active once at rest, as one
    # that paused and locked the axis does
    bench.drive().write(QUICK_STOP_OPTION, [6])
    bench.drive().write(R.CONTROL_WORD.address, [0x000B])  # quick stop
    assert bench.state() == QUICK_STOP_ACTIVE
    bench.c.reset_alarm()
    bench.qtbot.waitUntil(lambda: bool(bench.c.rows), timeout=5000)
    assert bench.state() == SWITCH_ON_DISABLED
    assert not bench.errors()


def test_disable_and_reset_alarm_work_while_a_drain_holds(bench) -> None:
    zeroed_and_enabled(bench)
    assert bench.c.stop_and_drain()  # the hold a Disconnect, close or address change takes
    assert bench.c.draining
    writes = len(bench.writes())
    bench.c.disable()  # spec 10, rule 8: always available while connected
    bench.qtbot.waitUntil(
        lambda: bench.state() == SWITCHED_ON and not bench.c.motion_active, timeout=5000
    )
    assert len(bench.writes()) > writes
    bench.c.reset_alarm()
    bench.qtbot.waitUntil(
        lambda: any(text.startswith("Reset alarm:") for _, text in bench.notices), timeout=5000
    )  # Record is refused during the hold, so the result goes to the status bar
    assert bench.state() == SWITCH_ON_DISABLED
    bench.c.stop()  # the drain halts the axis itself; Stop says so instead of doing nothing
    assert ("info", tr("tilt.stop_draining")) in bench.notices
    assert not bench.errors()
    bench.c.resume()


def test_address_change_waits_for_a_disable_sent_during_its_hold(bench, monkeypatch) -> None:
    bench.connect(NEW_MOTOR)
    started, release = threading.Event(), threading.Event()
    real_disable = bench.c.service.disable

    def slow_disable(*args, **kwargs):
        started.set()
        assert release.wait(3)
        return real_disable(*args, **kwargs)

    monkeypatch.setattr(bench.c.service, "disable", slow_disable)
    assert bench.c.change_address()  # drained; the change runs on the command lane
    bench.c.disable()
    bench.qtbot.waitUntil(started.is_set, timeout=3000)
    try:
        bench.qtbot.waitUntil(lambda: not bench.c.busy, timeout=10000)  # the change is done
        assert bench.c.is_connected  # the port stays open until the Disable has finished
    finally:
        release.set()
    bench.qtbot.waitUntil(lambda: not bench.c.is_connected, timeout=5000)
    assert bench.drive(NEW_MOTOR).read(R.SLAVE_ADDRESS.address, 1) == [T5_ADDRESS]
    assert not bench.errors()


def test_save_pauses_polling(bench, monkeypatch) -> None:
    # the drive may not answer while it writes its flash: that is not "lost contact"
    bench.connect()
    polls = []
    real_reading = module.read_reading

    def counted(motor):
        polls.append(1)
        return real_reading(motor)

    monkeypatch.setattr(module, "read_reading", counted)
    motor = bench.c.service.get_motor(T5)
    real_save = motor.save_parameters
    during = []

    def slow_save(*args, **kwargs):
        time.sleep(0.05)  # a poll already on its way may still land
        before = len(polls)
        time.sleep(0.6)  # three poll intervals
        during.append(len(polls) - before)
        return real_save(*args, **kwargs)

    monkeypatch.setattr(motor, "save_parameters", slow_save)
    assert bench.c.save()
    bench.idle()
    assert during == [0]
    count = len(polls)
    bench.qtbot.waitUntil(lambda: len(polls) > count, timeout=3000)  # polling resumed
    assert not bench.errors()


def test_set_zero_clears_607c_first_and_save_disables_first(bench) -> None:
    bench.connect()
    bench.apply()
    zeroed = []
    bench.c.zero_set.connect(lambda: zeroed.append(True))
    start = len(bench.writes())
    assert bench.c.set_zero()
    bench.qtbot.waitUntil(lambda: bool(zeroed) and bool(bench.c.rows), timeout=5000)
    writes = bench.writes()[start:]
    assert writes.index(R.HOME_OFFSET.address) < writes.index(R.HOMING_METHOD.address)
    assert bench.c.rows[-1]["6064h"] == 0
    assert bench.state() == ENABLED  # the homing run leaves the drive enabled
    assert bench.c.save()
    bench.idle()
    assert bench.state() == SWITCHED_ON
    assert bench.drive().read(R.SAVE_PARAMETERS.address, 2) == [0, 1]
    assert not bench.errors()


def test_address_change_stores_5_saves_and_disconnects(bench) -> None:
    bench.connect(NEW_MOTOR)
    assert bench.c.change_address()
    bench.qtbot.waitUntil(lambda: not bench.c.is_connected and not bench.c.busy, timeout=10000)
    drive = bench.drive(NEW_MOTOR)
    assert drive.read(R.SLAVE_ADDRESS.address, 1) == [T5_ADDRESS]
    assert drive.read(R.SAVE_PARAMETERS.address, 2) == [0, 1]
    assert any("5" in text for level, text in bench.notices if level == "info")


def test_address_change_refuses_a_drive_whose_position_still_changes(bench, monkeypatch) -> None:
    bench.connect(NEW_MOTOR)
    monkeypatch.setattr(module, "is_stationary", lambda motor, *args, **kwargs: False)
    assert bench.c.change_address()
    bench.idle()
    assert tr("tilt.refuse_moving") in "\n".join(bench.errors())
    assert bench.writes() == []
    assert bench.c.is_connected and not bench.c.draining  # resumed


# ------------------------------------------------------------ disconnect and shutdown


def test_disconnect_while_jogging_stops_the_axis_first(bench) -> None:
    zeroed_and_enabled(bench)
    jog_until_moving(bench)
    bench.qtbot.wait(200)  # the jog request has finished; only the drive is still moving
    assert bench.c.close_port()
    assert not bench.c.is_connected
    assert stays_put(bench)
    assert not bench.errors()


def test_disconnect_stays_connected_when_the_stop_is_not_confirmed(bench) -> None:
    zeroed_and_enabled(bench)
    jog_until_moving(bench)
    bench.bus.set_online(T5_ADDRESS, False)
    assert not bench.c.close_port()
    assert bench.c.is_connected
    assert bench.c.stop_confirmed is False
    assert tr("tilt.stop_unconfirmed") in bench.errors()
    assert bench.c.close_port(force=True)
    assert not bench.c.is_connected


def test_disconnect_anyway_works_from_the_stop_notice(bench) -> None:
    # the window may ask "disconnect anyway?" from the notice itself
    bench.connect()
    bench.bus.set_online(T5_ADDRESS, False)
    forced = []

    def on_notice(level: str, text: str) -> None:
        if text == tr("tilt.stop_unconfirmed"):
            forced.append(bench.c.close_port(force=True))

    bench.c.notice.connect(on_notice)
    assert not bench.c.close_port()
    assert forced == [True]
    assert not bench.c.is_connected


def quick_stop_while_jogging(bench, deceleration: int) -> None:
    """Jog at 1 degree/s (364 counts/s), then quick stop at `deceleration` counts/s²"""
    zeroed_and_enabled(bench)
    jog_until_moving(bench)
    assert bench.c._runner.wait_idle(2)  # the jog request has finished
    drive = bench.drive()
    drive.write(R.QUICK_STOP_DECELERATION.address, [deceleration >> 16, deceleration & 0xFFFF])
    drive.write(R.CONTROL_WORD.address, [0x000B])  # quick stop: the drive brakes on 6085h
    assert bench.state() == QUICK_STOP_ACTIVE


def test_stop_in_quick_stop_active_waits_until_the_axis_is_at_rest(bench) -> None:
    # Quick Stop Active is not rest: the drive is still braking (here for 1.8 s)
    quick_stop_while_jogging(bench, deceleration=200)
    assert bench.c.stop_and_drain()
    assert bench.drive()._velocity == 0
    assert stays_put(bench)


def test_stop_in_quick_stop_active_is_unconfirmed_while_still_moving(bench, monkeypatch) -> None:
    monkeypatch.setattr(module.TiltController, "STOP_CONFIRM_S", 0.5)
    quick_stop_while_jogging(bench, deceleration=1)  # minutes to stop
    assert not bench.c.stop_and_drain()
    assert bench.c.stop_confirmed is False
    assert bench.drive()._velocity != 0


def test_shutdown_while_jogging_stops_first(bench) -> None:
    zeroed_and_enabled(bench)
    jog_until_moving(bench)
    assert bench.c.shutdown() is True
    assert not bench.c.is_connected
    assert stays_put(bench)


def test_shutdown_reports_an_unconfirmed_stop(bench) -> None:
    zeroed_and_enabled(bench)
    bench.bus.set_online(T5_ADDRESS, False)
    assert bench.c.shutdown() is False
    assert not bench.c.is_connected


def test_disconnect_during_a_drain_is_refused(bench) -> None:
    bench.connect()
    nested, connected, draining = [], [], []
    bench.c.connected_changed.connect(connected.append)
    bench.c.draining_changed.connect(draining.append)
    # motion_changed fires inside the drain (the Halt is queued, then finishes)
    bench.c.motion_changed.connect(
        lambda _: nested.append((bench.c.draining, bench.c.close_port()))
    )
    assert bench.c.close_port()
    assert nested and all(during for during, _ in nested)
    assert not any(result for _, result in nested)
    assert connected == [False]
    assert draining == [True, False]
    assert not bench.c.is_connected


def test_resume_during_a_drain_changes_nothing(bench) -> None:
    bench.connect()
    bench.apply()
    seen = []

    def interfere(_: bool) -> None:
        bench.c.resume()
        seen.append((bench.c.draining, bench.c.jog_start(1.0)))

    bench.c.motion_changed.connect(interfere)
    assert bench.c.close_port()
    assert seen and all(draining and not jogged for draining, jogged in seen)
    assert not bench.c.is_connected


def test_shutdown_during_a_drain_still_closes(bench) -> None:
    bench.connect()
    connected = []
    bench.c.connected_changed.connect(connected.append)
    bench.c.motion_changed.connect(lambda _: bench.c.shutdown())
    assert bench.c.close_port()
    assert not bench.c.is_connected
    assert connected == [False]
    assert not bench.c.open_port(bench.url, T5_ADDRESS)  # shut down for good


# ------------------------------------------------------------ log


def test_record_and_export(bench, tmp_path) -> None:
    bench.connect()
    assert bench.c.record("step 1")
    bench.qtbot.waitUntil(lambda: bool(bench.c.rows), timeout=5000)
    path = tmp_path / "log.csv"
    bench.c.export_csv(str(path))
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("time,note,address,6064h,6063h")
    assert "step 1" in lines[1]
