"""
Status Panel

Live state of the selected axis, updated from the controller's status poll.
"""

from typing import Dict, Optional

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from servo_service import AxisName, AxisStatus, DriveState, OperationMode
from servo_service.motor_control import describe_fault

from ..controller import DriveController
from ..i18n import tr

STATE_COLORS = {
    DriveState.OPERATION_ENABLED: "#2e7d32",
    DriveState.FAULT: "#c62828",
    DriveState.FAULT_REACTION_ACTIVE: "#c62828",
    DriveState.QUICK_STOP_ACTIVE: "#c62828",
    DriveState.SWITCHED_ON: "#f9a825",
    DriveState.READY_TO_SWITCH_ON: "#f9a825",
    DriveState.SWITCH_ON_DISABLED: "#1565c0",
}

MODE_NAMES = {
    OperationMode.PROFILE_POSITION: "PP",
    OperationMode.VELOCITY: "VM",
    OperationMode.PROFILE_VELOCITY: "PV",
    OperationMode.PROFILE_TORQUE: "PT",
    OperationMode.HOMING: "HM",
    OperationMode.INTERPOLATED_POSITION: "IP",
    OperationMode.CYCLIC_SYNC_POSITION: "CSP",
    OperationMode.CYCLIC_SYNC_VELOCITY: "CSV",
    OperationMode.CYCLIC_SYNC_TORQUE: "CST",
}

STATUS_BITS = [
    (0x0001, "Ready"),
    (0x0002, "SwitchedOn"),
    (0x0004, "OperationEnabled"),
    (0x0008, "Fault"),
    (0x0010, "VoltageEnabled"),
    (0x0020, "QuickStop"),
    (0x0040, "SwitchOnDisabled"),
    (0x0080, "Warning"),
    (0x0400, "TargetReached"),
    (0x1000, "Bit12"),
    (0x2000, "Bit13"),
]


class Indicator(QWidget):
    """Coloured dot with a caption"""

    def __init__(self, text: str, color: str = "#2e7d32") -> None:
        super().__init__()
        self._color = color
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._dot = QLabel()
        self._dot.setFixedSize(14, 14)
        layout.addWidget(self._dot)
        layout.addWidget(QLabel(text))
        layout.addStretch()
        self.set(False)

    def set(self, active: bool) -> None:
        color = self._color if active else "#bdbdbd"
        self._dot.setStyleSheet(f"background: {color}; border-radius: 7px;")


class StatusPanel(QGroupBox):
    """Position, velocity, drive state, faults of the selected axis"""

    def __init__(self, controller: DriveController, parent: Optional[QWidget] = None) -> None:
        super().__init__(tr("status.title"), parent)
        self._c = controller

        layout = QVBoxLayout(self)
        grid = QGridLayout()
        self._values: Dict[str, QLabel] = {}
        rows = [
            ("position", tr("status.position"), "mm"),
            ("velocity", tr("status.velocity"), "mm/s"),
            ("torque", tr("status.torque"), "%"),
            ("state", tr("status.state"), ""),
            ("mode", tr("status.mode"), ""),
            ("error", tr("status.error"), ""),
            ("status_word", tr("status.status_word"), ""),
        ]
        self._units: Dict[str, QLabel] = {}
        for row, (key, title, unit) in enumerate(rows):
            grid.addWidget(QLabel(title), row, 0)
            value = QLabel("--")
            value.setProperty("role", "value")
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(value, row, 1)
            unit_label = QLabel(unit)
            grid.addWidget(unit_label, row, 2)
            self._units[key] = unit_label
            self._values[key] = value
        self._values["error"].setWordWrap(True)
        layout.addLayout(grid)

        indicators = QGridLayout()
        self._enabled = Indicator(tr("status.enabled"))
        self._fault = Indicator(tr("status.fault"), "#c62828")
        self._homed = Indicator(tr("status.homed"))
        self._target = Indicator(tr("status.target"))
        for i, indicator in enumerate((self._enabled, self._fault, self._homed, self._target)):
            indicators.addWidget(indicator, i // 2, i % 2)
        layout.addLayout(indicators)

        layout.addWidget(QLabel(tr("status.stroke")))
        self._stroke = QProgressBar()
        self._stroke.setRange(0, 1000)
        self._stroke.setTextVisible(False)
        layout.addWidget(self._stroke)

        self._clear_fault_btn = QPushButton(tr("status.clear_fault"))
        self._clear_fault_btn.setToolTip(tr("status.clear_fault_tip"))
        self._clear_fault_btn.clicked.connect(self._c.fault_reset)
        layout.addWidget(self._clear_fault_btn)

        self._c.status_updated.connect(self._show)
        self._c.status_failed.connect(self._show_failure)
        self._c.connected_changed.connect(self._on_connection)
        self._c.busy_changed.connect(self._on_connection)
        self._c.axis_changed.connect(self._clear)
        self._c.axis_changed.connect(self._show_units)
        self._show_units()
        self._on_connection()

    def _show_units(self, axis: Optional[AxisName] = None) -> None:
        unit = self._c.axis_config(axis).unit
        self._units["position"].setText(unit)
        self._units["velocity"].setText(f"{unit}/s")

    def _on_connection(self, *_args: object) -> None:
        self._clear_fault_btn.setEnabled(self._c.is_connected and not self._c.busy)
        if not self._c.is_connected:
            self._clear()

    def _clear(self, *_args: object) -> None:
        for label in self._values.values():
            label.setText("--")
            label.setStyleSheet("")
            label.setToolTip("")
        for indicator in (self._enabled, self._fault, self._homed, self._target):
            indicator.set(False)
        self._stroke.setValue(0)

    def _show_failure(self, message: str) -> None:
        state = self._values["state"]
        state.setText(tr("status.no_response"))
        state.setStyleSheet("color: #c62828; font-weight: bold;")
        state.setToolTip(message)

    def _show(self, status: AxisStatus) -> None:
        v = self._values
        v["position"].setText(f"{status.position_mm:.3f}")
        v["velocity"].setText(f"{status.velocity_mm_s:.2f}")
        v["torque"].setText(f"{status.torque / 10:.1f}")

        v["state"].setText(status.state.value)
        v["state"].setStyleSheet(
            f"color: {STATE_COLORS.get(status.state, '#424242')}; font-weight: bold;"
        )
        v["state"].setToolTip("")

        try:
            mode = MODE_NAMES.get(OperationMode(status.operation_mode), "")
        except ValueError:
            mode = ""
        v["mode"].setText(
            f"{mode} ({status.operation_mode})" if mode else str(status.operation_mode)
        )

        if status.error_code:
            text = describe_fault(status.error_code)
            v["error"].setText(f"0x{status.error_code:04X} {text}")
            v["error"].setStyleSheet("color: #c62828; font-weight: bold;")
        else:
            v["error"].setText(tr("status.none"))
            v["error"].setStyleSheet("")

        v["status_word"].setText(f"0x{status.status_word:04X}")
        v["status_word"].setToolTip(
            " | ".join(name for bit, name in STATUS_BITS if status.status_word & bit)
        )

        self._enabled.set(status.is_enabled)
        self._fault.set(status.is_fault)
        self._homed.set(status.is_homed)
        self._target.set(status.is_target_reached)

        config = self._c.axis_config(status.axis)
        span = config.stroke_max - config.stroke_min
        fraction = (status.position_mm - config.stroke_min) / span if span else 0.0
        self._stroke.setValue(int(max(0.0, min(1.0, fraction)) * 1000))
