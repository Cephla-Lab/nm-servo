"""
Parameter Settings Panel Component

Provides motion parameter configuration functionality.
"""

import logging
from typing import Optional

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from servo_service import ServoService

from ..i18n import tr

logger = logging.getLogger(__name__)


class ParameterPanel(QGroupBox):
    """
    Parameter settings panel

    Used to set motion parameters such as velocity and acceleration/deceleration.
    """

    # Parameters-applied signal (velocity, acceleration, deceleration)
    parameters_applied = pyqtSignal(float, float, float)

    def __init__(
        self,
        service: ServoService,
        parent: Optional[QWidget] = None,
    ) -> None:
        """
        Initialize parameter panel

        Args:
            service: Servo service instance
            parent: Parent widget
        """
        super().__init__(tr("param.title"), parent)
        self._service = service
        self._init_ui()

    def _init_ui(self) -> None:
        """Initialize interface"""
        layout = QVBoxLayout(self)

        # Parameter form
        self._form_layout = QFormLayout()

        # Velocity
        self._velocity_spin = QDoubleSpinBox()
        self._velocity_spin.setRange(0.1, 1000)
        self._velocity_spin.setValue(100)
        self._velocity_spin.setSuffix(" mm/s")
        self._velocity_spin.setDecimals(1)
        self._velocity_label = tr("param.velocity")
        self._form_layout.addRow(self._velocity_label, self._velocity_spin)

        # Acceleration
        self._accel_spin = QDoubleSpinBox()
        self._accel_spin.setRange(1, 5000)
        self._accel_spin.setValue(500)
        self._accel_spin.setSuffix(" mm/s²")
        self._accel_spin.setDecimals(1)
        self._accel_label = tr("param.acceleration")
        self._form_layout.addRow(self._accel_label, self._accel_spin)

        # Deceleration
        self._decel_spin = QDoubleSpinBox()
        self._decel_spin.setRange(1, 5000)
        self._decel_spin.setValue(500)
        self._decel_spin.setSuffix(" mm/s²")
        self._decel_spin.setDecimals(1)
        self._decel_label = tr("param.deceleration")
        self._form_layout.addRow(self._decel_label, self._decel_spin)

        layout.addLayout(self._form_layout)

        # Apply buttons
        btn_layout = QHBoxLayout()

        self._apply_btn = QPushButton(tr("param.apply"))
        self._apply_btn.clicked.connect(self._apply_parameters)
        btn_layout.addWidget(self._apply_btn)

        self._read_btn = QPushButton(tr("param.read"))
        self._read_btn.clicked.connect(self._read_parameters)
        btn_layout.addWidget(self._read_btn)

        layout.addLayout(btn_layout)

        # Load defaults button
        self._load_default_btn = QPushButton(tr("param.load_default"))
        self._load_default_btn.clicked.connect(self._load_defaults)
        layout.addWidget(self._load_default_btn)

    def _apply_parameters(self) -> None:
        """Apply parameters to the motor"""
        if not self._service.is_connected:
            QMessageBox.warning(self, tr("common.warning"), tr("param.connect_first"))
            return

        try:
            velocity = self._velocity_spin.value()
            accel = self._accel_spin.value()
            decel = self._decel_spin.value()

            self._service.set_velocity(velocity)
            self._service.set_acceleration(accel)
            self._service.set_deceleration(decel)

            # Emit signal to sync other panels
            self.parameters_applied.emit(velocity, accel, decel)

            QMessageBox.information(self, tr("common.success"), tr("param.applied"))
            logger.info(
                f"Parameters applied: velocity={velocity}, "
                f"acceleration={accel}, deceleration={decel}"
            )

        except Exception as e:
            QMessageBox.warning(self, tr("common.error"), f"{tr('param.apply_failed')}: {e}")
            logger.error(f"Failed to apply parameters: {e}")

    def _read_parameters(self) -> None:
        """Read current parameters from the motor"""
        if not self._service.is_connected:
            QMessageBox.warning(self, tr("common.warning"), tr("param.connect_first"))
            return

        try:
            velocity = self._service.get_profile_velocity()
            accel = self._service.get_profile_acceleration()
            decel = self._service.get_profile_deceleration()

            self._velocity_spin.setValue(velocity)
            self._accel_spin.setValue(accel)
            self._decel_spin.setValue(decel)

            logger.info(
                f"Parameters read: velocity={velocity:.1f}, "
                f"acceleration={accel:.1f}, deceleration={decel:.1f}"
            )
            QMessageBox.information(
                self,
                tr("common.success"),
                tr("param.read_success_detail", vel=velocity, accel=accel, decel=decel),
            )
        except Exception as e:
            QMessageBox.warning(self, tr("common.error"), f"{tr('param.read_failed')}: {e}")
            logger.error(f"Failed to read parameters: {e}")

    def _load_defaults(self) -> None:
        """Load default values"""
        config = self._service.get_axis_config()

        self._velocity_spin.setValue(config.default_velocity)
        self._accel_spin.setValue(config.default_acceleration)
        self._decel_spin.setValue(config.default_deceleration)

        logger.info("Default parameters loaded")

    def update_from_config(self) -> None:
        """Update display from configuration"""
        self._load_defaults()

    def refresh_texts(self) -> None:
        """Refresh interface text"""
        self.setTitle(tr("param.title"))

        # Update form row labels (needs to be reset)
        # Since QFormLayout does not support updating row labels directly, update button text here
        self._apply_btn.setText(tr("param.apply"))
        self._read_btn.setText(tr("param.read"))
        self._load_default_btn.setText(tr("param.load_default"))
