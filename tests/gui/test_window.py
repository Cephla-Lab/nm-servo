"""
Main window and views, with a fake ServoService
"""

import pytest
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QMessageBox

from servo_gui import i18n
from servo_gui.controller import DriveController
from servo_gui.main_window import MainWindow
from servo_gui.register_catalog import BY_NAME
from servo_gui.views.console import build_request, parse_values
from servo_service import AxisName
from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
from servo_service.modbus_rtu.crc import append_crc
from servo_service.rigs import TILTER_AXES

from .fakes import FakeService, connect

pytestmark = pytest.mark.usefixtures("qapp")


@pytest.fixture
def window(qtbot, controller: DriveController, dialogs):  # type: ignore[no-untyped-def]
    w = MainWindow(controller)
    qtbot.addWidget(w)
    w.show()
    return w


def test_controls_follow_the_connection(qtbot, window: MainWindow) -> None:
    move = window.motion_view._command_buttons[0]
    assert not move.isEnabled()
    assert window.connection_panel._connect_btn.isEnabled()
    connect(qtbot, window.controller)
    assert move.isEnabled()
    assert not window.connection_panel._connect_btn.isEnabled()
    qtbot.waitUntil(
        lambda: window.status_panel._values["position"].text() == "12.500", timeout=3000
    )
    assert window.status_panel._values["torque"].text() == "-1.5"
    assert window.status_panel._values["mode"].text() == "PP (1)"


def test_every_text_has_an_entry(qtbot, window: MainWindow) -> None:
    connect(qtbot, window.controller)
    qtbot.wait(400)  # status updates fill in the status panel
    assert window.windowTitle() == "NiMotion Servo Control"
    assert i18n.MISSING == set()


def test_space_stops_except_while_typing(qtbot, window: MainWindow) -> None:
    window._on_focus_changed(None, window.console._values)
    assert window._stop_action.shortcut() == QKeySequence()
    window._on_focus_changed(None, window.motion_view._stop_btn)
    assert window._stop_action.shortcut() == QKeySequence(Qt.Key_Space)


def test_verify_flags_registers_that_differ_from_the_axis_config(
    qtbot, window: MainWindow, service: FakeService, dialogs
) -> None:
    connect(qtbot, window.controller)
    regs = service.client.registers
    regs[BY_NAME["ENCODER_RESOLUTION_NUM"].address] = 10000  # Z4 is configured for 131072
    regs[BY_NAME["ENCODER_RESOLUTION_DEN"].address] = 1
    regs[BY_NAME["POLARITY"].address] = 0x80

    window.registers_view._verify()
    qtbot.waitUntil(lambda: bool(dialogs), timeout=3000)
    kind, text = dialogs[-1]
    assert kind == "warning"
    assert "ENCODER_RESOLUTION_NUM: 10000" in text
    assert "POLARITY" not in text


def test_console_frame_and_values() -> None:
    frame = build_request(0x03, 4, 0x0381, 1, [])
    assert frame == append_crc(bytes([0x04, 0x03, 0x03, 0x81, 0x00, 0x01]))
    assert parse_values("6, 0x0F -1") == [6, 15, 0xFFFF]
    with pytest.raises(ValueError):
        parse_values("70000")


def test_close_while_homing_stops_it(qtbot, window: MainWindow, service: FakeService) -> None:
    connect(qtbot, window.controller)
    window.controller.home()
    qtbot.waitUntil(lambda: bool(service.called("home")), timeout=3000)
    window.close()
    assert service.called("stop")
    assert service.called("disconnect")


def test_the_axis_box_offers_the_default_table(qtbot, window: MainWindow) -> None:
    # T5's values are provisional: it is in the tilt window only
    assert list(window.connection_panel._axis_buttons) == [
        AxisName.Z4,
        AxisName.X1,
        AxisName.Y2,
        AxisName.Z3,
    ]


@pytest.mark.parametrize("service", [{**DEFAULT_AXIS_CONFIGS, **TILTER_AXES}], indirect=True)
def test_t5_shows_degrees_and_has_no_home(qtbot, window: MainWindow, monkeypatch) -> None:
    # A service that is given the tilt axis still shows it in its own unit
    connect(qtbot, window.controller)
    c = window.controller
    assert c.select_axis(AxisName.T5)
    qtbot.waitUntil(lambda: c.current_axis == AxisName.T5 and not c.busy, timeout=3000)
    motion = window.motion_view
    assert motion._target.suffix() == " °"
    assert motion._jog_speed.suffix() == " °/s"
    assert motion._profile_accel.suffix() == " °/s²"
    assert not motion._home_btn.isEnabled()
    assert window.status_panel._units["position"].text() == "°"
    assert window.status_panel._units["velocity"].text() == "°/s"
    assert "°" in window.connection_panel._axis_info.text()

    asked = []
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a, **k: (asked.append(a[2]), QMessageBox.No)[1]
    )
    motion._set_home_here()
    assert asked == [i18n.tr("motion.set_zero_confirm", axis="T5")]

    assert c.select_axis(AxisName.Z4)
    qtbot.waitUntil(lambda: c.current_axis == AxisName.Z4 and not c.busy, timeout=3000)
    assert motion._target.suffix() == " mm"
    assert motion._home_btn.isEnabled()


def test_go_is_disabled_until_homed(qtbot, window: MainWindow, service: FakeService) -> None:
    view = window.motion_view
    connect(qtbot, window.controller)
    qtbot.waitUntil(lambda: bool(service.called("status")), timeout=3000)

    # Before homing a position means nothing: no absolute move, and jog only creeps
    assert view._command_buttons[0].isEnabled()  # Enable
    assert not any(button.isEnabled() for button in view._homed_buttons)
    assert len(view._homed_buttons) == 4  # Move to, and the three presets
    creep = window.controller.axis_config().homing_velocity_high
    assert view._jog_speed.maximum() == creep

    service.homed = True
    qtbot.waitUntil(lambda: all(b.isEnabled() for b in view._homed_buttons), timeout=3000)
    assert view._jog_speed.maximum() == window.controller.axis_config().max_velocity


@pytest.fixture
def plain_window(qtbot, controller: DriveController):  # type: ignore[no-untyped-def]
    """The main window with its real error box (the `window` fixture records errors instead)"""
    w = MainWindow(controller)
    qtbot.addWidget(w)
    w.show()
    return w


def open_error_box(qtbot, window, text="Move failed: no response"):  # type: ignore[no-untyped-def]
    window.controller.notice.emit("error", text)
    box = window.error_box.box
    assert box is not None and box.isVisible()
    box.activateWindow()
    QApplication.setActiveWindow(box)
    qtbot.waitUntil(lambda: QApplication.activeWindow() is box, timeout=3000)
    return box


def test_an_error_does_not_block_the_window(qtbot, plain_window: MainWindow) -> None:
    box = open_error_box(qtbot, plain_window)

    assert not box.isModal()  # was: QMessageBox.warning, which takes the keyboard
    assert box.text() == "Move failed: no response"

    plain_window.controller.notice.emit("error", "Stop failed: port lost")
    assert plain_window.error_box.box is box  # one box: the new error replaces the text
    assert box.text() == "Stop failed: port lost"


def test_space_stops_while_an_error_box_is_open(
    qtbot, plain_window: MainWindow, service: FakeService
) -> None:
    connect(qtbot, plain_window.controller)
    box = open_error_box(qtbot, plain_window)

    QTest.keyClick(box, Qt.Key_Space)

    # was: Space pressed the box's OK button, and Stop was not called
    qtbot.waitUntil(lambda: bool(service.called("stop")), timeout=3000)
    assert box.isVisible()


def test_escape_estops_while_an_error_box_is_open(
    qtbot, plain_window: MainWindow, service: FakeService
) -> None:
    connect(qtbot, plain_window.controller)
    box = open_error_box(qtbot, plain_window)

    QTest.keyClick(box, Qt.Key_Escape)

    qtbot.waitUntil(lambda: bool(service.called("quick_stop")), timeout=3000)
    assert box.isVisible()  # Esc is E-stop here, not "close"


def move_by_button(window: MainWindow):  # type: ignore[no-untyped-def]
    for button in window.motion_view._command_buttons:
        if button.text() == i18n.tr("motion.move_by"):
            return button
    raise AssertionError("no Move by button")


def test_move_by_takes_a_negative_step(  # type: ignore[no-untyped-def]
    qtbot, window: MainWindow, monkeypatch
) -> None:
    connect(qtbot, window.controller)
    view = window.motion_view
    calls = []
    monkeypatch.setattr(window.controller, "move_by", lambda d, v: calls.append((d, v)))

    view._distance.setValue(-5.0)
    view._move_speed.setValue(20.0)
    move_by_button(window).click()

    # was: the absolute target's box, which only takes positions inside the stroke
    assert calls == [(-5.0, 20.0)]


def test_move_by_takes_a_small_step(qtbot, window: MainWindow) -> None:
    window.controller.select_axis(AxisName.X1)  # stroke 0.5 .. 200 mm
    view = window.motion_view

    view._distance.setValue(0.1)
    assert view._distance.value() == pytest.approx(0.1)  # was: refused, under stroke_min
    view._distance.setValue(-199.5)
    assert view._distance.value() == pytest.approx(-199.5)  # the whole stroke, either way
    view._distance.setValue(500.0)
    assert view._distance.value() == pytest.approx(199.5)

    assert view._target.minimum() == 0.5 and view._target.maximum() == 200.0  # unchanged
    assert view._distance.suffix() == " mm"
