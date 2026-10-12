"""
Modbus Console

Raw Modbus RTU requests (FC 03/04/06/10) with a frame preview and a log.
"""

import time
from typing import List, Optional

from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from servo_service import AxisName
from servo_service.modbus_rtu import FrameBuilder, FunctionCode, ModbusClient

from ..controller import DriveController
from ..i18n import tr
from ..register_catalog import BY_NAME

QUICK_READS = ["STATUS_WORD", "CONTROL_WORD", "POSITION_ACTUAL", "VELOCITY_ACTUAL", "ERROR_CODE"]

FUNCTIONS = [
    (FunctionCode.READ_HOLDING_REGISTERS, "console.fc03"),
    (FunctionCode.READ_INPUT_REGISTERS, "console.fc04"),
    (FunctionCode.WRITE_SINGLE_REGISTER, "console.fc06"),
    (FunctionCode.WRITE_MULTIPLE_REGISTERS, "console.fc10"),
]


def parse_values(text: str) -> List[int]:
    """Space/comma-separated register values: decimal, or hex with 0x; negative = INT16"""
    values = []
    for part in text.replace(",", " ").split():
        value = int(part, 16) if part.lower().startswith(("0x", "-0x")) else int(part)
        if -0x8000 <= value < 0:
            value &= 0xFFFF
        if not 0 <= value <= 0xFFFF:
            raise ValueError(part)
        values.append(value)
    return values


def build_request(fc: int, slave: int, address: int, count: int, values: List[int]) -> bytes:
    """Complete request frame (with CRC) for the preview and log"""
    if fc == FunctionCode.READ_HOLDING_REGISTERS:
        request = FrameBuilder.build_read_holding_registers(slave, address, count)
    elif fc == FunctionCode.READ_INPUT_REGISTERS:
        request = FrameBuilder.build_read_input_registers(slave, address, count)
    elif fc == FunctionCode.WRITE_SINGLE_REGISTER:
        if len(values) != 1:
            raise ValueError(tr("console.one_value"))
        request = FrameBuilder.build_write_single_register(slave, address, values[0])
    else:
        if not values:
            raise ValueError(tr("console.no_values"))
        request = FrameBuilder.build_write_multiple_registers(slave, address, values)
    return request.to_bytes()


class ModbusConsole(QWidget):
    """Send raw Modbus requests to any slave"""

    def __init__(self, controller: DriveController, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._c = controller
        self._tx = self._rx = self._errors = 0

        layout = QVBoxLayout(self)

        request = QGroupBox(tr("console.request"))
        grid = QGridLayout(request)
        grid.addWidget(QLabel(tr("console.slave")), 0, 0)
        self._slave = QSpinBox()
        self._slave.setRange(1, 247)
        grid.addWidget(self._slave, 0, 1)
        grid.addWidget(QLabel(tr("console.function")), 0, 2)
        self._function = QComboBox()
        for fc, key in FUNCTIONS:
            self._function.addItem(tr(key), int(fc))
        grid.addWidget(self._function, 0, 3)

        grid.addWidget(QLabel(tr("console.address")), 1, 0)
        self._address = QLineEdit("0381")
        grid.addWidget(self._address, 1, 1)
        self._count_label = QLabel(tr("console.count"))
        grid.addWidget(self._count_label, 1, 2)
        self._count = QSpinBox()
        self._count.setRange(1, 125)
        grid.addWidget(self._count, 1, 3)
        self._values_label = QLabel(tr("console.values"))
        grid.addWidget(self._values_label, 2, 0)
        self._values = QLineEdit()
        self._values.setPlaceholderText(tr("console.values_hint"))
        grid.addWidget(self._values, 2, 1, 1, 3)

        grid.addWidget(QLabel(tr("console.frame")), 3, 0)
        self._preview = QLineEdit()
        self._preview.setReadOnly(True)
        self._preview.setFont(QFont("Consolas", 10))
        grid.addWidget(self._preview, 3, 1, 1, 2)
        self._send_btn = QPushButton(tr("console.send"))
        self._send_btn.clicked.connect(self._send)
        grid.addWidget(self._send_btn, 3, 3)
        layout.addWidget(request)

        quick = QHBoxLayout()
        quick.addWidget(QLabel(tr("console.quick")))
        self._quick_buttons = []
        for name in QUICK_READS:
            reg = BY_NAME[name]
            button = QPushButton(name.replace("_", " ").title())
            button.setToolTip(f"0x{reg.address:04X} ({reg.index})")
            button.clicked.connect(lambda _=False, r=reg: self._quick_read(r.address, r.size))
            quick.addWidget(button)
            self._quick_buttons.append(button)
        quick.addStretch()
        layout.addLayout(quick)

        self._log = QPlainTextEdit()
        self._log.setReadOnly(True)
        self._log.setFont(QFont("Consolas", 9))
        self._log.setMaximumBlockCount(5000)
        layout.addWidget(self._log)

        footer = QHBoxLayout()
        self._stats = QLabel()
        footer.addWidget(self._stats)
        footer.addStretch()
        for key, slot in (
            ("console.clear", self._clear),
            ("console.save_log", self._save_log),
            ("console.reset_stats", self._reset_stats),
        ):
            button = QPushButton(tr(key))
            button.clicked.connect(slot)
            footer.addWidget(button)
        layout.addLayout(footer)

        for signal in (
            self._function.currentIndexChanged,
            self._slave.valueChanged,
            self._count.valueChanged,
            self._address.textChanged,
            self._values.textChanged,
        ):
            signal.connect(self._update_preview)
        self._c.axis_changed.connect(self._follow_axis)
        self._c.connected_changed.connect(self._sync)
        self._follow_axis(self._c.current_axis)
        self._update_preview()
        self._update_stats()
        self._sync()

    # ------------------------------------------------------------ request

    def _follow_axis(self, axis: AxisName) -> None:
        self._slave.setValue(self._c.axis_config(axis).slave_id)

    def _sync(self, *_args: object) -> None:
        for button in [self._send_btn, *self._quick_buttons]:
            button.setEnabled(self._c.is_connected)

    def _fields(self) -> tuple:
        fc = int(self._function.currentData())
        address = int(self._address.text().strip().lower().removeprefix("0x") or "0", 16)
        is_read = fc in (FunctionCode.READ_HOLDING_REGISTERS, FunctionCode.READ_INPUT_REGISTERS)
        values = [] if is_read else parse_values(self._values.text())
        return fc, self._slave.value(), address, self._count.value(), values

    def _update_preview(self, *_args: object) -> None:
        fc = int(self._function.currentData())
        is_read = fc in (FunctionCode.READ_HOLDING_REGISTERS, FunctionCode.READ_INPUT_REGISTERS)
        self._count.setEnabled(is_read)
        self._values.setEnabled(not is_read)
        try:
            self._preview.setText(build_request(*self._fields()).hex(" ").upper())
            self._preview.setStyleSheet("")
        except ValueError as e:
            self._preview.setText(str(e))
            self._preview.setStyleSheet("color: #c62828;")

    def _quick_read(self, address: int, size: int) -> None:
        self._function.setCurrentIndex(0)
        self._address.setText(f"{address:04X}")
        self._count.setValue(size)
        self._send()

    def _send(self) -> None:
        try:
            fc, slave, address, count, values = self._fields()
            frame = build_request(fc, slave, address, count, values)
        except ValueError as e:
            QMessageBox.warning(self, tr("app.warning"), str(e))
            return

        def request(client: ModbusClient) -> object:
            if fc == FunctionCode.READ_HOLDING_REGISTERS:
                return client.read_holding_registers(slave, address, count)
            if fc == FunctionCode.READ_INPUT_REGISTERS:
                return client.read_input_registers(slave, address, count)
            if fc == FunctionCode.WRITE_SINGLE_REGISTER:
                client.write_single_register(slave, address, values[0])
            else:
                client.write_multiple_registers(slave, address, values)
            return None

        self._tx += 1
        self._append(f"TX  {frame.hex(' ').upper()}")
        self._update_stats()
        self._c.modbus(
            request,
            on_done=lambda result: self._on_response(address, result),
            on_error=self._on_error,
        )

    def _on_response(self, address: int, result: object) -> None:
        self._rx += 1
        if isinstance(result, list):
            for offset, value in enumerate(result):
                signed = value - 0x10000 if value & 0x8000 else value
                self._append(f"RX  0x{address + offset:04X} = 0x{value:04X}  ({value}, {signed})")
            if len(result) == 2:
                combined = (result[0] << 16) | result[1]
                self._append(f"    32-bit (high word first) = {combined} (0x{combined:08X})")
        else:
            self._append(f"RX  {tr('console.write_ok')}")
        self._update_stats()

    def _on_error(self, error: Exception) -> None:
        self._errors += 1
        self._append(f"ERR {error}")
        self._update_stats()

    # ------------------------------------------------------------ log

    def _append(self, text: str) -> None:
        self._log.appendPlainText(f"{time.strftime('%H:%M:%S')}  {text}")

    def _clear(self) -> None:
        self._log.clear()

    def _save_log(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, tr("console.save_log"), "modbus_log.txt", "Text (*.txt)"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self._log.toPlainText())

    def _reset_stats(self) -> None:
        self._tx = self._rx = self._errors = 0
        self._update_stats()

    def _update_stats(self) -> None:
        rate = f"{100 * self._rx / self._tx:.0f}%" if self._tx else "--"
        self._stats.setText(
            tr("console.stats", tx=self._tx, rx=self._rx, err=self._errors, rate=rate)
        )
