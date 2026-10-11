"""
Status Monitoring Panel Component

Displays real-time motor status information.
"""

import logging
from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from servo_service import DriveState, ServoService
from ..i18n import tr, get_language, Language

logger = logging.getLogger(__name__)

# Fault code definitions (English)
ERROR_CODES = {
    # Current / overload
    0x2300: ("Motor overcurrent", "Motor overcurrent"),
    0x2311: ("Motor overload", "Motor overload"),
    0x2312: ("Motor stalling", "Motor stalling"),
    # Voltage
    0x3210: ("Power overvoltage", "Power overvoltage"),
    0x3220: ("Power undervoltage", "Power undervoltage"),
    # Temperature
    0x4210: ("Over temperature", "Over temperature"),
    0x4220: ("Low temperature", "Low temperature"),
    # Parameters
    0x6320: ("Parameter setting error", "Parameter setting error"),
    # Encoder
    0x7301: ("Encoder battery low voltage", "Encoder battery low voltage"),
    0x7302: ("Encoder battery warning", "Encoder battery warning"),
    0x7303: ("Encoder communication failure", "Encoder communication failure"),
    0x7304: ("Encoder multi-turn not calibrated", "Encoder multi-turn not calibrated"),
    0x7309: ("Encoder internal fault", "Encoder internal fault"),
    0x7310: ("Overspeed", "Overspeed"),
    # Communication
    0x7501: ("Communication watchdog timeout", "Communication watchdog timeout"),
    # Motion
    0x8610: ("Homing timeout", "Homing timeout"),
    0x8611: ("Following error", "Following error"),
    0x8613: ("Software position limit", "Software position limit"),
    0x8614: ("Limit switch triggered", "Limit switch triggered"),
    # STO
    0xFF05: ("STO_1 failed to close", "STO_1 failed to close"),
    0xFF06: ("STO_1 failed to enable", "STO_1 failed to enable"),
    0xFF07: ("STO_2 failed to close", "STO_2 failed to close"),
    0xFF08: ("STO_2 failed to enable", "STO_2 failed to enable"),
    0xFF09: ("STO input abnormal", "STO input abnormal"),
    0xFF0A: ("STO enabled state", "STO enabled state"),
}


def get_error_description(error_code: int) -> str:
    """Get fault code description"""
    if error_code == 0:
        return ""

    # Try exact match
    if error_code in ERROR_CODES:
        zh, en = ERROR_CODES[error_code]
        return zh if get_language() == Language.CHINESE else en

    # Try matching the low 16 bits (some error codes have extra info in the high bits)
    low_code = error_code & 0xFFFF
    if low_code in ERROR_CODES:
        zh, en = ERROR_CODES[low_code]
        return zh if get_language() == Language.CHINESE else en

    # Unknown fault code
    return "Unknown fault" if get_language() == Language.CHINESE else "Unknown fault"


class StatusPanel(QGroupBox):
    """
    Status monitoring panel

    Displays motor position, velocity, status, and other information.
    """

    def __init__(
        self,
        service: ServoService,
        parent: Optional[QWidget] = None,
    ) -> None:
        """
        Initialize status panel

        Args:
            service: Servo service instance
            parent: Parent widget
        """
        super().__init__(tr("status_panel.title"), parent)
        self._service = service
        self._init_ui()

    def _init_ui(self) -> None:
        """Initialize interface"""
        layout = QVBoxLayout(self)

        # Position and velocity display
        pos_vel_layout = QGridLayout()

        # Position
        self._pos_title = QLabel(tr("status_panel.position"))
        pos_vel_layout.addWidget(self._pos_title, 0, 0)
        self._position_label = QLabel("0.000")
        self._position_label.setProperty("class", "value")
        self._position_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        pos_vel_layout.addWidget(self._position_label, 0, 1)
        pos_vel_layout.addWidget(QLabel("mm"), 0, 2)

        # Velocity
        self._vel_title = QLabel(tr("status_panel.velocity"))
        pos_vel_layout.addWidget(self._vel_title, 1, 0)
        self._velocity_label = QLabel("0.00")
        self._velocity_label.setProperty("class", "value")
        self._velocity_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        pos_vel_layout.addWidget(self._velocity_label, 1, 1)
        pos_vel_layout.addWidget(QLabel("mm/s"), 1, 2)

        # Torque (optional display)
        self._torque_title = QLabel(tr("status_panel.torque"))
        pos_vel_layout.addWidget(self._torque_title, 2, 0)
        self._torque_label = QLabel("0.0")
        self._torque_label.setProperty("class", "value")
        self._torque_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        pos_vel_layout.addWidget(self._torque_label, 2, 1)
        pos_vel_layout.addWidget(QLabel("%"), 2, 2)

        layout.addLayout(pos_vel_layout)

        # Separator line
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        layout.addWidget(line)

        # Status information
        self._status_form = QFormLayout()
        self._status_form.setSpacing(8)

        # Label styles
        title_style = "font-size: 13px; color: #aaa;"
        value_style = "font-size: 13px; font-weight: bold; color: #fff;"

        # Drive state
        self._state_label = QLabel(tr("status_panel.unknown"))
        self._state_label.setStyleSheet(value_style)
        self._state_title = QLabel(tr("status_panel.drive_state"))
        self._state_title.setStyleSheet(title_style)
        self._status_form.addRow(self._state_title, self._state_label)

        # Operation mode
        self._mode_label = QLabel("--")
        self._mode_label.setStyleSheet(value_style)
        self._mode_title = QLabel(tr("status_panel.op_mode"))
        self._mode_title.setStyleSheet(title_style)
        self._status_form.addRow(self._mode_title, self._mode_label)

        # Error code
        self._error_label = QLabel(tr("status_panel.none"))
        self._error_label.setStyleSheet(value_style)
        self._error_title = QLabel(tr("status_panel.error_code"))
        self._error_title.setStyleSheet(title_style)
        self._status_form.addRow(self._error_title, self._error_label)

        # Status word
        self._status_word_label = QLabel("0x0000")
        self._status_word_label.setStyleSheet("font-size: 13px; color: #4fc3f7; font-family: monospace;")
        self._status_word_title = QLabel(tr("status_panel.status_word"))
        self._status_word_title.setStyleSheet(title_style)
        self._status_form.addRow(self._status_word_title, self._status_word_label)

        layout.addLayout(self._status_form)

        # Status indicators
        indicator_layout = QHBoxLayout()

        self._enabled_indicator = StatusIndicator(tr("status_panel.enabled"))
        indicator_layout.addWidget(self._enabled_indicator)

        self._fault_indicator = StatusIndicator(tr("status_panel.fault"))
        indicator_layout.addWidget(self._fault_indicator)

        self._homed_indicator = StatusIndicator(tr("status_panel.homed"))
        indicator_layout.addWidget(self._homed_indicator)

        self._target_indicator = StatusIndicator(tr("status_panel.target"))
        indicator_layout.addWidget(self._target_indicator)

        layout.addLayout(indicator_layout)

        # Clear fault button
        fault_btn_layout = QHBoxLayout()
        self._clear_fault_btn = QPushButton(tr("status_panel.clear_fault"))
        self._clear_fault_btn.setProperty("class", "warning")
        self._clear_fault_btn.setToolTip(tr("status_panel.clear_fault_tip"))
        self._clear_fault_btn.clicked.connect(self._on_clear_fault)
        fault_btn_layout.addWidget(self._clear_fault_btn)
        fault_btn_layout.addStretch()
        layout.addLayout(fault_btn_layout)

        # Stroke progress bar
        stroke_layout = QVBoxLayout()
        self._stroke_title = QLabel(tr("status_panel.stroke_pos"))
        stroke_layout.addWidget(self._stroke_title)
        self._stroke_bar = QProgressBar()
        self._stroke_bar.setMinimum(0)
        self._stroke_bar.setMaximum(100)
        self._stroke_bar.setValue(0)
        self._stroke_bar.setTextVisible(True)
        self._stroke_bar.setFormat("%v%")
        stroke_layout.addWidget(self._stroke_bar)

        layout.addLayout(stroke_layout)

    def update_status(self) -> None:
        """Update status display"""
        try:
            status = self._service.get_axis_status()
            config = self._service.get_axis_config()

            # Update position
            self._position_label.setText(f"{status.position_mm:.3f}")

            # Update velocity
            self._velocity_label.setText(f"{status.velocity_mm_s:.2f}")

            # Update torque (needs to be obtained from motor)
            # self._torque_label.setText(f"{status.torque / 10:.1f}")

            # Update state
            self._state_label.setText(status.state.value)
            self._update_state_style(status.state)

            # If state is Unknown, log debug information
            if status.state == DriveState.UNKNOWN:
                state_bits = status.status_word & 0x006F
                logger.warning(
                    f"Drive state parsed as Unknown: "
                    f"status_word=0x{status.status_word:04X}, "
                    f"state_bits=0x{state_bits:04X}"
                )

            # Update operation mode
            mode_names = {
                1: "Profile Position",
                2: "Velocity",
                3: "Profile Velocity",
                4: "Profile Torque",
                6: "Homing",
                7: "Interpolated Position",
                8: "Cyclic Position",
                9: "Cyclic Velocity",
                10: "Cyclic Torque",
            }
            # mode_name = mode_names.get(status.operation_mode, f"Unknown({status.operation_mode})")
            # self._mode_label.setText(mode_name)

            # Update error code
            if status.error_code:
                desc = get_error_description(status.error_code)
                self._error_label.setText(f"0x{status.error_code:04X} - {desc}")
                self._error_label.setStyleSheet("font-size: 13px; font-weight: bold; color: #dc3545;")
                self._error_label.setToolTip(f"Fault code: 0x{status.error_code:04X}\n{desc}")
            else:
                self._error_label.setText(tr("status_panel.none"))
                self._error_label.setStyleSheet("font-size: 13px; font-weight: bold; color: #28a745;")
                self._error_label.setToolTip("")

            # Update status word
            self._status_word_label.setText(f"0x{status.status_word:04X}")
            # Parse status word bits
            bits_info = []
            if status.status_word & 0x0001:
                bits_info.append("Ready")
            if status.status_word & 0x0002:
                bits_info.append("SwitchedOn")
            if status.status_word & 0x0004:
                bits_info.append("OpEnabled")
            if status.status_word & 0x0008:
                bits_info.append("Fault")
            if status.status_word & 0x0010:
                bits_info.append("VoltageOn")
            if status.status_word & 0x0020:
                bits_info.append("QuickStop")
            if status.status_word & 0x0040:
                bits_info.append("SwitchOnDisabled")
            if status.status_word & 0x0080:
                bits_info.append("Warning")
            if status.status_word & 0x0400:
                bits_info.append("TargetReached")
            self._status_word_label.setToolTip(" | ".join(bits_info) if bits_info else "")

            # Update indicators
            self._enabled_indicator.set_active(status.is_enabled)
            self._fault_indicator.set_active(status.is_fault, is_error=True)
            self._homed_indicator.set_active(status.is_homed)
            self._target_indicator.set_active(status.is_target_reached)

            # Update stroke progress bar
            stroke_percent = (
                (status.position_mm - config.stroke_min)
                / (config.stroke_max - config.stroke_min)
                * 100
            )
            stroke_percent = max(0, min(100, stroke_percent))
            self._stroke_bar.setValue(int(stroke_percent))

        except Exception as e:
            logger.debug(f"Failed to update status: {e}")

    def _update_state_style(self, state: DriveState) -> None:
        """Update state text style"""
        base_style = "font-size: 13px; font-weight: bold;"
        if state == DriveState.OPERATION_ENABLED:
            self._state_label.setStyleSheet(f"{base_style} color: #28a745;")  # Green
        elif state == DriveState.FAULT or state == DriveState.FAULT_REACTION_ACTIVE:
            self._state_label.setStyleSheet(f"{base_style} color: #dc3545;")  # Red
        elif state in (DriveState.READY_TO_SWITCH_ON, DriveState.SWITCHED_ON):
            self._state_label.setStyleSheet(f"{base_style} color: #ffc107;")  # Yellow
        elif state == DriveState.UNKNOWN:
            self._state_label.setStyleSheet(f"{base_style} color: #ff9800;")  # Orange
        elif state == DriveState.SWITCH_ON_DISABLED:
            self._state_label.setStyleSheet(f"{base_style} color: #17a2b8;")  # Cyan
        else:
            self._state_label.setStyleSheet(f"{base_style} color: #fff;")

    def _on_clear_fault(self) -> None:
        """Clear fault"""
        if not self._service.is_connected:
            QMessageBox.warning(self, tr("common.warning"), tr("status_panel.not_connected"))
            return

        try:
            motor = self._service.get_motor()
            if motor is None:
                raise RuntimeError("No motor connected")

            # Send fault reset command (rising edge on control word bit7)
            # Write 0 first, then 0x80
            motor.write_control_word(0x0000)
            motor.write_control_word(0x0080)

            logger.info("Fault clear command sent")

            # Update status after a brief delay
            from PyQt5.QtCore import QTimer
            QTimer.singleShot(200, self.update_status)

        except Exception as e:
            QMessageBox.warning(
                self, tr("common.error"),
                f"{tr('status_panel.clear_fault_failed')}: {e}"
            )
            logger.error(f"Failed to clear fault: {e}")

    def refresh_texts(self) -> None:
        """Refresh interface text"""
        self.setTitle(tr("status_panel.title"))
        self._pos_title.setText(tr("status_panel.position"))
        self._vel_title.setText(tr("status_panel.velocity"))
        self._torque_title.setText(tr("status_panel.torque"))
        self._state_title.setText(tr("status_panel.drive_state"))
        self._mode_title.setText(tr("status_panel.op_mode"))
        self._error_title.setText(tr("status_panel.error_code"))
        self._status_word_title.setText(tr("status_panel.status_word"))
        self._stroke_title.setText(tr("status_panel.stroke_pos"))

        # Update indicator labels
        self._enabled_indicator.set_label(tr("status_panel.enabled"))
        self._fault_indicator.set_label(tr("status_panel.fault"))
        self._homed_indicator.set_label(tr("status_panel.homed"))
        self._target_indicator.set_label(tr("status_panel.target"))

        # Update buttons
        self._clear_fault_btn.setText(tr("status_panel.clear_fault"))
        self._clear_fault_btn.setToolTip(tr("status_panel.clear_fault_tip"))


class StatusIndicator(QWidget):
    """Status indicator component"""

    def __init__(self, label: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._is_active = False
        self._is_error = False
        self._init_ui(label)

    def _init_ui(self, label: str) -> None:
        """Initialize interface"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(2)

        # Indicator light
        self._light = QLabel()
        self._light.setFixedSize(20, 20)
        self._light.setAlignment(Qt.AlignCenter)
        self._update_light_style()
        layout.addWidget(self._light, alignment=Qt.AlignCenter)

        # Label
        self._label_widget = QLabel(label)
        self._label_widget.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._label_widget)

    def set_label(self, text: str) -> None:
        """Set label text"""
        self._label_widget.setText(text)

    def set_active(self, active: bool, is_error: bool = False) -> None:
        """Set active state"""
        self._is_active = active
        self._is_error = is_error
        self._update_light_style()

    def _update_light_style(self) -> None:
        """Update indicator light style - industrial style"""
        if self._is_active:
            if self._is_error:
                color = "#dc3545"  # Red (danger)
                glow = "0 0 8px #dc3545"
            else:
                color = "#28a745"  # Green (normal)
                glow = "0 0 8px #28a745"
        else:
            color = "#4a4a4a"  # Dark gray (inactive)
            glow = "none"

        self._light.setStyleSheet(
            f"""
            background-color: {color};
            border-radius: 10px;
            border: 2px solid #ffc107;
            """
        )
