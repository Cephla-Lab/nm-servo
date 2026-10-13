"""
Tilt bring-up controller, on simulated drives (spec section 10, plan review rules 1-5)
"""

import threading

import pytest

from servo_gui import tilt_controller as module
from servo_gui.i18n import tr
from servo_gui.tilt_model import T5_ADDRESS
from servo_service.motor_control.registers import Registers as R

from .tilt_bench import NEW_MOTOR

pytestmark = pytest.mark.usefixtures("qapp")

ENABLED, SWITCHED_ON, SWITCH_ON_DISABLED, QUICK_STOP_ACTIVE = 0x27, 0x23, 0x40, 0x07


def zeroed_and_enabled(bench) -> None:
    bench.connect()
    bench.apply()
    assert bench.c.set_zero()  # leaves the drive enabled at 0 degrees
    bench.idle()


def jog_until_moving(bench, speed=1.0) -> None:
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
    bench.apply(final=True)  # 608Fh is now 131072: the start reads 12.5 degrees
    assert bench.c.applied == "final"
    assert not bench.errors()


def test_final_limits_are_refused_outside_the_range(bench) -> None:
    bench.connect()
    bench.apply(final=True)  # factory scale: the start reads 163.84 degrees
    assert bench.c.applied is None
    assert any("163.84" in e for e in bench.errors())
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
    bench.drive().rejected_writes.add(R.POLARITY.address)
    bench.apply()
    assert bench.c.applied is None
    assert bench.errors()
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
    assert bench.c.write_register(R.POLARITY.address, 1, 0x80)
    bench.idle()
    assert bench.c.applied is None
    assert any("POLARITY" in e for e in bench.errors())


def test_failed_check_after_a_raw_write_revokes_motion(bench, monkeypatch) -> None:
    bench.connect()
    bench.apply()

    def fail(_motor):
        raise RuntimeError("lost reply after write")

    monkeypatch.setattr(module, "read_identity", fail)
    assert bench.c.write_register(R.POLARITY.address, 1, 0x80)
    bench.qtbot.waitUntil(lambda: bool(bench.errors()), timeout=3000)
    bench.idle()
    assert bench.drive().read(R.POLARITY.address, 1) == [0x80]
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
    assert bench.c.jog_start(1.0)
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


def test_stop_disable_and_reset_alarm_work_before_apply(bench) -> None:
    bench.connect()
    bench.c.stop()
    bench.c.disable()
    bench.c.reset_alarm()
    bench.qtbot.waitUntil(lambda: bool(bench.c.rows), timeout=5000)
    assert bench.c.rows[-1]["note"].startswith("Reset alarm")
    assert not bench.errors()


def test_reset_alarm_leaves_quick_stop_active_first(bench, monkeypatch) -> None:
    bench.connect()
    bench.apply()
    assert bench.c.enable()
    bench.idle()
    # The simulator leaves Quick Stop Active once at rest; this drive stays in it
    # (605Ah = 5-8), as a drive that paused and locked the axis does
    monkeypatch.setattr(bench.drive(), "_settle", lambda: None)
    bench.drive().write(R.CONTROL_WORD.address, [0x000B])  # quick stop
    assert bench.state() == QUICK_STOP_ACTIVE
    bench.c.reset_alarm()
    bench.qtbot.waitUntil(lambda: bool(bench.c.rows), timeout=5000)
    assert bench.state() == SWITCH_ON_DISABLED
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
