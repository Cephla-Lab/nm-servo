"""
Main window and views, with a fake ServoService
"""

import pytest
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence

from servo_gui import i18n
from servo_gui.controller import DriveController
from servo_gui.main_window import MainWindow
from servo_gui.register_catalog import BY_NAME
from servo_gui.views.console import build_request, parse_values
from servo_service.modbus_rtu.crc import append_crc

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


def test_every_text_is_translated_and_language_switch_keeps_state(
    qtbot, window: MainWindow
) -> None:
    connect(qtbot, window.controller)
    i18n.MISSING.clear()
    window._set_language(i18n.Language.CHINESE)
    assert window.windowTitle() == "NiMotion 伺服电机控制"
    window._set_language(i18n.Language.ENGLISH)
    assert i18n.MISSING == set()
    # the discarded views must not receive status updates any more (pytest-qt
    # fails the test on an exception in a slot, e.g. a deleted widget)
    qtbot.wait(400)
    # rebuilt views pick up the controller state
    assert not window.connection_panel._connect_btn.isEnabled()
    assert window.motion_view._command_buttons[0].isEnabled()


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
