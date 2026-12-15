"""
Motion View

Enable / disable, Stop / E-stop, jog, moves, homing and the motion profile of
the selected axis.
"""

from typing import Callable, List, Optional

from PyQt5.QtWidgets import (
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from servo_service import AxisName, AxisStatus, HomingMethod

from ..controller import DriveController
from ..i18n import tr


def spin(
    suffix: str, decimals: int = 1, minimum: float = 0.0, maximum: float = 1000.0
) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setDecimals(decimals)
    box.setRange(minimum, maximum)
    box.setSuffix(f" {suffix}")
    box.setKeyboardTracking(False)
    return box


class MotionView(QWidget):
    """Motion commands for the selected axis"""

    def __init__(self, controller: DriveController, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._c = controller
        # Buttons that start a command: need a connection and no running command
        self._command_buttons: List[QPushButton] = []
        # Of those, the absolute moves: they also need a homed axis
        self._homed_buttons: List[QPushButton] = []
        self._homed = False  # as the last polled status said

        layout = QVBoxLayout(self)
        layout.addLayout(self._build_power_row())

        middle = QHBoxLayout()
        middle.addWidget(self._build_jog_group())
        middle.addWidget(self._build_move_group())
        layout.addLayout(middle)

        bottom = QHBoxLayout()
        bottom.addWidget(self._build_home_group())
        bottom.addWidget(self._build_profile_group())
        layout.addLayout(bottom)
        layout.addStretch()

        self._c.connected_changed.connect(self._forget_homed)
        self._c.busy_changed.connect(self._sync)
        self._c.axis_changed.connect(self._load_axis)
        self._c.status_updated.connect(self._on_status)
        self._c.profile_read.connect(self._show_profile)
        self._load_axis(self._c.current_axis)
        self._sync()

    # ------------------------------------------------------------ layout

    def _command_button(self, text: str, slot: Callable[..., object]) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(slot)
        self._command_buttons.append(button)
        return button

    def _build_power_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(self._command_button(tr("motion.enable"), self._c.enable))
        row.addWidget(self._command_button(tr("motion.disable"), self._c.disable))
        self._stop_btn = QPushButton(tr("motion.stop"))
        self._stop_btn.setObjectName("stop")
        self._stop_btn.setToolTip(tr("motion.stop_tip"))
        self._stop_btn.clicked.connect(self._c.stop)
        row.addWidget(self._stop_btn)
        self._estop_btn = QPushButton(tr("motion.estop"))
        self._estop_btn.setObjectName("estop")
        self._estop_btn.setToolTip(tr("motion.estop_tip"))
        self._estop_btn.clicked.connect(self._c.quick_stop)
        row.addWidget(self._estop_btn)
        return row

    def _build_jog_group(self) -> QGroupBox:
        group = QGroupBox(tr("motion.jog"))
        layout = QGridLayout(group)

        layout.addWidget(QLabel(tr("motion.speed")), 0, 0)
        self._jog_speed = spin("mm/s", minimum=0.1)
        self._jog_speed.setValue(10.0)
        layout.addWidget(self._jog_speed, 0, 1, 1, 2)

        self._jog_neg = QPushButton(tr("motion.jog_negative"))
        self._jog_pos = QPushButton(tr("motion.jog_positive"))
        for button, sign in ((self._jog_neg, -1), (self._jog_pos, 1)):
            self._command_buttons.append(button)
            button.setToolTip(tr("motion.jog_tip"))
            button.pressed.connect(lambda s=sign: self._c.jog_start(s * self._jog_speed.value()))
            button.released.connect(self._c.jog_stop)
        layout.addWidget(self._jog_neg, 1, 1)
        layout.addWidget(self._jog_pos, 1, 2)

        layout.addWidget(QLabel(tr("motion.step")), 2, 0)
        self._step = spin("mm", decimals=3, minimum=0.001)
        self._step.setValue(1.0)
        layout.addWidget(self._step, 2, 1, 1, 2)
        step_neg = self._command_button("−", lambda: self._step_move(-1))
        step_pos = self._command_button("+", lambda: self._step_move(1))
        layout.addWidget(step_neg, 3, 1)
        layout.addWidget(step_pos, 3, 2)
        return group

    def _build_move_group(self) -> QGroupBox:
        group = QGroupBox(tr("motion.move"))
        layout = QGridLayout(group)

        layout.addWidget(QLabel(tr("motion.speed")), 0, 0)
        self._move_speed = spin("mm/s", minimum=0.1)
        self._move_speed.setValue(50.0)
        layout.addWidget(self._move_speed, 0, 1, 1, 3)

        # An absolute target lies within the stroke
        layout.addWidget(QLabel(tr("motion.target")), 1, 0)
        self._target = spin("mm", decimals=3, minimum=-1000.0)
        layout.addWidget(self._target, 1, 1, 1, 2)
        move_to = self._command_button(
            tr("motion.move_to"),
            lambda: self._c.move_to(self._target.value(), self._move_speed.value()),
        )
        self._homed_buttons.append(move_to)
        layout.addWidget(move_to, 1, 3)

        # A distance is its own box: it may be negative, and smaller than stroke_min
        layout.addWidget(QLabel(tr("motion.distance")), 2, 0)
        self._distance = spin("mm", decimals=3, minimum=-1000.0)
        self._distance.setValue(1.0)
        layout.addWidget(self._distance, 2, 1, 1, 2)
        layout.addWidget(
            self._command_button(
                tr("motion.move_by"),
                lambda: self._c.move_by(self._distance.value(), self._move_speed.value()),
            ),
            2,
            3,
        )

        layout.addWidget(QLabel(tr("motion.presets")), 3, 0)
        for column, (key, fraction) in enumerate(
            (("motion.preset_min", 0.0), ("motion.preset_mid", 0.5), ("motion.preset_max", 1.0)),
            start=1,
        ):
            preset = self._command_button(tr(key), lambda _=False, f=fraction: self._move_preset(f))
            self._homed_buttons.append(preset)
            layout.addWidget(preset, 3, column)
        return group

    def _build_home_group(self) -> QGroupBox:
        group = QGroupBox(tr("motion.homing"))
        layout = QVBoxLayout(group)
        self._home_method = QLabel()
        self._home_method.setWordWrap(True)
        layout.addWidget(self._home_method)
        self._home_btn = self._command_button(tr("motion.home"), self._home)
        layout.addWidget(self._home_btn)
        layout.addWidget(self._command_button(tr("motion.set_home"), self._set_home_here))
        layout.addWidget(self._command_button(tr("motion.fault_reset"), self._c.fault_reset))
        layout.addStretch()
        return group

    def _build_profile_group(self) -> QGroupBox:
        group = QGroupBox(tr("motion.profile"))
        layout = QVBoxLayout(group)
        form = QFormLayout()
        self._profile_velocity = spin("mm/s", minimum=0.1)
        self._profile_accel = spin("mm/s²", minimum=1.0, maximum=5000.0)
        self._profile_decel = spin("mm/s²", minimum=1.0, maximum=5000.0)
        form.addRow(tr("motion.velocity"), self._profile_velocity)
        form.addRow(tr("motion.acceleration"), self._profile_accel)
        form.addRow(tr("motion.deceleration"), self._profile_decel)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        buttons.addWidget(
            self._command_button(
                tr("motion.apply"),
                lambda: self._c.apply_profile(
                    self._profile_velocity.value(),
                    self._profile_accel.value(),
                    self._profile_decel.value(),
                ),
            )
        )
        buttons.addWidget(self._command_button(tr("motion.read"), self._c.read_profile))
        defaults = QPushButton(tr("motion.defaults"))
        defaults.clicked.connect(self._load_profile_defaults)
        buttons.addWidget(defaults)
        layout.addLayout(buttons)
        return group

    # ------------------------------------------------------------ actions

    def _step_move(self, direction: int) -> None:
        self._c.move_by(direction * self._step.value(), self._jog_speed.value())

    def _move_preset(self, fraction: float) -> None:
        config = self._c.axis_config()
        target = config.stroke_min + fraction * (config.stroke_max - config.stroke_min)
        self._c.move_to(target, self._move_speed.value())

    def _home(self) -> None:
        if self._confirm(tr("motion.home_confirm", axis=self._c.current_axis.value)):
            self._c.home()

    def _set_home_here(self) -> None:
        # An axis without a homing method (the T5 tilt) is zeroed this way, once
        no_method = self._c.axis_config().homing_method is None
        key = "motion.set_zero_confirm" if no_method else "motion.set_home_confirm"
        if self._confirm(tr(key, axis=self._c.current_axis.value)):
            self._c.set_home_here()

    def _confirm(self, text: str) -> bool:
        reply = QMessageBox.question(
            self, tr("app.confirm"), text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        return reply == QMessageBox.Yes

    # ------------------------------------------------------------ state

    def _on_status(self, status: AxisStatus) -> None:
        if status.is_homed != self._homed:
            self._homed = status.is_homed
            self._sync()

    def _forget_homed(self, *_args: object) -> None:
        """A new connection or another axis: unhomed until a status says otherwise"""
        self._homed = False
        self._sync()

    def _sync(self, *_args: object) -> None:
        connected, busy = self._c.is_connected, self._c.busy
        for button in self._command_buttons:
            button.setEnabled(connected and not busy)
        # Before homing a position means nothing: no absolute move, and a jog
        # only creeps (the library refuses a faster one)
        for button in self._homed_buttons:
            button.setEnabled(connected and not busy and self._homed)
            button.setToolTip("" if self._homed else tr("motion.home_first"))
        config = self._c.axis_config()
        creep = min(config.homing_velocity_high, config.max_velocity)
        self._jog_speed.setMaximum(config.max_velocity if self._homed else creep)
        self._stop_btn.setEnabled(connected)
        self._estop_btn.setEnabled(connected)
        if self._c.axis_config().homing_method is None:
            self._home_btn.setEnabled(False)  # no switch to home on: set the zero instead

    def _load_axis(self, axis: AxisName) -> None:
        self._homed = False
        config = self._c.axis_config(axis)
        self._target.setRange(config.stroke_min, config.stroke_max)
        for box in (self._jog_speed, self._move_speed, self._profile_velocity):
            box.setMaximum(config.max_velocity)
        for box in (self._profile_accel, self._profile_decel):
            box.setMaximum(config.max_acceleration)  # the drive caps 6083h / 6084h there
        stroke = config.stroke_max - config.stroke_min
        self._step.setMaximum(stroke)
        self._distance.setRange(-stroke, stroke)
        unit = config.unit
        for box in (self._target, self._step, self._distance):
            box.setSuffix(f" {unit}")
        for box in (self._jog_speed, self._move_speed, self._profile_velocity):
            box.setSuffix(f" {unit}/s")
        for box in (self._profile_accel, self._profile_decel):
            box.setSuffix(f" {unit}/s²")
        method = "-"
        if config.homing_method is not None:
            try:
                method = HomingMethod(config.homing_method).name.replace("_", " ").lower()
            except ValueError:
                pass
        self._home_method.setText(tr("motion.home_method", method=method, n=config.homing_method))
        self._load_profile_defaults()
        self._sync()

    def _load_profile_defaults(self) -> None:
        config = self._c.axis_config()
        self._profile_velocity.setValue(config.default_velocity)
        self._profile_accel.setValue(config.default_acceleration)
        self._profile_decel.setValue(config.default_deceleration)

    def _show_profile(self, velocity: float, acceleration: float, deceleration: float) -> None:
        self._profile_velocity.setValue(velocity)
        self._profile_accel.setValue(acceleration)
        self._profile_decel.setValue(deceleration)
