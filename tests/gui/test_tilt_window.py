"""
Tilt bring-up window, on simulated drives (spec section 10)
"""

import time

import pytest
from PyQt5.QtWidgets import QFileDialog, QMessageBox

from servo_gui import i18n
from servo_gui.i18n import tr
from servo_gui.tilt_model import T5_ADDRESS, Reading
from servo_gui.tilt_window import TiltWindow
from servo_service import DriveState
from servo_service.motor_control.registers import Registers as R

from .tilt_bench import NEW_MOTOR

pytestmark = pytest.mark.usefixtures("qapp")

INT32_MIN, INT32_MAX = -(2**31), 2**31 - 1


def reading(position: int) -> Reading:
    return Reading(0x0040, DriveState.SWITCH_ON_DISABLED, 0, position, position, 0, 24.0)


def make_window(qtbot, bench) -> TiltWindow:
    w = TiltWindow(bench.c)
    qtbot.addWidget(w)
    w.show()
    return w


def test_connect_shows_the_drive_read_only(qtbot, bench) -> None:
    w = make_window(qtbot, bench)
    w.port.setEditText(bench.url)
    w.address.setValue(T5_ADDRESS)
    w.connect_btn.click()
    qtbot.waitUntil(lambda: bench.c.is_connected and not bench.c.busy, timeout=10000)
    qtbot.waitUntil(lambda: "10000" in w.values["angle"].text(), timeout=5000)
    assert "⚠" in w.values["angle"].text()
    assert "⚠" in w.identity["scale"].text()
    assert "608Fh" in w.warnings.text()
    assert bench.writes() == []
    assert not w.enable_btn.isEnabled() and not w.zero_btn.isEnabled()
    assert w.stop_btn.isEnabled() and w.disable_btn.isEnabled() and w.reset_btn.isEnabled()
    assert w.apply_open_btn.isEnabled() and not w.address_btn.isEnabled()


def test_change_address_shows_the_drive_before_asking(qtbot, bench, monkeypatch) -> None:
    w = make_window(qtbot, bench)
    asked = []
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a, **k: (asked.append(a[2]), QMessageBox.No)[1]
    )
    bench.connect(NEW_MOTOR)
    assert w.address_btn.isEnabled() and not w.apply_open_btn.isEnabled()
    w.address_btn.click()
    assert asked and "10000" in asked[0]
    assert R.SLAVE_ADDRESS.address not in bench.writes()


def test_motion_controls_follow_the_lock(qtbot, bench) -> None:
    w = make_window(qtbot, bench)
    bench.connect()
    bench.apply()
    qtbot.waitUntil(lambda: w.enable_btn.isEnabled(), timeout=3000)
    assert w.zero_btn.isEnabled() and w.move_to_btn.isEnabled() and w.move_by_btn.isEnabled()
    assert not w.jog_plus.isEnabled()  # the drive is not enabled yet
    assert bench.c.close_port()
    qtbot.waitUntil(lambda: not bench.c.is_connected and not bench.c.busy, timeout=5000)
    bench.connect()
    assert not w.enable_btn.isEnabled()


def test_bad_raw_input_is_reported_without_writing(qtbot, bench, dialogs) -> None:
    w = make_window(qtbot, bench)
    bench.connect()
    w.raw_address.setText("12G")
    w.raw_write_btn.click()
    assert dialogs and dialogs[-1][0] == "warning"
    w.raw_address.setText("03F3")
    w.raw_size.setCurrentIndex(0)  # 16-bit
    w.raw_value.setText("70000")
    w.raw_write_btn.click()
    qtbot.waitUntil(lambda: len([d for d in dialogs if d[0] == "warning"]) >= 2, timeout=5000)
    assert dialogs[-1] == ("warning", tr("regs.out_of_range"))  # the window's own check
    assert R.POLARITY.address not in bench.writes()


def test_raw_value_is_checked_before_the_lock_is_touched(
    qtbot, bench, dialogs, monkeypatch
) -> None:
    w = make_window(qtbot, bench)
    bench.connect()
    bench.apply()
    sent = []
    monkeypatch.setattr(bench.c, "write_register", lambda *args: sent.append(args) or True)
    w.raw_address.setText("012F")
    out_of_range = (
        (0, "65536"),
        (0, "-32769"),
        (0, "0x10000"),
        (1, "4294967296"),
        (1, "-2147483649"),
    )
    for index, text in out_of_range:
        w.raw_size.setCurrentIndex(index)  # 0: 16-bit, 1: 32-bit
        w.raw_value.setText(text)
        w.raw_write_btn.click()
        assert dialogs[-1] == ("warning", tr("regs.out_of_range")), text
    assert sent == []
    assert bench.c.applied == "open"  # a typo does not revoke motion permission
    accepted = (
        (0, "0080", 80),  # leading zeros: still decimal
        (0, "0x0080", 0x80),
        (0, "-32768", -32768),
        (0, "0xFFFF", 0xFFFF),
        (1, "-2147483648", INT32_MIN),
        (1, "0xFFFFFFFF", 0xFFFFFFFF),
    )
    for index, text, value in accepted:
        w.raw_size.setCurrentIndex(index)
        w.raw_value.setText(text)
        w.raw_write_btn.click()
        assert sent[-1] == (0x012F, index + 1, value), text
    assert len(sent) == len(accepted)


def test_a_changed_607d_is_flagged(qtbot, bench, dialogs) -> None:
    # spec 10, rule 7: 607Dh is left out of the re-check after a raw write, and flagged instead
    w = make_window(qtbot, bench)
    bench.connect()
    bench.apply()  # open limits: 607Dh holds the INT32 extremes
    assert "⚠" not in w.identity["limits"].text()
    assert bench.c.write_register(R.SOFTWARE_LIMIT_MAX.address, 2, 3641)  # +10 degrees
    bench.idle()
    assert bench.c.applied == "open"
    assert w.identity["limits"].text() == f"{INT32_MIN} … 3641 ⚠"
    warning = tr(
        "tilt.warn_limits",
        actual=f"{INT32_MIN} … 3641",
        expected=f"{INT32_MIN} … {INT32_MAX}",
    )
    assert warning in w.warnings.text().split("\n")
    bench.apply()  # Apply writes 607Dh again
    assert w.identity["limits"].text() == f"{INT32_MIN} … {INT32_MAX}"
    assert warning not in w.warnings.text()


def test_speed_restarts_after_a_new_scale_or_zero(qtbot, bench, monkeypatch) -> None:
    w = make_window(qtbot, bench)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)  # no Save
    bench.connect()
    c = bench.c
    c.reading_updated.emit(reading(72818))
    c.zero_set.emit()  # 6064h jumps to 0: not motion
    c.reading_updated.emit(reading(0))
    assert w.values["speed"].text() == "—"
    c.reading_updated.emit(reading(1000))
    c.identity_read.emit(c.identity)  # after Apply or a raw write: maybe another scale
    c.reading_updated.emit(reading(0))
    assert w.values["speed"].text() == "—"
    c.reading_updated.emit(reading(0))
    assert w.values["speed"].text() == "+0.00 °/s"


def test_speed_shows_for_two_readings_in_one_tick_of_the_system_clock(
    qtbot, bench, monkeypatch
) -> None:
    # Windows with Python 3.10: time.monotonic() steps every 15.6 ms. Two readings
    # that fell into one step carried the same time, and the speed stayed blank.
    w = make_window(qtbot, bench)
    bench.connect()
    monkeypatch.setattr(time, "monotonic", lambda: 1000.0)
    bench.c.reading_updated.emit(reading(0))
    bench.c.reading_updated.emit(reading(0))
    assert w.values["speed"].text() == "+0.00 °/s"


def test_export_failure_is_reported(qtbot, bench, dialogs, monkeypatch, tmp_path) -> None:
    w = make_window(qtbot, bench)
    bench.connect()
    assert bench.c.record("x")
    qtbot.waitUntil(lambda: w.log.rowCount() == 1, timeout=5000)
    assert w.export_btn.isEnabled()
    target = str(tmp_path / "missing" / "log.csv")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (target, ""))
    w.export_btn.click()
    assert dialogs and dialogs[-1][0] == "warning"


def test_closing_while_jogging_stops_the_axis_before_disconnecting(
    qtbot, bench, dialogs, monkeypatch
) -> None:
    w = make_window(qtbot, bench)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)  # no Save
    bench.connect()
    bench.apply()
    assert bench.c.set_zero()
    bench.idle()
    real_stop = bench.c.service.stop

    def stop(*args, **kwargs):
        time.sleep(0.05)  # on a real bus each request takes milliseconds; here none
        return real_stop(*args, **kwargs)

    monkeypatch.setattr(bench.c.service, "stop", stop)

    def position() -> int:
        return bench.drive().position()

    start = position()
    assert bench.c.jog_start(-1.0)  # slow: about 4 s to -80 degrees (time runs 20x)
    qtbot.wait(300)
    assert position() != start
    w.close()
    assert not bench.c.is_connected
    qtbot.wait(100)
    stopped_at = position()
    qtbot.wait(300)
    assert position() == stopped_at
    assert not [d for d in dialogs if d[0] != "information"]
    assert not bench.errors()


def test_closing_during_a_move_stops_it(qtbot, bench, dialogs) -> None:
    w = make_window(qtbot, bench)
    bench.connect()
    bench.apply()  # 608Fh 131072: the start reads -37.5 degrees
    assert bench.c.enable()
    bench.idle()
    assert bench.c.move_to(-54.0, 0.5)  # 16.5 degrees at 0.5 deg/s: seconds of real time
    qtbot.wait(300)
    assert bench.c.busy
    w.close()  # asks (dialogs answers Yes), then stops before disconnecting
    assert not bench.c.is_connected
    qtbot.wait(100)
    stopped_at = bench.drive().position()
    qtbot.wait(300)
    assert bench.drive().position() == stopped_at
    assert stopped_at > round(-53.0 * 131072 / 360)


def test_close_asks_when_the_stop_is_not_confirmed(qtbot, bench, monkeypatch) -> None:
    w = make_window(qtbot, bench)
    bench.connect()
    asked = []
    monkeypatch.setattr(bench.c, "stop_and_drain", lambda: False)
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a, **k: (asked.append(a[2]), QMessageBox.No)[1]
    )
    w.close()
    assert asked == [tr("tilt.close_unconfirmed")]
    assert bench.c.is_connected and w.isVisible()  # No: the window stays, still connected
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    w.close()
    assert not bench.c.is_connected


def test_settings_wait_while_jogging(qtbot, bench, monkeypatch) -> None:
    w = make_window(qtbot, bench)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)  # no Save
    bench.connect()
    bench.apply()
    assert bench.c.set_zero()
    bench.idle()
    assert bench.c.jog_start(-1.0)
    assert not w.raw_write_btn.isEnabled() and not w.apply_open_btn.isEnabled()
    bench.c.jog_stop()
    qtbot.waitUntil(lambda: w.raw_write_btn.isEnabled(), timeout=5000)


def test_every_text_has_an_entry(qtbot, bench, dialogs) -> None:
    w = make_window(qtbot, bench)
    bench.connect()
    bench.apply()
    assert bench.c.record("x")
    qtbot.waitUntil(lambda: w.log.rowCount() == 1, timeout=5000)
    qtbot.wait(400)
    assert i18n.MISSING == set()


def test_draining_disables_disconnect_and_the_commands(qtbot, bench, dialogs) -> None:
    w = make_window(qtbot, bench)
    bench.connect()
    bench.apply()
    qtbot.waitUntil(lambda: w.enable_btn.isEnabled(), timeout=3000)
    assert bench.c.record("before")
    qtbot.waitUntil(lambda: w.export_btn.isEnabled(), timeout=5000)
    assert bench.c.stop_and_drain()  # holds the controller until resume()
    assert bench.c.draining
    held = (
        w.export_btn,  # its modal file dialog would stall a drain
        w.disconnect_btn,
        w.apply_open_btn,
        w.apply_final_btn,
        w.save_btn,
        w.raw_read_btn,
        w.raw_write_btn,
        w.address_btn,
        w.enable_btn,
        w.jog_minus,
        w.jog_plus,
        w.move_by_btn,
        w.move_to_btn,
        w.zero_btn,
        w.record_btn,
    )
    assert [b.text() for b in held if b.isEnabled()] == []
    assert w.stop_btn.isEnabled() and w.disable_btn.isEnabled() and w.reset_btn.isEnabled()
    bench.c.resume()  # draining_changed alone re-enables them, before any poll
    assert w.disconnect_btn.isEnabled() and w.apply_open_btn.isEnabled()
    assert w.enable_btn.isEnabled() and w.record_btn.isEnabled() and w.export_btn.isEnabled()


def test_errors_while_draining_go_to_the_status_bar(qtbot, bench, dialogs, monkeypatch) -> None:
    w = make_window(qtbot, bench)
    bench.connect()
    asked = []
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a, **k: (asked.append(a[2]), QMessageBox.No)[1]
    )
    assert bench.c.stop_and_drain()
    bench.c.notice.emit("error", "lost during the drain")
    bench.c.zero_set.emit()  # no modal question inside a drain either
    assert dialogs == [] and asked == []
    assert w.statusBar().currentMessage() == "lost during the drain"
    bench.c.resume()
    bench.c.notice.emit("error", "after the drain")
    assert dialogs == [("warning", "after the drain")]
