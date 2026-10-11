"""
Axis Selection Panel Component

Provides Z4/Y/Z axis selection functionality.
"""

import logging
from typing import Optional

from PyQt5.QtCore import pyqtSignal, Qt
from PyQt5.QtWidgets import (
    QButtonGroup,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from servo_service import AxisName, ServoService, get_axis_config
from ..i18n import tr

logger = logging.getLogger(__name__)


class AxisPanel(QGroupBox):
    """
    Axis selection panel

    Used to select the axis currently being controlled (Z4/Y/Z).
    """

    # Signals
    axis_changed = pyqtSignal(AxisName)

    def __init__(
        self,
        service: ServoService,
        parent: Optional[QWidget] = None,
    ) -> None:
        """
        Initialize axis selection panel

        Args:
            service: Servo service instance
            parent: Parent widget
        """
        super().__init__(tr("axis.title"), parent)
        self._service = service
        self._axis_buttons = {}
        self._init_ui()

    def _init_ui(self) -> None:
        """Initialize interface"""
        layout = QVBoxLayout(self)

        # Axis selection button group
        axis_layout = QHBoxLayout()
        axis_layout.setSpacing(8)
        self._axis_group = QButtonGroup(self)
        self._axis_group.setExclusive(True)

        # Button styles
        self._button_style_normal = """
            QPushButton {
                font-size: 16px;
                font-weight: bold;
                min-width: 60px;
                min-height: 40px;
                border: 2px solid #555;
                border-radius: 6px;
                background-color: #3a3a3a;
                color: #aaa;
            }
            QPushButton:hover {
                background-color: #4a4a4a;
                border-color: #666;
            }
        """
        self._button_style_selected = """
            QPushButton {
                font-size: 16px;
                font-weight: bold;
                min-width: 60px;
                min-height: 40px;
                border: 2px solid #4fc3f7;
                border-radius: 6px;
                background-color: #1565c0;
                color: #fff;
            }
            QPushButton:hover {
                background-color: #1976d2;
            }
        """

        for idx, axis in enumerate(AxisName):
            config = get_axis_config(axis)
            btn = QPushButton(axis.value)
            btn.setCheckable(True)
            btn.setToolTip(
                f"{tr('axis.model')}: {config.model}\n"
                f"{tr('axis.power')}: {config.motor_power}W\n"
                f"{tr('axis.stroke')}: {config.stroke_min}-{config.stroke_max}mm"
            )
            btn.setStyleSheet(self._button_style_normal)
            self._axis_group.addButton(btn, idx)
            axis_layout.addWidget(btn)
            self._axis_buttons[axis] = btn

            # Select Z4 axis by default
            if axis == AxisName.Z4:
                btn.setChecked(True)
                btn.setStyleSheet(self._button_style_selected)

        layout.addLayout(axis_layout)

        # Current axis information
        self._info_label = QLabel()
        self._update_info(AxisName.Z4)
        layout.addWidget(self._info_label)

        # Connect signals
        self._axis_group.buttonClicked.connect(self._on_axis_clicked)

    def _on_axis_clicked(self, button: QPushButton) -> None:
        """Axis selection button clicked"""
        axis_name = button.text()  # Get full axis name (Z4/Y2/Z3)
        axis = AxisName(axis_name)

        # If clicking the current axis, no action needed
        if axis == self._service.current_axis:
            return

        # Record the previous axis, for restoring if the switch fails
        previous_axis = self._service.current_axis

        # Use the safe axis switching method
        if self._service.is_connected:
            success = self._service.switch_axis(axis)
            if not success:
                # Switch failed, restore button state
                self._restore_button_state(previous_axis)
                # Show warning message
                config = get_axis_config(axis)
                QMessageBox.warning(
                    self,
                    tr("axis.switch_failed_title"),
                    tr("axis.switch_failed_message").format(
                        axis=axis.value,
                        slave_id=config.slave_id
                    )
                )
                logger.warning(f"Axis switch failed: {axis.value} not responding")
                return
        else:
            # Switch directly when not connected
            self._service.current_axis = axis

        # Switch successful, update all button styles
        for ax, btn in self._axis_buttons.items():
            if ax == axis:
                btn.setStyleSheet(self._button_style_selected)
            else:
                btn.setStyleSheet(self._button_style_normal)

        self._update_info(axis)
        self.axis_changed.emit(axis)
        logger.debug(f"Axis selected: {axis.value}")

    def _restore_button_state(self, axis: AxisName) -> None:
        """Restore button state to the specified axis"""
        for ax, btn in self._axis_buttons.items():
            if ax == axis:
                btn.setChecked(True)
                btn.setStyleSheet(self._button_style_selected)
            else:
                btn.setChecked(False)
                btn.setStyleSheet(self._button_style_normal)

    def _update_info(self, axis: AxisName) -> None:
        """Update axis information display"""
        config = get_axis_config(axis)
        info_text = (
            f"<b>{tr(f'axis.{axis.value.lower()}')}</b> | "
            f"{tr('axis.slave')}: {config.slave_id} | "
            f"{tr('axis.model')}: {config.model} | "
            f"{tr('axis.stroke')}: {config.stroke_min:.0f}-{config.stroke_max:.0f}mm | "
            f"{tr('axis.max_speed')}: {config.max_velocity:.0f}mm/s"
        )
        if config.has_brake:
            info_text += f" | <span style='color:#ffc107'>{tr('axis.with_brake')}</span>"

        self._info_label.setText(info_text)

    def get_current_axis(self) -> AxisName:
        """Get the currently selected axis"""
        return self._service.current_axis

    def set_current_axis(self, axis: AxisName) -> None:
        """Set the current axis"""
        for button in self._axis_group.buttons():
            if button.text() == axis.value:
                button.setChecked(True)
                self._on_axis_clicked(button)
                break

    def refresh_texts(self) -> None:
        """Refresh interface text"""
        self.setTitle(tr("axis.title"))

        for axis, btn in self._axis_buttons.items():
            config = get_axis_config(axis)
            # Button text only shows the axis name (Z4/Y/Z), no translation needed
            btn.setToolTip(
                f"{tr('axis.model')}: {config.model}\n"
                f"{tr('axis.power')}: {config.motor_power}W\n"
                f"{tr('axis.stroke')}: {config.stroke_min}-{config.stroke_max}mm"
            )

        self._update_info(self._service.current_axis)
