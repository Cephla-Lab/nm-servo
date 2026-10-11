"""
Modbus Debug Panel Component

Provides Modbus RTU communication debugging functionality.
"""

import logging
from datetime import datetime
from typing import List, Optional

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from servo_service import ServoService
from servo_service.modbus_rtu.crc import append_crc

from ..i18n import tr

logger = logging.getLogger(__name__)


# Common register presets (name_key is used for translation)
QUICK_REGISTERS = [
    {"name_key": "reg.status_word", "addr": 0x0381, "size": 1, "desc": "Status Word"},
    {"name_key": "reg.control_word", "addr": 0x0380, "size": 1, "desc": "Control Word"},
    {"name_key": "reg.position", "addr": 0x03C8, "size": 2, "desc": "Position Actual"},
    {"name_key": "reg.velocity", "addr": 0x03D5, "size": 2, "desc": "Velocity Actual"},
    {"name_key": "reg.error_code", "addr": 0x0382, "size": 1, "desc": "Error Code"},
    {"name_key": "reg.mode", "addr": 0x03C3, "size": 1, "desc": "Operation Mode"},
]

# Function code definitions (key is used for translation)
FUNCTION_CODES = [
    (0x03, "fc.read_holding"),
    (0x04, "fc.read_input"),
    (0x06, "fc.write_single"),
    (0x10, "fc.write_multi"),
]


class ModbusDebugPanel(QGroupBox):
    """
    Modbus debug panel

    Provides register read/write, communication log, statistics, and other functions.
    """

    # Signals - request to pause/resume the status timer
    request_pause_timer = pyqtSignal()
    request_resume_timer = pyqtSignal()

    def __init__(
        self,
        service: ServoService,
        parent: Optional[QWidget] = None,
    ) -> None:
        """
        Initialize Modbus debug panel

        Args:
            service: Servo service instance
            parent: Parent widget
        """
        super().__init__(tr("modbus.title"), parent)
        self._service = service

        # Statistics counters
        self._tx_count = 0
        self._rx_count = 0
        self._err_count = 0

        self._init_ui()

    def _init_ui(self) -> None:
        """Initialize interface"""
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # Quick access section
        layout.addWidget(self._create_quick_access_section())

        # Separator line
        layout.addWidget(self._create_separator())

        # Manual send section
        layout.addWidget(self._create_manual_send_section())

        # Separator line
        layout.addWidget(self._create_separator())

        # Communication log section
        layout.addWidget(self._create_log_section())

        # Statistics section
        layout.addWidget(self._create_stats_section())

    def _create_separator(self) -> QFrame:
        """Create separator line"""
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        return line

    def _create_quick_access_section(self) -> QWidget:
        """Create quick access section"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Title
        self._quick_title = QLabel(tr("modbus.quick_access"))
        self._quick_title.setStyleSheet("font-weight: bold;")
        layout.addWidget(self._quick_title)

        # Slave and address input row
        input_layout = QHBoxLayout()

        # Slave address
        self._slave_label = QLabel(tr("modbus.slave"))
        input_layout.addWidget(self._slave_label)
        self._slave_spin = QSpinBox()
        self._slave_spin.setRange(1, 247)
        self._slave_spin.setValue(3)  # Z axis by default
        self._slave_spin.setFixedWidth(60)
        input_layout.addWidget(self._slave_spin)

        input_layout.addSpacing(10)

        # Register address
        self._addr_label = QLabel(tr("modbus.address"))
        input_layout.addWidget(self._addr_label)
        self._addr_edit = QLineEdit()
        self._addr_edit.setPlaceholderText("0x0381")
        self._addr_edit.setFixedWidth(80)
        self._addr_edit.setText("0x0381")
        input_layout.addWidget(self._addr_edit)

        # Count
        self._count_label = QLabel(tr("modbus.count"))
        input_layout.addWidget(self._count_label)
        self._count_spin = QSpinBox()
        self._count_spin.setRange(1, 125)
        self._count_spin.setValue(1)
        self._count_spin.setFixedWidth(50)
        input_layout.addWidget(self._count_spin)

        # Read button
        self._read_btn = QPushButton(tr("modbus.read"))
        self._read_btn.clicked.connect(self._quick_read)
        self._read_btn.setFixedWidth(60)
        input_layout.addWidget(self._read_btn)

        input_layout.addStretch()
        layout.addLayout(input_layout)

        # Common register button row
        self._quick_reg_btns = []
        btn_layout = QHBoxLayout()
        for reg in QUICK_REGISTERS:
            btn = QPushButton(tr(reg["name_key"]))
            btn.setToolTip(f'{reg["desc"]} (0x{reg["addr"]:04X})')
            btn.clicked.connect(lambda checked, r=reg: self._quick_reg_click(r))
            btn.setFixedWidth(60)
            btn_layout.addWidget(btn)
            self._quick_reg_btns.append((btn, reg["name_key"]))
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        # Brake control row
        brake_layout = QHBoxLayout()
        self._brake_label = QLabel(tr("modbus.brake_control"))
        brake_layout.addWidget(self._brake_label)

        self._brake_toggle_btn = QPushButton(tr("modbus.brake_toggle"))
        self._brake_toggle_btn.setToolTip("DO1: Toggle brake state")
        self._brake_toggle_btn.clicked.connect(self._toggle_brake)
        self._brake_toggle_btn.setFixedWidth(80)
        brake_layout.addWidget(self._brake_toggle_btn)

        self._brake_status_label = QLabel("--")
        self._brake_status_label.setMinimumWidth(80)
        brake_layout.addWidget(self._brake_status_label)

        brake_layout.addStretch()
        layout.addLayout(brake_layout)

        return widget

    def _create_manual_send_section(self) -> QWidget:
        """Create manual send section"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Title
        self._manual_title = QLabel(tr("modbus.manual_send"))
        self._manual_title.setStyleSheet("font-weight: bold;")
        layout.addWidget(self._manual_title)

        # Function code row
        fc_layout = QHBoxLayout()
        self._fc_label = QLabel(tr("modbus.function_code"))
        fc_layout.addWidget(self._fc_label)
        self._fc_combo = QComboBox()
        for code, name_key in FUNCTION_CODES:
            self._fc_combo.addItem(tr(name_key), code)
        self._fc_combo.currentIndexChanged.connect(self._update_preview)
        self._fc_combo.setFixedWidth(180)
        fc_layout.addWidget(self._fc_combo)
        fc_layout.addStretch()
        layout.addLayout(fc_layout)

        # Address and data row
        data_layout = QHBoxLayout()
        self._start_addr_label = QLabel(tr("modbus.start_addr"))
        data_layout.addWidget(self._start_addr_label)
        self._manual_addr_edit = QLineEdit()
        self._manual_addr_edit.setPlaceholderText("0x0380")
        self._manual_addr_edit.setText("0x0380")
        self._manual_addr_edit.setFixedWidth(80)
        self._manual_addr_edit.textChanged.connect(self._update_preview)
        data_layout.addWidget(self._manual_addr_edit)

        data_layout.addSpacing(10)

        # Count/data
        self._data_label = QLabel(tr("modbus.count"))
        data_layout.addWidget(self._data_label)
        self._manual_data_edit = QLineEdit()
        self._manual_data_edit.setPlaceholderText("1")
        self._manual_data_edit.setText("1")
        self._manual_data_edit.setFixedWidth(100)
        self._manual_data_edit.textChanged.connect(self._update_preview)
        data_layout.addWidget(self._manual_data_edit)

        data_layout.addStretch()
        layout.addLayout(data_layout)

        # Frame preview
        preview_layout = QHBoxLayout()
        self._frame_preview_label = QLabel(tr("modbus.frame_preview"))
        preview_layout.addWidget(self._frame_preview_label)
        self._preview_label = QLabel("")
        self._preview_label.setStyleSheet(
            "font-family: monospace; background-color: #f0f0f0; padding: 4px;"
        )
        preview_layout.addWidget(self._preview_label, 1)
        layout.addLayout(preview_layout)

        # Send button
        btn_layout = QHBoxLayout()
        self._send_btn = QPushButton(tr("modbus.send"))
        self._send_btn.clicked.connect(self._manual_send)
        self._send_btn.setProperty("class", "success")
        self._send_btn.setFixedWidth(80)
        btn_layout.addWidget(self._send_btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        # Initial preview
        self._update_preview()

        return widget

    def _create_log_section(self) -> QWidget:
        """Create communication log section"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Title row
        title_layout = QHBoxLayout()
        self._log_title = QLabel(tr("modbus.comm_log"))
        self._log_title.setStyleSheet("font-weight: bold;")
        title_layout.addWidget(self._log_title)
        title_layout.addStretch()

        # Clear button
        self._clear_btn = QPushButton(tr("modbus.clear"))
        self._clear_btn.clicked.connect(self._clear_log)
        self._clear_btn.setFixedWidth(50)
        title_layout.addWidget(self._clear_btn)

        # Export button
        self._export_btn = QPushButton(tr("modbus.export"))
        self._export_btn.clicked.connect(self._export_log)
        self._export_btn.setFixedWidth(50)
        title_layout.addWidget(self._export_btn)

        layout.addLayout(title_layout)

        # Log text box
        self._log_text = QTextEdit()
        self._log_text.setReadOnly(True)
        self._log_text.setFont(QFont("Consolas", 9))
        self._log_text.setMinimumHeight(150)
        self._log_text.setMaximumHeight(250)
        layout.addWidget(self._log_text)

        return widget

    def _create_stats_section(self) -> QWidget:
        """Create statistics section"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)

        self._stats_label = QLabel(tr("modbus.stats", tx=0, rx=0, err=0, rate="--"))
        self._stats_label.setStyleSheet("color: #666;")
        layout.addWidget(self._stats_label)

        layout.addStretch()

        # Reset button
        self._reset_btn = QPushButton(tr("modbus.reset_stats"))
        self._reset_btn.clicked.connect(self._reset_stats)
        self._reset_btn.setFixedWidth(70)
        layout.addWidget(self._reset_btn)

        return widget

    # ==================== Event Handling ====================

    def _toggle_brake(self) -> None:
        """Toggle brake state"""
        if not self._service.is_connected:
            self._log_error(tr("modbus.not_connected"))
            return

        self.request_pause_timer.emit()

        try:
            slave_id = self._slave_spin.value()
            client = self._service.get_modbus_client()

            # Read current DO1 state
            do_state = client.read_register(slave_id, 0x01E3)  # DO physical state
            do1_high = bool(do_state & 0x01)

            # Read DO1 configuration
            do1_func = client.read_register(slave_id, 0x00F8)
            do1_logic = client.read_register(slave_id, 0x00F9)

            self._log_info(
                f"DO1: function={do1_func}, logic={do1_logic}, "
                f"state={'High' if do1_high else 'Low'}"
            )

            # If in automatic mode (function=5), switch to manual mode
            if do1_func == 5:
                client.write_register(slave_id, 0x00F8, 1)  # function=general output
                client.write_register(slave_id, 0x00F9, 1)  # logic=active high
                self._log_info("DO1 switched from automatic mode to manual mode")

            # Toggle DO1 output
            new_state = 0 if do1_high else 1
            client.write_register(slave_id, 0x0374, new_state)

            # Update status display
            if do1_logic == 1:  # active high releases
                brake_status = "Released" if new_state else "Locked"
            else:  # active low releases
                brake_status = "Locked" if new_state else "Released"

            self._brake_status_label.setText(f"Brake: {brake_status}")
            self._brake_status_label.setStyleSheet(
                "color: #5cb85c;" if brake_status == "Released" else "color: #d9534f;"
            )
            self._log_info(f"Brake {brake_status} (DO1={'High' if new_state else 'Low'})")

        except Exception as e:
            self._log_error(f"Failed to toggle brake: {e}")
        finally:
            self.request_resume_timer.emit()

    def _quick_reg_click(self, reg: dict) -> None:
        """Quick register button clicked"""
        self._addr_edit.setText(f"0x{reg['addr']:04X}")
        self._count_spin.setValue(reg["size"])
        self._quick_read()

    def _quick_read(self) -> None:
        """Quick read"""
        try:
            addr = self._parse_address(self._addr_edit.text())
            count = self._count_spin.value()
            slave_id = self._slave_spin.value()

            self._read_registers(slave_id, addr, count)
        except ValueError as e:
            self._log_error(str(e))

    def _manual_send(self) -> None:
        """Manual send"""
        try:
            fc = self._fc_combo.currentData()
            addr = self._parse_address(self._manual_addr_edit.text())
            slave_id = self._slave_spin.value()
            data_text = self._manual_data_edit.text().strip()

            if fc == 0x03 or fc == 0x04:
                # Read operation
                count = int(data_text) if data_text else 1
                self._read_registers(slave_id, addr, count, fc == 0x04)
            elif fc == 0x06:
                # Write single register
                value = self._parse_value(data_text)
                self._write_single_register(slave_id, addr, value)
            elif fc == 0x10:
                # Write multiple registers
                values = self._parse_values(data_text)
                self._write_multiple_registers(slave_id, addr, values)
        except ValueError as e:
            self._log_error(str(e))
        except Exception as e:
            self._log_error(f"{tr('modbus.send_failed')} {e}")

    def _update_preview(self) -> None:
        """Update frame preview"""
        try:
            fc = self._fc_combo.currentData()
            addr = self._parse_address(self._manual_addr_edit.text())
            slave_id = self._slave_spin.value()
            data_text = self._manual_data_edit.text().strip()

            # Update data label
            if fc == 0x03 or fc == 0x04:
                self._data_label.setText(tr("modbus.count"))
            elif fc == 0x06:
                self._data_label.setText(tr("modbus.data"))
            else:
                self._data_label.setText(tr("modbus.data"))

            # Build frame
            frame = self._build_frame(fc, slave_id, addr, data_text)
            if frame:
                frame_with_crc = append_crc(frame)
                hex_str = " ".join(f"{b:02X}" for b in frame_with_crc)
                self._preview_label.setText(hex_str)
            else:
                self._preview_label.setText("--")
        except Exception:
            self._preview_label.setText("--")

    def _clear_log(self) -> None:
        """Clear log"""
        self._log_text.clear()

    def _export_log(self) -> None:
        """Export log"""
        filename, _ = QFileDialog.getSaveFileName(
            self,
            tr("modbus.export_title"),
            f"modbus_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
            "Text Files (*.txt);;All Files (*)",
        )
        if filename:
            try:
                with open(filename, "w", encoding="utf-8") as f:
                    f.write(self._log_text.toPlainText())
                self._log_info(f"{tr('modbus.exported')} {filename}")
            except Exception as e:
                self._log_error(f"{tr('modbus.export_failed')} {e}")

    def _reset_stats(self) -> None:
        """Reset statistics"""
        self._tx_count = 0
        self._rx_count = 0
        self._err_count = 0
        self._update_stats()

    # ==================== Modbus Operations ====================

    def _read_registers(
        self, slave_id: int, addr: int, count: int, input_reg: bool = False
    ) -> None:
        """Read registers"""
        client = self._service.get_modbus_client()
        if client is None:
            self._log_error(tr("modbus.not_connected"))
            return

        # Pause the status timer
        self.request_pause_timer.emit()

        try:
            # Build and log the request frame
            fc = 0x04 if input_reg else 0x03
            frame = bytes(
                [slave_id, fc, (addr >> 8) & 0xFF, addr & 0xFF, (count >> 8) & 0xFF, count & 0xFF]
            )
            frame_with_crc = append_crc(frame)
            reg_type = tr("modbus.read_input") if input_reg else tr("modbus.read_holding")
            self._log_tx(
                frame_with_crc, f"{reg_type} 0x{addr:04X}, {tr('modbus.count').rstrip(':')}:{count}"
            )

            # Execute read
            if count == 1:
                value = client.read_register(slave_id, addr)
                values = [value]
            else:
                if input_reg:
                    values = client.read_input_registers(slave_id, addr, count)
                else:
                    values = client.read_holding_registers(slave_id, addr, count)

            # Log the response
            self._log_rx_values(values, addr)
            self._rx_count += 1

        except Exception as e:
            self._log_error(f"{tr('modbus.read_failed')} {e}")
            self._err_count += 1
        finally:
            self.request_resume_timer.emit()
            self._update_stats()

    def _write_single_register(self, slave_id: int, addr: int, value: int) -> None:
        """Write single register"""
        client = self._service.get_modbus_client()
        if client is None:
            self._log_error(tr("modbus.not_connected"))
            return

        self.request_pause_timer.emit()

        try:
            # Build and log the request frame
            frame = bytes(
                [slave_id, 0x06, (addr >> 8) & 0xFF, addr & 0xFF, (value >> 8) & 0xFF, value & 0xFF]
            )
            frame_with_crc = append_crc(frame)
            self._log_tx(
                frame_with_crc, f"{tr('modbus.write_single')} 0x{addr:04X} = 0x{value:04X}"
            )

            # Execute write
            client.write_register(slave_id, addr, value)

            self._log_rx_success(tr("modbus.write_success"))
            self._rx_count += 1

        except Exception as e:
            self._log_error(f"{tr('modbus.write_failed')} {e}")
            self._err_count += 1
        finally:
            self.request_resume_timer.emit()
            self._update_stats()

    def _write_multiple_registers(self, slave_id: int, addr: int, values: List[int]) -> None:
        """Write multiple registers"""
        client = self._service.get_modbus_client()
        if client is None:
            self._log_error(tr("modbus.not_connected"))
            return

        self.request_pause_timer.emit()

        try:
            # Log the request
            values_hex = " ".join(f"0x{v:04X}" for v in values)
            self._log_tx(
                bytes([slave_id, 0x10]),
                f"{tr('fc.write_multi')} 0x{addr:04X}, "
                f"{tr('modbus.count').rstrip(':')}:{len(values)}, "
                f"{tr('modbus.data').rstrip(':')}: [{values_hex}]",
            )

            # Execute write
            client.write_multiple_registers(slave_id, addr, values)

            self._log_rx_success(tr("modbus.write_multi_success", count=len(values)))
            self._rx_count += 1

        except Exception as e:
            self._log_error(f"{tr('modbus.write_failed')} {e}")
            self._err_count += 1
        finally:
            self.request_resume_timer.emit()
            self._update_stats()

    # ==================== Helper Methods ====================

    def _parse_address(self, text: str) -> int:
        """Parse address"""
        text = text.strip().lower()
        if not text:
            raise ValueError(tr("modbus.addr_empty"))

        if text.startswith("0x"):
            return int(text, 16)
        elif text.endswith("h"):
            return int(text[:-1], 16)
        else:
            # Try hexadecimal
            try:
                return int(text, 16)
            except ValueError:
                return int(text)

    def _parse_value(self, text: str) -> int:
        """Parse a single value"""
        text = text.strip().lower()
        if not text:
            return 0

        if text.startswith("0x"):
            return int(text, 16)
        elif text.endswith("h"):
            return int(text[:-1], 16)
        else:
            try:
                return int(text, 16)
            except ValueError:
                return int(text)

    def _parse_values(self, text: str) -> List[int]:
        """Parse multiple values (space- or comma-separated)"""
        text = text.strip()
        if not text:
            raise ValueError(tr("modbus.data_empty"))

        # Support space or comma separation
        parts = text.replace(",", " ").split()
        return [self._parse_value(p) for p in parts]

    def _build_frame(self, fc: int, slave_id: int, addr: int, data_text: str) -> Optional[bytes]:
        """Build request frame (without CRC)"""
        try:
            if fc == 0x03 or fc == 0x04:
                count = int(data_text) if data_text else 1
                return bytes(
                    [
                        slave_id,
                        fc,
                        (addr >> 8) & 0xFF,
                        addr & 0xFF,
                        (count >> 8) & 0xFF,
                        count & 0xFF,
                    ]
                )
            elif fc == 0x06:
                value = self._parse_value(data_text)
                return bytes(
                    [
                        slave_id,
                        fc,
                        (addr >> 8) & 0xFF,
                        addr & 0xFF,
                        (value >> 8) & 0xFF,
                        value & 0xFF,
                    ]
                )
            elif fc == 0x10:
                values = self._parse_values(data_text)
                count = len(values)
                byte_count = count * 2
                frame = bytes(
                    [
                        slave_id,
                        fc,
                        (addr >> 8) & 0xFF,
                        addr & 0xFF,
                        (count >> 8) & 0xFF,
                        count & 0xFF,
                        byte_count,
                    ]
                )
                for v in values:
                    frame += bytes([(v >> 8) & 0xFF, v & 0xFF])
                return frame
        except Exception:
            pass
        return None

    # ==================== Log Methods ====================

    def _log_tx(self, frame: bytes, description: str) -> None:
        """Log a transmitted frame"""
        self._tx_count += 1
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        hex_str = " ".join(f"{b:02X}" for b in frame)

        self._log_text.setTextColor(QColor("#4a90d9"))  # Blue
        self._log_text.append(f"[{timestamp}] TX {hex_str}")
        self._log_text.setTextColor(QColor("#666"))
        self._log_text.append(f"           → {description}")

    def _log_rx_values(self, values: List[int], addr: int) -> None:
        """Log received values"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]

        # Format values
        if len(values) == 1:
            val = values[0]
            value_str = f"0x{val:04X} ({val})"
        elif len(values) == 2:
            # 32-bit value
            val32 = (values[0] << 16) | values[1]
            # Check whether it is a signed number
            if val32 & 0x80000000:
                val32_signed = val32 - 0x100000000
                value_str = f"0x{val32 & 0xFFFFFFFF:08X} ({val32_signed})"
            else:
                value_str = f"0x{val32:08X} ({val32})"
        else:
            values_hex = " ".join(f"{v:04X}" for v in values)
            value_str = f"[{values_hex}]"

        self._log_text.setTextColor(QColor("#5cb85c"))  # Green
        self._log_text.append(f"[{timestamp}] RX {tr('modbus.success')}")
        self._log_text.setTextColor(QColor("#666"))
        self._log_text.append(f"           ← {tr('modbus.rx_data')} {value_str}")

    def _log_rx_success(self, message: str) -> None:
        """Log a successful response"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self._log_text.setTextColor(QColor("#5cb85c"))  # Green
        self._log_text.append(f"[{timestamp}] RX {message}")

    def _log_error(self, message: str) -> None:
        """Log an error"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self._log_text.setTextColor(QColor("#d9534f"))  # Red
        self._log_text.append(f"[{timestamp}] ERR {message}")

    def _log_info(self, message: str) -> None:
        """Log information"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self._log_text.setTextColor(QColor("#666"))
        self._log_text.append(f"[{timestamp}] {message}")

    def _update_stats(self) -> None:
        """Update statistics"""
        total = self._tx_count
        if total > 0:
            success_rate = (self._rx_count / total) * 100
            rate_str = f"{success_rate:.1f}%"
        else:
            rate_str = "--"

        self._stats_label.setText(
            tr(
                "modbus.stats",
                tx=self._tx_count,
                rx=self._rx_count,
                err=self._err_count,
                rate=rate_str,
            )
        )

    def refresh_texts(self) -> None:
        """Refresh interface text"""
        self.setTitle(tr("modbus.title"))

        # Quick access section
        self._quick_title.setText(tr("modbus.quick_access"))
        self._slave_label.setText(tr("modbus.slave"))
        self._addr_label.setText(tr("modbus.address"))
        self._count_label.setText(tr("modbus.count"))
        self._read_btn.setText(tr("modbus.read"))

        # Update quick register buttons
        for btn, name_key in self._quick_reg_btns:
            btn.setText(tr(name_key))

        # Brake control
        self._brake_label.setText(tr("modbus.brake_control"))
        self._brake_toggle_btn.setText(tr("modbus.brake_toggle"))

        # Manual send section
        self._manual_title.setText(tr("modbus.manual_send"))
        self._fc_label.setText(tr("modbus.function_code"))
        self._start_addr_label.setText(tr("modbus.start_addr"))
        self._frame_preview_label.setText(tr("modbus.frame_preview"))
        self._send_btn.setText(tr("modbus.send"))

        # Update function code dropdown
        current_fc = self._fc_combo.currentData()
        self._fc_combo.clear()
        for code, name_key in FUNCTION_CODES:
            self._fc_combo.addItem(tr(name_key), code)
        # Restore the selected item
        for i in range(self._fc_combo.count()):
            if self._fc_combo.itemData(i) == current_fc:
                self._fc_combo.setCurrentIndex(i)
                break

        # Communication log section
        self._log_title.setText(tr("modbus.comm_log"))
        self._clear_btn.setText(tr("modbus.clear"))
        self._export_btn.setText(tr("modbus.export"))

        # Statistics section
        self._reset_btn.setText(tr("modbus.reset_stats"))
        self._update_stats()

        # Update data label
        self._update_preview()

    def update_slave_id(self, slave_id: int) -> None:
        """
        Update the slave address

        Args:
            slave_id: Slave address
        """
        self._slave_spin.setValue(slave_id)
        self._brake_status_label.setText("--")  # Reset brake status display
