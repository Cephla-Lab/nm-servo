"""
Stage Window

A simple window for the 3-axis stage: one panel per axis (position, state,
enable, home, go to, jog, stop) and buttons for all axes at once. Everything
that talks to the drives goes through the StageController.
"""

from typing import Dict, Optional

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QCloseEvent, QKeySequence
from PyQt5.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QShortcut,
    QVBoxLayout,
    QWidget,
)

from servo_service import AxisName, AxisStatus
from servo_service.motor_control import describe_fault

from .error_box import ErrorBox
from .i18n import tr
from .stage_controller import StageController


def _spin(value: float, minimum: float, maximum: float, suffix: str) -> QDoubleSpinBox:
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(2)
    spin.setValue(value)
    spin.setSuffix(f" {suffix}")
    return spin


class AxisPanel(QGroupBox):
    """Position, state and controls of one axis"""

    def __init__(self, controller: StageController, axis: AxisName) -> None:
        super().__init__(axis.value)
        self._c = controller
        self._axis = axis
        config = controller.config(axis)
        self._enabled = False
        self._fault = False
        self._homed = False  # as the last polled status said

        layout = QVBoxLayout(self)
        info = QLabel(
            tr(
                "stage.axis_info",
                slave=config.slave_id,
                lo=f"{config.stroke_min:g}",
                hi=f"{config.stroke_max:g}",
            )
        )
        info.setStyleSheet("color: #757575;")
        layout.addWidget(info)

        self.position = QLabel("—")
        self.position.setObjectName("position")
        self.position.setAlignment(Qt.AlignRight)
        layout.addWidget(self.position)
        self.velocity = QLabel("")
        self.velocity.setAlignment(Qt.AlignRight)
        layout.addWidget(self.velocity)
        self.state = QLabel(tr("conn.disconnected"))
        self.state.setWordWrap(True)
        layout.addWidget(self.state)

        row = QHBoxLayout()
        self.enable_btn = QPushButton(tr("motion.enable"))
        self.enable_btn.clicked.connect(self._toggle_enable)
        row.addWidget(self.enable_btn)
        self.home_btn = QPushButton(tr("motion.home"))
        self.home_btn.clicked.connect(lambda: self._c.home(self._axis))
        row.addWidget(self.home_btn)
        self.reset_btn = QPushButton(tr("stage.reset"))
        self.reset_btn.clicked.connect(lambda: self._c.fault_reset(self._axis))
        row.addWidget(self.reset_btn)
        layout.addLayout(row)

        grid = QGridLayout()
        grid.addWidget(QLabel(tr("stage.target")), 0, 0)
        self.target = _spin(config.stroke_min, config.stroke_min, config.stroke_max, "mm")
        grid.addWidget(self.target, 0, 1)
        grid.addWidget(QLabel(tr("stage.speed")), 1, 0)
        self.speed = _spin(min(20.0, config.max_velocity), 1.0, config.max_velocity, "mm/s")
        grid.addWidget(self.speed, 1, 1)
        self.go_btn = QPushButton(tr("stage.go"))
        self.go_btn.clicked.connect(self._go)
        grid.addWidget(self.go_btn, 0, 2, 2, 1)
        layout.addLayout(grid)

        jog = QHBoxLayout()
        self.jog_minus = QPushButton("◀ " + tr("stage.jog"))
        self.jog_plus = QPushButton(tr("stage.jog") + " ▶")
        for button, sign in ((self.jog_minus, -1.0), (self.jog_plus, 1.0)):
            button.setAutoRepeat(False)
            button.pressed.connect(
                lambda s=sign: self._c.jog_start(self._axis, s * self.jog_speed.value())
            )
            button.released.connect(lambda: self._c.jog_stop(self._axis))
            jog.addWidget(button)
        self.jog_speed = _spin(min(10.0, config.max_velocity), 1.0, config.max_velocity, "mm/s")
        jog.addWidget(self.jog_speed)
        layout.addLayout(jog)

        self.stop_btn = QPushButton(tr("motion.stop"))
        self.stop_btn.setObjectName("stop")
        self.stop_btn.clicked.connect(lambda: self._c.stop(self._axis))
        layout.addWidget(self.stop_btn)
        layout.addStretch()

        controller.status_updated.connect(self._on_status)
        controller.status_failed.connect(self._on_status_failed)
        controller.online_changed.connect(self._on_axis_event)
        controller.busy_changed.connect(self._on_axis_event)
        controller.connected_changed.connect(lambda _c: self.sync())
        self.sync()

    def _on_axis_event(self, axis: AxisName, _value: bool) -> None:
        if axis == self._axis:
            self.sync()

    def _toggle_enable(self) -> None:
        if self._enabled:
            self._c.disable(self._axis)
        else:
            self._c.enable(self._axis)

    def _go(self) -> None:
        self._c.move_to(self._axis, self.target.value(), self.speed.value())

    def sync(self) -> None:
        """Enable the controls that make sense now"""
        online = self._c.is_online(self._axis)
        busy = self._c.is_busy(self._axis)
        for widget in (self.enable_btn, self.home_btn):
            widget.setEnabled(online and not busy)
        # Before homing a position means nothing: no absolute move, and a jog
        # only creeps (the library refuses a faster one)
        homed = online and self._homed
        self.go_btn.setEnabled(homed and not busy)
        self.go_btn.setToolTip("" if homed else tr("motion.home_first"))
        config = self._c.config(self._axis)
        creep = min(config.homing_velocity_high, config.max_velocity)
        self.jog_speed.setMaximum(config.max_velocity if homed else creep)
        self.reset_btn.setEnabled(online and not busy and self._fault)
        for widget in (self.jog_minus, self.jog_plus):
            widget.setEnabled(online and not busy and self._enabled)
        # Stop stays available for an axis that went offline: it may be moving
        self.stop_btn.setEnabled(self._c.has_answered(self._axis))
        if not online:
            self.state.setText(
                tr("stage.no_response") if self._c.is_connected else tr("conn.disconnected")
            )
            self.state.setStyleSheet("color: #757575;")

    def _on_status(self, status: AxisStatus) -> None:
        if status.axis != self._axis:
            return
        self.position.setText(f"{status.position_mm:8.3f} mm")
        velocity = status.velocity_mm_s if abs(status.velocity_mm_s) >= 0.05 else 0.0
        self.velocity.setText(f"{velocity:+.1f} mm/s" if velocity else "0.0 mm/s")
        self._enabled = status.is_enabled
        self._fault = status.is_fault
        if status.is_homed != self._homed:
            self._homed = status.is_homed
            self.sync()
        self.enable_btn.setText(tr("motion.disable") if status.is_enabled else tr("motion.enable"))
        parts = [status.state.value]
        if status.is_homed:
            parts.append(tr("stage.homed"))
        if self._c.is_busy(self._axis):
            parts.append(tr("stage.busy"))
        color = "#2e7d32" if status.is_enabled else "#424242"
        if status.is_fault or status.error_code:
            parts.append(f"0x{status.error_code:04X} {describe_fault(status.error_code)}")
            color = "#c62828" if status.is_fault else "#ef6c00"
        self.state.setText(" · ".join(parts))
        self.state.setStyleSheet(f"color: {color};")
        self.sync()

    def _on_status_failed(self, axis: AxisName) -> None:
        if axis == self._axis:
            self.state.setText(tr("stage.no_response"))
            self.state.setStyleSheet("color: #c62828;")


class StageWindow(QMainWindow):
    """Three axes side by side, with all-axes controls"""

    def __init__(
        self, controller: Optional[StageController] = None, simulate: bool = False
    ) -> None:
        super().__init__()
        self._c = (
            controller
            if controller is not None
            else StageController(simulate=simulate, parent=self)
        )
        title = tr("stage.title")
        if self._c.simulate:
            title += f" [{tr('sim.title')}]"
        self.setWindowTitle(title)
        self.error_box = ErrorBox(self)
        self._c.notice.connect(self._on_notice)
        self._c.connected_changed.connect(lambda _c: self._sync())
        self._c.busy_changed.connect(lambda _a, _b: self._sync())

        central = QWidget()
        layout = QVBoxLayout(central)

        bar = QHBoxLayout()
        bar.addWidget(QLabel(tr("conn.port")))
        self.port = QComboBox()
        self.port.setEditable(True)
        self.port.setMinimumWidth(220)
        bar.addWidget(self.port)
        self.refresh_btn = QPushButton(tr("conn.refresh"))
        self.refresh_btn.clicked.connect(self._refresh_ports)
        bar.addWidget(self.refresh_btn)
        self.connect_btn = QPushButton(tr("conn.connect"))
        self.connect_btn.clicked.connect(self._connect)
        bar.addWidget(self.connect_btn)
        self.disconnect_btn = QPushButton(tr("conn.disconnect"))
        self.disconnect_btn.clicked.connect(self._c.close_port)
        bar.addWidget(self.disconnect_btn)
        self.connection = QLabel()
        bar.addWidget(self.connection, 1)
        layout.addLayout(bar)

        panels = QHBoxLayout()
        self.panels: Dict[AxisName, AxisPanel] = {}
        for axis in self._c.axes:
            panel = AxisPanel(self._c, axis)
            self.panels[axis] = panel
            panels.addWidget(panel)
        layout.addLayout(panels, 1)

        actions = QHBoxLayout()
        self.enable_all_btn = QPushButton(tr("stage.enable_all"))
        self.enable_all_btn.clicked.connect(self._c.enable_all)
        actions.addWidget(self.enable_all_btn)
        self.disable_all_btn = QPushButton(tr("stage.disable_all"))
        self.disable_all_btn.clicked.connect(self._c.disable_all)
        actions.addWidget(self.disable_all_btn)
        self.home_all_btn = QPushButton(tr("stage.home_all"))
        self.home_all_btn.setToolTip(tr("stage.home_all_tip"))
        self.home_all_btn.clicked.connect(self._c.home_all)
        actions.addWidget(self.home_all_btn)
        actions.addStretch()
        self.stop_all_btn = QPushButton(tr("stage.stop_all"))
        self.stop_all_btn.setObjectName("stop")
        self.stop_all_btn.clicked.connect(self._c.stop_all)
        actions.addWidget(self.stop_all_btn)
        self.estop_btn = QPushButton(tr("stage.estop_all"))
        self.estop_btn.setObjectName("estop")
        self.estop_btn.clicked.connect(self._c.quick_stop_all)
        actions.addWidget(self.estop_btn)
        layout.addLayout(actions)
        self.setCentralWidget(central)

        self._bind_shortcuts()
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.focusChanged.connect(self._on_focus_changed)

        self._refresh_ports()
        self._sync()
        self.resize(1100, 520)

    @property
    def controller(self) -> StageController:
        return self._c

    def _refresh_ports(self) -> None:
        self.port.clear()
        for port in self._c.ports():
            self.port.addItem(port.display_name, port.device)

    def _port_name(self) -> str:
        index = self.port.findText(self.port.currentText())
        if index >= 0 and self.port.itemData(index):
            return str(self.port.itemData(index))
        return self.port.currentText().strip()

    def _connect(self) -> None:
        port = self._port_name()
        if port:
            self._c.open_port(port)

    def _sync(self) -> None:
        connected, busy = self._c.is_connected, self._c.any_busy
        for widget in (self.port, self.refresh_btn, self.connect_btn):
            widget.setEnabled(not connected and not busy)
        self.disconnect_btn.setEnabled(connected and not busy)
        for widget in (self.enable_all_btn, self.disable_all_btn, self.home_all_btn):
            widget.setEnabled(connected and not busy)
        for widget in (self.stop_all_btn, self.estop_btn):
            widget.setEnabled(connected)
        if connected:
            online = [a.value for a in self._c.axes if self._c.is_online(a)]
            self.connection.setText(tr("stage.connected", axes=", ".join(online) or "—"))
            self.connection.setStyleSheet("color: #2e7d32; font-weight: bold;")
        else:
            self.connection.setText(tr("conn.connecting") if busy else tr("conn.disconnected"))
            self.connection.setStyleSheet("color: #757575;")

    def _on_focus_changed(self, _old: Optional[QWidget], new: Optional[QWidget]) -> None:
        """Space means Stop all, except while typing in a field"""
        typing = isinstance(new, (QLineEdit, QAbstractSpinBox))
        self._stop_shortcut.setEnabled(not typing)

    def _bind_shortcuts(self) -> None:
        """
        Space stops every axis and Esc E-stops them, for the whole application:
        they must fire whichever window has the focus, the error box included
        """
        for old in getattr(self, "_shortcuts", ()):
            old.setParent(None)
        stop = QShortcut(QKeySequence(Qt.Key_Space), self, self._c.stop_all)
        estop = QShortcut(QKeySequence(Qt.Key_Escape), self, self._c.quick_stop_all)
        for shortcut in (stop, estop):
            shortcut.setContext(Qt.ApplicationShortcut)
        self._stop_shortcut = stop
        self._shortcuts = (stop, estop)

    def _on_notice(self, level: str, text: str) -> None:
        if level == "error":
            self.error_box.show(text)  # never modal: Space must still stop the axes
        else:
            self.statusBar().showMessage(text, 8000)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._c.any_busy:
            reply = QMessageBox.question(
                self,
                tr("app.confirm"),
                tr("app.quit_busy"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                event.ignore()
                return
        self._c.shutdown(stop_motion=True)
        event.accept()
