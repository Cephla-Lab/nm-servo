"""
Tilt Bring-up Window

Commissioning the T5 tilt motor (STM2851): a read-only connection that shows
what the drive holds, Apply with open or final limits, the commissioning
writes, raw registers, motion behind the Apply lock, and a log of readings.
Everything that talks to the drive goes through TiltController (spec section 10).
"""

import time
from typing import Dict, Optional, Tuple

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QCloseEvent
from PyQt5.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from servo_service.motor_control import describe_fault

from .error_box import ErrorBox
from .i18n import tr
from .tilt_controller import TiltController
from .tilt_model import T5_ADDRESS, Identity, Reading, identity_warnings, tilt_config

LOG_COLUMNS = ("time", "note", "6063h", "6064h", "angle_deg", "state", "603Fh")
RAW_RANGES = {1: (-0x8000, 0xFFFF), 2: (-(2**31), 0xFFFFFFFF)}  # by size in registers
VALUE_KEYS = ("position", "internal", "angle", "speed", "state", "error", "bus")
IDENTITY_KEYS = (
    "encoder_bits",
    "scale",
    "control_mode",
    "restore",
    "firmware",
    "polarity",
    "range",
    "home_offset",
    "limits",
    "inputs",
    "voltages",
)


def parse_raw_value(text: str) -> int:
    """Decimal (leading zeros allowed: "0080" is 80) or hex with 0x, optionally signed"""
    text = text.strip()
    sign = -1 if text.startswith("-") else 1
    body = text[1:] if text[:1] in ("+", "-") else text
    if body[:1] in ("+", "-"):
        raise ValueError(text)
    return sign * int(body, 16 if body[:2].lower() == "0x" else 10)


def _spin(value: float, minimum: float, maximum: float, suffix: str) -> QDoubleSpinBox:
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(2)
    spin.setValue(value)
    spin.setSuffix(f" {suffix}")
    return spin


class TiltWindow(QMainWindow):
    """The T5 bring-up window"""

    def __init__(self, controller: Optional[TiltController] = None, simulate: bool = False) -> None:
        super().__init__()
        self._c = (
            controller if controller is not None else TiltController(simulate=simulate, parent=self)
        )
        self._config = tilt_config()
        self._identity: Optional[Identity] = None
        self._enabled = False
        self._last_position: Optional[Tuple[float, int]] = None  # (perf_counter time, 6064h)
        title = tr("tilt.title")
        if self._c.simulate:
            title += f" [{tr('sim.title')}]"
        self.setWindowTitle(title)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(self._build_connection_bar())
        middle = QHBoxLayout()
        middle.addWidget(self._build_drive_group())
        middle.addWidget(self._build_setup_group(), 1)
        layout.addLayout(middle)
        layout.addWidget(self._build_motion_group())
        layout.addWidget(self._build_log_group(), 1)
        self.setCentralWidget(central)

        c = self._c
        self.error_box = ErrorBox(self)
        c.notice.connect(self._on_notice)
        c.connected_changed.connect(self._on_connected)
        c.busy_changed.connect(lambda _busy: self._sync())
        c.motion_changed.connect(lambda _active: self._sync())
        c.draining_changed.connect(lambda _draining: self._sync())
        c.applied_changed.connect(self._on_applied)
        c.identity_read.connect(self._show_identity)
        c.reading_updated.connect(self._show_reading)
        c.reading_failed.connect(self._show_reading_failed)
        c.register_read.connect(self._show_register)
        c.recorded.connect(self._add_log_row)
        c.zero_set.connect(self._on_zero_set)

        self._refresh_ports()
        self._sync()
        self.resize(1000, 780)

    @property
    def controller(self) -> TiltController:
        return self._c

    # ------------------------------------------------------------ layout

    def _build_connection_bar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.addWidget(QLabel(tr("conn.port")))
        self.port = QComboBox()
        self.port.setEditable(True)
        self.port.setMinimumWidth(220)
        bar.addWidget(self.port)
        self.refresh_btn = QPushButton(tr("conn.refresh"))
        self.refresh_btn.clicked.connect(self._refresh_ports)
        bar.addWidget(self.refresh_btn)
        bar.addWidget(QLabel(tr("tilt.address")))
        self.address = QSpinBox()
        self.address.setRange(1, 247)
        self.address.setValue(T5_ADDRESS)
        bar.addWidget(self.address)
        self.connect_btn = QPushButton(tr("conn.connect"))
        self.connect_btn.clicked.connect(self._connect)
        bar.addWidget(self.connect_btn)
        self.disconnect_btn = QPushButton(tr("conn.disconnect"))
        self.disconnect_btn.clicked.connect(self._disconnect)
        bar.addWidget(self.disconnect_btn)
        self.connection = QLabel()
        bar.addWidget(self.connection, 1)
        return bar

    def _build_drive_group(self) -> QGroupBox:
        group = QGroupBox(tr("tilt.drive"))
        form = QFormLayout(group)
        self.values: Dict[str, QLabel] = {}
        for key in VALUE_KEYS:
            label = QLabel("—")
            label.setProperty("role", "value")
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.values[key] = label
            form.addRow(tr(f"tilt.value.{key}"), label)
        return group

    def _build_setup_group(self) -> QGroupBox:
        group = QGroupBox(tr("tilt.setup"))
        layout = QVBoxLayout(group)
        form = QFormLayout()
        self.identity: Dict[str, QLabel] = {}
        for key in IDENTITY_KEYS:
            label = QLabel("—")
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.identity[key] = label
            form.addRow(tr(f"tilt.id.{key}"), label)
        layout.addLayout(form)
        self.warnings = QLabel()
        self.warnings.setWordWrap(True)
        self.warnings.setStyleSheet("color: #ef6c00;")
        layout.addWidget(self.warnings)

        buttons = QHBoxLayout()
        self.address_btn = QPushButton(tr("tilt.change_address", address=T5_ADDRESS))
        self.address_btn.clicked.connect(self._change_address)
        self.apply_open_btn = QPushButton(tr("tilt.apply_open"))
        self.apply_open_btn.clicked.connect(lambda: self._c.apply(final=False))
        self.apply_final_btn = QPushButton(tr("tilt.apply_final"))
        self.apply_final_btn.clicked.connect(lambda: self._c.apply(final=True))
        self.save_btn = QPushButton(tr("tilt.save"))
        self.save_btn.clicked.connect(self._save)
        for button in (self.address_btn, self.apply_open_btn, self.apply_final_btn, self.save_btn):
            buttons.addWidget(button)
        layout.addLayout(buttons)

        raw = QHBoxLayout()
        raw.addWidget(QLabel(tr("regs.address")))
        self.raw_address = QLineEdit()
        self.raw_address.setPlaceholderText("012F")
        raw.addWidget(self.raw_address)
        self.raw_size = QComboBox()
        self.raw_size.addItem("16-bit", 1)
        self.raw_size.addItem("32-bit", 2)
        raw.addWidget(self.raw_size)
        self.raw_value = QLineEdit()
        self.raw_value.setPlaceholderText(tr("regs.value_hint"))
        raw.addWidget(self.raw_value)
        self.raw_read_btn = QPushButton(tr("regs.read_one"))
        self.raw_read_btn.clicked.connect(self._raw_read)
        raw.addWidget(self.raw_read_btn)
        self.raw_write_btn = QPushButton(tr("regs.write"))
        self.raw_write_btn.clicked.connect(self._raw_write)
        raw.addWidget(self.raw_write_btn)
        layout.addLayout(raw)
        return group

    def _build_motion_group(self) -> QGroupBox:
        config = self._config
        unit = config.unit
        group = QGroupBox(tr("tilt.motion"))
        grid = QGridLayout(group)

        self.stop_btn = QPushButton(tr("motion.stop"))
        self.stop_btn.setObjectName("stop")
        self.stop_btn.clicked.connect(self._c.stop)
        self.disable_btn = QPushButton(tr("motion.disable"))
        self.disable_btn.clicked.connect(self._c.disable)
        self.reset_btn = QPushButton(tr("tilt.reset_alarm"))
        self.reset_btn.clicked.connect(self._c.reset_alarm)
        self.enable_btn = QPushButton(tr("motion.enable"))
        self.enable_btn.clicked.connect(self._c.enable)
        for column, button in enumerate(
            (self.stop_btn, self.disable_btn, self.reset_btn, self.enable_btn)
        ):
            grid.addWidget(button, 0, column)

        self.jog_minus = QPushButton("◀ " + tr("stage.jog"))
        self.jog_plus = QPushButton(tr("stage.jog") + " ▶")
        self.jog_speed = _spin(2.0, 0.1, config.max_velocity, f"{unit}/s")
        for button, sign in ((self.jog_minus, -1.0), (self.jog_plus, 1.0)):
            button.setAutoRepeat(False)
            button.pressed.connect(lambda s=sign: self._c.jog_start(s * self.jog_speed.value()))
            button.released.connect(self._c.jog_stop)
        grid.addWidget(self.jog_minus, 1, 0)
        grid.addWidget(self.jog_plus, 1, 1)
        grid.addWidget(self.jog_speed, 1, 2)

        span = config.stroke_max - config.stroke_min
        grid.addWidget(QLabel(tr("tilt.step")), 2, 0)
        self.step = _spin(2.0, -span, span, unit)
        grid.addWidget(self.step, 2, 1)
        self.move_by_btn = QPushButton(tr("motion.move_by"))
        self.move_by_btn.clicked.connect(
            lambda: self._c.move_by(self.step.value(), self.move_speed.value())
        )
        grid.addWidget(self.move_by_btn, 2, 2)

        grid.addWidget(QLabel(tr("tilt.target")), 3, 0)
        self.target = _spin(0.0, config.stroke_min, config.stroke_max, unit)
        grid.addWidget(self.target, 3, 1)
        self.move_speed = _spin(config.default_velocity, 0.1, config.max_velocity, f"{unit}/s")
        grid.addWidget(self.move_speed, 3, 2)
        self.move_to_btn = QPushButton(tr("motion.move_to"))
        self.move_to_btn.clicked.connect(
            lambda: self._c.move_to(self.target.value(), self.move_speed.value())
        )
        grid.addWidget(self.move_to_btn, 3, 3)

        self.zero_btn = QPushButton(tr("tilt.set_zero"))
        self.zero_btn.clicked.connect(self._set_zero)
        grid.addWidget(self.zero_btn, 4, 0)
        return group

    def _build_log_group(self) -> QGroupBox:
        group = QGroupBox(tr("tilt.log"))
        layout = QVBoxLayout(group)
        row = QHBoxLayout()
        self.note = QLineEdit()
        self.note.setPlaceholderText(tr("tilt.note_hint"))
        row.addWidget(self.note, 1)
        self.record_btn = QPushButton(tr("tilt.record"))
        self.record_btn.clicked.connect(lambda: self._c.record(self.note.text().strip()))
        row.addWidget(self.record_btn)
        self.export_btn = QPushButton(tr("tilt.export"))
        self.export_btn.clicked.connect(self._export)
        row.addWidget(self.export_btn)
        layout.addLayout(row)
        self.log = QTableWidget(0, len(LOG_COLUMNS))
        self.log.setHorizontalHeaderLabels(list(LOG_COLUMNS))
        self.log.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.log)
        return group

    # ------------------------------------------------------------ actions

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
            self._c.open_port(port, self.address.value())

    def _disconnect(self) -> None:
        """Disconnect stops and drains first; if the stop is not confirmed, ask"""
        if self._c.close_port():
            return
        if self._c.stop_confirmed is False and self._confirm(tr("tilt.disconnect_anyway")):
            self._c.close_port(force=True)

    def _confirm(self, text: str) -> bool:
        reply = QMessageBox.question(
            self, tr("app.confirm"), text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        return reply == QMessageBox.Yes

    def _change_address(self) -> None:
        identity = self._identity
        if identity is None:
            return
        text = tr(
            "tilt.change_address_confirm",
            address=self._c.address,
            new=T5_ADDRESS,
            resolution=identity.scale.describe(),
            bits=identity.encoder_bits,
        )
        if self._confirm(text):
            self._c.change_address()

    def _save(self) -> None:
        if self._enabled and not self._confirm(tr("tilt.save_disable_confirm")):
            return
        self._c.save()

    def _set_zero(self) -> None:
        if self._confirm(tr("tilt.set_zero_confirm")):
            self._c.set_zero()

    def _on_zero_set(self) -> None:
        self._last_position = None  # 6064h jumped to 0: no speed across the jump
        if self._c.draining:  # no modal question inside a drain; Save is refused there anyway
            return
        if self._confirm(tr("tilt.save_after_zero")):
            self._c.save()

    def _raw_target(self) -> Optional[Tuple[int, int]]:
        try:
            address = int(self.raw_address.text().strip(), 16)
        except ValueError:
            QMessageBox.warning(self, tr("app.error"), tr("regs.bad_address"))
            return None
        return address, int(self.raw_size.currentData())

    def _raw_read(self) -> None:
        target = self._raw_target()
        if target is not None:
            address, size = target
            self._c.read_register(address, size, signed=size == 2)

    def _raw_write(self) -> None:
        """Checked here first, so a typo does not reach the controller (which revokes the lock)"""
        target = self._raw_target()
        if target is None:
            return
        try:
            value = parse_raw_value(self.raw_value.text())
        except ValueError:
            QMessageBox.warning(self, tr("app.error"), tr("regs.bad_value"))
            return
        address, size = target
        low, high = RAW_RANGES[size]
        if not low <= value <= high:
            QMessageBox.warning(self, tr("app.error"), tr("regs.out_of_range"))
            return
        if self._confirm(tr("tilt.raw_write_confirm", address=f"0x{address:04X}", value=value)):
            self._c.write_register(address, size, value)

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, tr("tilt.export"), "t5-bringup.csv", "CSV (*.csv)"
        )
        if not path:
            return
        try:
            self._c.export_csv(path)
        except OSError as e:
            QMessageBox.warning(self, tr("app.error"), f"{tr('tilt.export_failed')}: {e}")

    # ------------------------------------------------------------ display

    def _on_connected(self, connected: bool) -> None:
        self._last_position = None
        if not connected:
            self._enabled = False
            self._identity = None
            for label in (*self.values.values(), *self.identity.values()):
                label.setText("—")
            self.warnings.setText("")
        self._sync()

    def _on_applied(self, _applied: object) -> None:
        self._show_limits()  # the lock (re)opened or closed: compare 607Dh with what applies now
        self._sync()

    def _show_identity(self, identity: Identity) -> None:
        self._identity = identity
        self._last_position = None  # maybe another scale: no speed across the change
        scale = identity.scale
        mismatch = scale.resolution != (
            self._config.encoder_resolution,
            self._config.encoder_resolution_denominator,
        )
        i = self.identity
        i["encoder_bits"].setText(str(identity.encoder_bits))
        i["scale"].setText(
            f"608Fh {scale.describe()} · 6091h {scale.gear[0]}/{scale.gear[1]}"
            + (" ⚠" if mismatch else "")
        )
        i["control_mode"].setText(str(identity.control_mode))
        i["restore"].setText(
            tr("tilt.restore_value", mode=identity.restore_mode, cut=identity.blocking_position)
        )
        i["firmware"].setText(f"0x{identity.firmware:08X}")
        i["polarity"].setText(f"0x{scale.polarity:02X}")
        i["range"].setText(f"{identity.position_range[0]} … {identity.position_range[1]}")
        i["home_offset"].setText(str(identity.home_offset))
        inputs = " · ".join(
            f"DI{n} {function}/{logic}"
            for n, (function, logic) in enumerate(identity.inputs, start=1)
        )
        i["inputs"].setText(f"{inputs} · levels 0b{identity.input_levels:03b}")
        i["voltages"].setText(
            tr(
                "tilt.voltages",
                rated=identity.rated_voltage,
                under=identity.under_voltage,
                over=identity.over_voltage,
                bus=f"{identity.bus_voltage:.1f}",
            )
        )
        self._show_limits()

    def _show_limits(self) -> None:
        """
        607Dh and the warnings. A raw write may change 607Dh without closing the
        lock (spec 10, rule 7: the overrun test narrows it), so it is flagged
        when it differs from what the Apply behind the open lock wrote.
        """
        identity = self._identity
        if identity is None:
            return
        low, high = identity.software_limits
        warnings = identity_warnings(identity, self._config)
        applied = self._c.applied_config
        changed = False
        if (
            applied is not None
            and applied.drive_limit_min is not None
            and applied.drive_limit_max is not None
        ):
            expected = (
                applied.limit_to_counts(applied.drive_limit_min),
                applied.limit_to_counts(applied.drive_limit_max),
            )
            changed = (low, high) != expected
            if changed:
                warnings.append(
                    tr(
                        "tilt.warn_limits",
                        actual=f"{low} … {high}",
                        expected=f"{expected[0]} … {expected[1]}",
                    )
                )
        self.identity["limits"].setText(f"{low} … {high}" + (" ⚠" if changed else ""))
        self.warnings.setText("\n".join(warnings))

    def _show_reading(self, reading: Reading) -> None:
        self._enabled = reading.enabled
        v = self.values
        v["position"].setText(str(reading.position))
        v["internal"].setText(str(reading.internal))
        identity = self._identity
        now = time.perf_counter()  # monotonic() steps every 15.6 ms on Windows
        if identity is not None:
            angle = identity.scale.angle(reading.position)
            mismatch = identity.scale.resolution != (
                self._config.encoder_resolution,
                self._config.encoder_resolution_denominator,
            )
            text = (
                "—"
                if angle is None
                else tr("tilt.angle_value", angle=f"{angle:+.2f}", scale=identity.scale.describe())
            )
            v["angle"].setText(text + (" ⚠" if mismatch else ""))
            # 606Ch is whole rpm (1 rpm = 6 °/s), so the speed comes from 6064h between polls
            speed = None
            if self._last_position is not None:
                then, position = self._last_position
                change = identity.scale.angle(reading.position - position)
                if change is not None and now > then:
                    speed = change / (now - then)
            v["speed"].setText("—" if speed is None else f"{speed:+.2f} °/s")
        self._last_position = (now, reading.position)
        v["state"].setText(reading.state.value)
        v["state"].setToolTip("")
        v["error"].setText(
            "—"
            if not reading.error_code
            else f"0x{reading.error_code:04X} {describe_fault(reading.error_code)}"
        )
        v["bus"].setText(f"{reading.bus_voltage:.1f} V")
        self._sync()

    def _show_reading_failed(self, message: str) -> None:
        self.values["state"].setText(tr("tilt.no_response"))
        self.values["state"].setToolTip(message)

    def _show_register(self, address: int, value: int) -> None:
        self.raw_value.setText(str(value))
        self.statusBar().showMessage(
            tr(
                "tilt.register_value",
                address=f"0x{address:04X}",
                value=value,
                hex=f"0x{value & 0xFFFFFFFF:X}",
            ),
            8000,
        )

    def _add_log_row(self, row: Dict[str, object]) -> None:
        index = self.log.rowCount()
        self.log.insertRow(index)
        for column, key in enumerate(LOG_COLUMNS):
            self.log.setItem(index, column, QTableWidgetItem(str(row.get(key, ""))))
        self.log.scrollToBottom()
        self._sync()

    def _on_notice(self, level: str, text: str) -> None:
        if level != "error":
            self.statusBar().showMessage(text, 8000)
        elif self._c.draining:  # keep the drain's question the only box on screen
            self.statusBar().showMessage(text)
        else:
            self.error_box.show(text)  # never modal: the window stays usable

    def _sync(self) -> None:
        """Enable the controls that make sense now"""
        c = self._c
        connected, busy, applied = c.is_connected, c.busy, c.applied
        for widget in (self.port, self.refresh_btn, self.address, self.connect_btn):
            widget.setEnabled(not connected and not busy)
        # A drain (Disconnect, close, the address change) holds the controller: of the
        # drive controls only Stop, Disable and Reset alarm stay (spec 10, rule 8; Stop
        # then only says that the drain halts the axis)
        held = c.draining
        self.disconnect_btn.setEnabled(connected and not held)  # it stops and drains first
        setup = connected and not busy and not held
        settings = setup and not c.motion_active  # configuration waits for a confirmed stop
        at_t5 = c.address == T5_ADDRESS
        self.address_btn.setEnabled(settings and not at_t5)
        self.apply_open_btn.setEnabled(settings and at_t5)
        self.apply_final_btn.setEnabled(settings and at_t5)
        for widget in (self.save_btn, self.raw_write_btn):
            widget.setEnabled(settings)
        self.raw_read_btn.setEnabled(setup)
        for widget in (self.stop_btn, self.disable_btn, self.reset_btn):
            widget.setEnabled(connected)
        self.record_btn.setEnabled(connected and not held)
        motion = setup and applied is not None
        for widget in (self.enable_btn, self.move_by_btn, self.move_to_btn, self.zero_btn):
            widget.setEnabled(motion)
        for widget in (self.jog_minus, self.jog_plus):
            widget.setEnabled(motion and self._enabled)
        self.export_btn.setEnabled(bool(c.rows) and not held)  # a modal file dialog stalls a drain
        if connected:
            self.connection.setText(
                tr(
                    "tilt.connected",
                    address=c.address,
                    applied=tr(f"tilt.applied.{applied or 'none'}"),
                )
            )
            color = "#2e7d32" if applied else "#ef6c00"
            self.connection.setStyleSheet(f"color: {color}; font-weight: bold;")
        else:
            self.connection.setText(tr("conn.connecting") if busy else tr("conn.disconnected"))
            self.connection.setStyleSheet("color: #757575;")

    def closeEvent(self, event: QCloseEvent) -> None:
        c = self._c
        if c.busy and not self._confirm(tr("app.quit_busy")):
            event.ignore()
            return
        # Halt, confirm standstill and drain before the port closes; if the stop
        # cannot be confirmed (drive not answering), the user decides
        if c.is_connected and not c.stop_and_drain():
            if not self._confirm(tr("tilt.close_unconfirmed")):
                c.resume()
                event.ignore()
                return
        c.shutdown(stop_motion=False)
        event.accept()
