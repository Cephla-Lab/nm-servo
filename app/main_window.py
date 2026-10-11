"""
Main Window Module

Main window for the NiMotion servo motor control system.
"""

import logging
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QCloseEvent, QIcon
from PyQt5.QtWidgets import (
    QAction,
    QActionGroup,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from servo_service import AxisName, ServoService

from .i18n import (
    Language,
    get_language,
    load_language,
    register_language_callback,
    set_language,
    tr,
)
from .widgets.axis_panel import AxisPanel
from .widgets.connection_panel import ConnectionPanel
from .widgets.modbus_debug_panel import ModbusDebugPanel
from .widgets.motion_panel import MotionPanel
from .widgets.parameter_panel import ParameterPanel
from .widgets.register_config_panel import RegisterConfigPanel
from .widgets.status_panel import StatusPanel

logger = logging.getLogger(__name__)


# View index constants
VIEW_MOTOR_CONTROL = 0
VIEW_MODBUS_DEBUG = 1
VIEW_REGISTER_CONFIG = 2


class MainWindow(QMainWindow):
    """
    Main window class

    Contains all control panels and status displays, supports view switching.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Initialize main window"""
        super().__init__(parent)

        # Load saved language setting
        load_language()

        # Create service instance
        self._service = ServoService()

        # Status update timer
        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._update_status)

        # Current view
        self._current_view = VIEW_MOTOR_CONTROL

        # Initialize UI
        self._init_ui()
        self._init_menu()
        self._init_statusbar()
        self._connect_signals()

        # Load styles
        self._load_styles()

    def _init_ui(self) -> None:
        """Initialize user interface"""
        self.setWindowTitle(tr("app.title"))
        self.setMinimumSize(1024, 800)
        self.resize(1280, 900)

        # Set window icon
        icon_path = Path(__file__).parent / "resources" / "motor_icon.png"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        # Create central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Main layout
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        # Left panel (connection + axis selection + status) - shared across all views
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)

        # Connection panel
        self._connection_panel = ConnectionPanel(self._service)
        left_layout.addWidget(self._connection_panel)

        # Axis selection panel
        self._axis_panel = AxisPanel(self._service)
        left_layout.addWidget(self._axis_panel)

        # Status monitoring panel (shared across all views)
        self._status_panel = StatusPanel(self._service)
        left_layout.addWidget(self._status_panel)

        left_layout.addStretch()

        # Right side uses StackedWidget for view switching
        self._view_stack = QStackedWidget()

        # View 1: Motor control view
        self._motor_control_view = self._create_motor_control_view()
        self._view_stack.addWidget(self._motor_control_view)

        # View 2: Modbus debug view
        self._modbus_debug_view = self._create_modbus_debug_view()
        self._view_stack.addWidget(self._modbus_debug_view)

        # View 3: Register configuration view
        self._register_config_view = self._create_register_config_view()
        self._view_stack.addWidget(self._register_config_view)

        # Use Splitter to separate left and right panels
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(left_panel)
        splitter.addWidget(self._view_stack)
        splitter.setSizes([350, 650])

        main_layout.addWidget(splitter)

    def _create_motor_control_view(self) -> QWidget:
        """Create motor control view"""
        view = QWidget()
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # Motion control panel
        self._motion_panel = MotionPanel(self._service)
        layout.addWidget(self._motion_panel)

        # Parameter settings panel
        self._parameter_panel = ParameterPanel(self._service)
        layout.addWidget(self._parameter_panel)

        layout.addStretch()

        return view

    def _create_modbus_debug_view(self) -> QWidget:
        """Create Modbus debug view"""
        view = QWidget()
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # Modbus debug panel
        self._modbus_debug_panel = ModbusDebugPanel(self._service)
        layout.addWidget(self._modbus_debug_panel)

        layout.addStretch()

        return view

    def _create_register_config_view(self) -> QWidget:
        """Create register configuration view"""
        view = QWidget()
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # Register configuration panel
        self._register_config_panel = RegisterConfigPanel(self._service)
        layout.addWidget(self._register_config_panel)

        return view

    def _init_menu(self) -> None:
        """Initialize menu bar"""
        menubar = self.menuBar()

        # File menu
        self._file_menu = menubar.addMenu(tr("menu.file"))

        self._exit_action = QAction(tr("menu.exit"), self)
        self._exit_action.setShortcut("Ctrl+Q")
        self._exit_action.triggered.connect(self.close)
        self._file_menu.addAction(self._exit_action)

        # View menu
        self._view_menu = menubar.addMenu(tr("menu.view"))

        # Create view switching action group (single selection)
        view_group = QActionGroup(self)
        view_group.setExclusive(True)

        self._motor_control_action = QAction(tr("menu.motor_control"), self)
        self._motor_control_action.setCheckable(True)
        self._motor_control_action.setChecked(True)
        self._motor_control_action.setShortcut("Ctrl+1")
        self._motor_control_action.triggered.connect(lambda: self._switch_view(VIEW_MOTOR_CONTROL))
        view_group.addAction(self._motor_control_action)
        self._view_menu.addAction(self._motor_control_action)

        self._modbus_debug_action = QAction(tr("menu.modbus_debug"), self)
        self._modbus_debug_action.setCheckable(True)
        self._modbus_debug_action.setShortcut("Ctrl+2")
        self._modbus_debug_action.triggered.connect(lambda: self._switch_view(VIEW_MODBUS_DEBUG))
        view_group.addAction(self._modbus_debug_action)
        self._view_menu.addAction(self._modbus_debug_action)

        self._register_config_action = QAction(tr("menu.register_config"), self)
        self._register_config_action.setCheckable(True)
        self._register_config_action.setShortcut("Ctrl+3")
        self._register_config_action.triggered.connect(
            lambda: self._switch_view(VIEW_REGISTER_CONFIG)
        )
        view_group.addAction(self._register_config_action)
        self._view_menu.addAction(self._register_config_action)

        # Connection menu
        self._connect_menu = menubar.addMenu(tr("menu.connect"))

        self._connect_action = QAction(tr("menu.connect_action"), self)
        self._connect_action.setShortcut("Ctrl+O")
        self._connect_action.triggered.connect(self._on_connect)
        self._connect_menu.addAction(self._connect_action)

        self._disconnect_action = QAction(tr("menu.disconnect"), self)
        self._disconnect_action.setShortcut("Ctrl+D")
        self._disconnect_action.triggered.connect(self._on_disconnect)
        self._disconnect_action.setEnabled(False)
        self._connect_menu.addAction(self._disconnect_action)

        # Control menu
        self._control_menu = menubar.addMenu(tr("menu.control"))

        self._enable_action = QAction(tr("menu.enable"), self)
        self._enable_action.setShortcut("Ctrl+E")
        self._enable_action.triggered.connect(self._on_enable)
        self._control_menu.addAction(self._enable_action)

        self._disable_action = QAction(tr("menu.disable"), self)
        self._disable_action.triggered.connect(self._on_disable)
        self._control_menu.addAction(self._disable_action)

        self._control_menu.addSeparator()

        self._stop_action = QAction(tr("menu.stop"), self)
        self._stop_action.setShortcut("Space")
        self._stop_action.triggered.connect(self._on_stop)
        self._control_menu.addAction(self._stop_action)

        self._quick_stop_action = QAction(tr("menu.quick_stop"), self)
        self._quick_stop_action.setShortcut("Escape")
        self._quick_stop_action.triggered.connect(self._on_quick_stop)
        self._control_menu.addAction(self._quick_stop_action)

        self._control_menu.addSeparator()

        self._home_action = QAction(tr("menu.home"), self)
        self._home_action.setShortcut("Ctrl+H")
        self._home_action.triggered.connect(self._on_home)
        self._control_menu.addAction(self._home_action)

        # Language menu
        self._lang_menu = menubar.addMenu(tr("menu.language"))

        lang_group = QActionGroup(self)
        lang_group.setExclusive(True)

        self._chinese_action = QAction(tr("menu.chinese"), self)
        self._chinese_action.setCheckable(True)
        self._chinese_action.setChecked(get_language() == Language.CHINESE)
        self._chinese_action.triggered.connect(lambda: self._change_language(Language.CHINESE))
        lang_group.addAction(self._chinese_action)
        self._lang_menu.addAction(self._chinese_action)

        self._english_action = QAction(tr("menu.english"), self)
        self._english_action.setCheckable(True)
        self._english_action.setChecked(get_language() == Language.ENGLISH)
        self._english_action.triggered.connect(lambda: self._change_language(Language.ENGLISH))
        lang_group.addAction(self._english_action)
        self._lang_menu.addAction(self._english_action)

        # Help menu
        self._help_menu = menubar.addMenu(tr("menu.help"))

        self._about_action = QAction(tr("menu.about"), self)
        self._about_action.triggered.connect(self._on_about)
        self._help_menu.addAction(self._about_action)

    def _init_statusbar(self) -> None:
        """Initialize status bar"""
        self._statusbar = QStatusBar()
        self.setStatusBar(self._statusbar)
        self._update_statusbar_message()

    def _connect_signals(self) -> None:
        """Connect signals"""
        # Connection panel signals
        self._connection_panel.connected.connect(self._on_connected)
        self._connection_panel.disconnected.connect(self._on_disconnected)

        # Axis selection signal
        self._axis_panel.axis_changed.connect(self._on_axis_changed)

        # Motion panel signals (used to pause/resume status timer to avoid communication conflicts)
        self._motion_panel.motion_started.connect(self.pause_status_timer)
        self._motion_panel.motion_finished.connect(self.resume_status_timer)
        # No axis switching while a move/homing task runs on the current axis
        self._motion_panel.motion_started.connect(lambda: self._axis_panel.setEnabled(False))
        self._motion_panel.motion_finished.connect(lambda: self._axis_panel.setEnabled(True))

        # Parameter panel signal (syncs velocity setting to motion panel)
        self._parameter_panel.parameters_applied.connect(self._on_parameters_applied)

        # Modbus debug panel signals
        self._modbus_debug_panel.request_pause_timer.connect(self.pause_status_timer)
        self._modbus_debug_panel.request_resume_timer.connect(self.resume_status_timer)

        # Register configuration panel signals
        self._register_config_panel.request_pause_timer.connect(self.pause_status_timer)
        self._register_config_panel.request_resume_timer.connect(self.resume_status_timer)

        # Register language change callback
        register_language_callback(self._on_language_changed)

    def _load_styles(self) -> None:
        """Load stylesheet - industrial black and yellow color scheme"""
        style = """
        /* ==================== Industrial Black & Yellow Color Scheme ==================== */

        QMainWindow {
            background-color: #1a1a1a;
        }

        QWidget {
            background-color: #1a1a1a;
            color: #e0e0e0;
        }

        QGroupBox {
            font-weight: bold;
            border: 2px solid #ffc107;
            border-radius: 6px;
            margin-top: 12px;
            padding-top: 12px;
            background-color: #2d2d2d;
        }

        QGroupBox::title {
            subcontrol-origin: margin;
            subcontrol-position: top left;
            padding: 2px 8px;
            color: #ffc107;
            background-color: #1a1a1a;
            border: 1px solid #ffc107;
            border-radius: 3px;
        }

        /* ==================== Button Styles ==================== */

        QPushButton {
            background-color: #ffc107;
            color: #1a1a1a;
            border: none;
            border-radius: 4px;
            padding: 8px 16px;
            font-weight: bold;
            min-width: 80px;
        }

        QPushButton:hover {
            background-color: #ffcd39;
            border: 2px solid #ffffff;
        }

        QPushButton:pressed {
            background-color: #d9a406;
        }

        QPushButton:disabled {
            background-color: #4a4a4a;
            color: #808080;
        }

        QPushButton[class="danger"] {
            background-color: #dc3545;
            color: #ffffff;
        }

        QPushButton[class="danger"]:hover {
            background-color: #ff4444;
            border: 2px solid #ffffff;
        }

        QPushButton[class="success"] {
            background-color: #28a745;
            color: #ffffff;
        }

        QPushButton[class="success"]:hover {
            background-color: #34ce57;
            border: 2px solid #ffffff;
        }

        QPushButton[class="warning"] {
            background-color: #ff8c00;
            color: #1a1a1a;
        }

        QPushButton[class="warning"]:hover {
            background-color: #ffa500;
            border: 2px solid #ffffff;
        }

        /* ==================== Input Widgets ==================== */

        QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
            border: 2px solid #555555;
            border-radius: 4px;
            padding: 6px;
            background-color: #2d2d2d;
            color: #e0e0e0;
            selection-background-color: #ffc107;
            selection-color: #1a1a1a;
        }

        QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
            border-color: #ffc107;
        }

        QComboBox::drop-down {
            border: none;
            background-color: #ffc107;
            width: 24px;
            border-top-right-radius: 4px;
            border-bottom-right-radius: 4px;
        }

        QComboBox::down-arrow {
            image: none;
            border-left: 5px solid transparent;
            border-right: 5px solid transparent;
            border-top: 8px solid #1a1a1a;
        }

        QComboBox QAbstractItemView {
            background-color: #2d2d2d;
            color: #e0e0e0;
            selection-background-color: #ffc107;
            selection-color: #1a1a1a;
            border: 2px solid #ffc107;
        }

        QSpinBox::up-button, QDoubleSpinBox::up-button {
            background-color: #ffc107;
            border-top-right-radius: 3px;
        }

        QSpinBox::down-button, QDoubleSpinBox::down-button {
            background-color: #ffc107;
            border-bottom-right-radius: 3px;
        }

        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
            border-left: 4px solid transparent;
            border-right: 4px solid transparent;
            border-bottom: 6px solid #1a1a1a;
        }

        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
            border-left: 4px solid transparent;
            border-right: 4px solid transparent;
            border-top: 6px solid #1a1a1a;
        }

        /* ==================== Label Styles ==================== */

        QLabel {
            color: #e0e0e0;
            background-color: transparent;
        }

        QLabel[class="value"] {
            font-family: "Consolas", "Monaco", monospace;
            font-size: 14px;
            font-weight: bold;
            color: #ffc107;
        }

        QLabel[class="status-ok"] {
            color: #28a745;
            font-weight: bold;
        }

        QLabel[class="status-error"] {
            color: #dc3545;
            font-weight: bold;
        }

        QLabel[class="status-warning"] {
            color: #ff8c00;
            font-weight: bold;
        }

        /* ==================== Radio Buttons ==================== */

        QRadioButton {
            spacing: 8px;
            color: #e0e0e0;
        }

        QRadioButton::indicator {
            width: 18px;
            height: 18px;
            border: 2px solid #ffc107;
            border-radius: 10px;
            background-color: #2d2d2d;
        }

        QRadioButton::indicator:checked {
            background-color: #ffc107;
            border: 2px solid #ffc107;
        }

        QRadioButton::indicator:checked::after {
            background-color: #1a1a1a;
        }

        /* ==================== Tabs ==================== */

        QTabWidget::pane {
            border: 2px solid #ffc107;
            border-radius: 4px;
            background-color: #2d2d2d;
        }

        QTabBar::tab {
            background-color: #3d3d3d;
            color: #e0e0e0;
            padding: 8px 16px;
            border: 1px solid #555555;
            border-bottom: none;
            border-top-left-radius: 4px;
            border-top-right-radius: 4px;
            margin-right: 2px;
        }

        QTabBar::tab:selected {
            background-color: #ffc107;
            color: #1a1a1a;
            font-weight: bold;
        }

        QTabBar::tab:hover:!selected {
            background-color: #4a4a4a;
        }

        /* ==================== Status Bar ==================== */

        QStatusBar {
            background-color: #2d2d2d;
            border-top: 2px solid #ffc107;
            color: #e0e0e0;
        }

        /* ==================== Menu Bar ==================== */

        QMenuBar {
            background-color: #2d2d2d;
            border-bottom: 2px solid #ffc107;
            color: #e0e0e0;
        }

        QMenuBar::item {
            background-color: transparent;
            padding: 6px 12px;
        }

        QMenuBar::item:selected {
            background-color: #ffc107;
            color: #1a1a1a;
        }

        QMenu {
            background-color: #2d2d2d;
            border: 2px solid #ffc107;
            color: #e0e0e0;
        }

        QMenu::item {
            padding: 6px 24px;
        }

        QMenu::item:selected {
            background-color: #ffc107;
            color: #1a1a1a;
        }

        QMenu::separator {
            height: 2px;
            background-color: #555555;
            margin: 4px 8px;
        }

        /* ==================== Progress Bar ==================== */

        QProgressBar {
            border: 2px solid #555555;
            border-radius: 4px;
            background-color: #2d2d2d;
            text-align: center;
            color: #e0e0e0;
        }

        QProgressBar::chunk {
            background-color: #ffc107;
            border-radius: 2px;
        }

        /* ==================== Separator Line ==================== */

        QFrame[frameShape="4"],
        QFrame[frameShape="5"] {
            background-color: #555555;
        }

        /* ==================== Scroll Bar ==================== */

        QScrollBar:vertical {
            background-color: #2d2d2d;
            width: 12px;
            border: none;
        }

        QScrollBar::handle:vertical {
            background-color: #ffc107;
            min-height: 20px;
            border-radius: 4px;
        }

        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0px;
        }

        QScrollBar:horizontal {
            background-color: #2d2d2d;
            height: 12px;
            border: none;
        }

        QScrollBar::handle:horizontal {
            background-color: #ffc107;
            min-width: 20px;
            border-radius: 4px;
        }

        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
            width: 0px;
        }

        /* ==================== Splitter ==================== */

        QSplitter::handle {
            background-color: #ffc107;
            width: 3px;
        }

        QSplitter::handle:hover {
            background-color: #ffcd39;
        }

        /* ==================== Message Box ==================== */

        QMessageBox {
            background-color: #2d2d2d;
        }

        QMessageBox QLabel {
            color: #e0e0e0;
        }

        /* ==================== Tooltip ==================== */

        QToolTip {
            background-color: #ffc107;
            color: #1a1a1a;
            border: 2px solid #1a1a1a;
            padding: 4px;
            font-weight: bold;
        }
        """
        self.setStyleSheet(style)

    # ==================== View Switching ====================

    def _switch_view(self, view_index: int) -> None:
        """Switch view"""
        self._current_view = view_index
        self._view_stack.setCurrentIndex(view_index)
        self._update_statusbar_message()

        view_names = {
            VIEW_MOTOR_CONTROL: tr("status.view_motor"),
            VIEW_MODBUS_DEBUG: tr("status.view_modbus"),
            VIEW_REGISTER_CONFIG: tr("status.view_register"),
        }
        view_name = view_names.get(view_index, "")
        logger.info(f"{tr('common.switch_to')} {view_name}")

    # ==================== Event Handling ====================

    def _on_connected(self) -> None:
        """Connection successful"""
        self._connect_action.setEnabled(False)
        self._disconnect_action.setEnabled(True)

        # Update status bar
        self._update_statusbar_message()

        # Start status update
        self._status_timer.start(100)  # 100ms refresh

        # Update panel states
        self._update_panels_enabled(True)

    def _on_disconnected(self) -> None:
        """Disconnect"""
        self._connect_action.setEnabled(True)
        self._disconnect_action.setEnabled(False)

        # Update status bar
        self._update_statusbar_message()

        # Stop status update
        self._status_timer.stop()

        # Update panel states
        self._update_panels_enabled(False)

    def _on_axis_changed(self, axis: AxisName) -> None:
        """Axis switch"""
        axis_name = tr(f"axis.{axis.value.lower()}")
        self._statusbar.showMessage(f"{tr('common.switch_to')} {axis_name}")
        self._update_status()

        # Update the debug panel's slave address
        config = self._service.get_axis_config(axis)
        self._modbus_debug_panel.update_slave_id(config.slave_id)

    def _on_parameters_applied(
        self, velocity: float, acceleration: float, deceleration: float
    ) -> None:
        """Sync to motion panel after parameters are applied"""
        self._motion_panel.update_velocity(velocity)
        logger.info(f"Parameters synced to motion panel: velocity={velocity}")

    def _on_connect(self) -> None:
        """Connect menu"""
        self._connection_panel.connect_clicked()

    def _on_disconnect(self) -> None:
        """Disconnect menu"""
        self._connection_panel.disconnect_clicked()

    def _on_enable(self) -> None:
        """Enable motor"""
        self._motion_panel.enable_clicked()

    def _on_disable(self) -> None:
        """Disable motor"""
        self._motion_panel.disable_clicked()

    def _on_stop(self) -> None:
        """Stop"""
        self._motion_panel.stop_clicked()

    def _on_quick_stop(self) -> None:
        """Emergency stop"""
        self._motion_panel.quick_stop_clicked()

    def _on_home(self) -> None:
        """Homing"""
        self._motion_panel.home_clicked()

    def _on_about(self) -> None:
        """About dialog"""
        QMessageBox.about(
            self,
            tr("about.title"),
            tr("about.content"),
        )

    def _change_language(self, lang: Language) -> None:
        """Switch language"""
        set_language(lang)

    def _on_language_changed(self) -> None:
        """Language change callback"""
        self._refresh_ui_texts()

    def _refresh_ui_texts(self) -> None:
        """Refresh all UI text"""
        # Window title
        self.setWindowTitle(tr("app.title"))

        # Menus
        self._file_menu.setTitle(tr("menu.file"))
        self._exit_action.setText(tr("menu.exit"))

        self._view_menu.setTitle(tr("menu.view"))
        self._motor_control_action.setText(tr("menu.motor_control"))
        self._modbus_debug_action.setText(tr("menu.modbus_debug"))
        self._register_config_action.setText(tr("menu.register_config"))

        self._connect_menu.setTitle(tr("menu.connect"))
        self._connect_action.setText(tr("menu.connect_action"))
        self._disconnect_action.setText(tr("menu.disconnect"))

        self._control_menu.setTitle(tr("menu.control"))
        self._enable_action.setText(tr("menu.enable"))
        self._disable_action.setText(tr("menu.disable"))
        self._stop_action.setText(tr("menu.stop"))
        self._quick_stop_action.setText(tr("menu.quick_stop"))
        self._home_action.setText(tr("menu.home"))

        self._lang_menu.setTitle(tr("menu.language"))
        self._chinese_action.setText(tr("menu.chinese"))
        self._english_action.setText(tr("menu.english"))

        self._help_menu.setTitle(tr("menu.help"))
        self._about_action.setText(tr("menu.about"))

        # Status bar
        self._update_statusbar_message()

        # Refresh each panel
        self._connection_panel.refresh_texts()
        self._axis_panel.refresh_texts()
        self._status_panel.refresh_texts()
        self._motion_panel.refresh_texts()
        self._parameter_panel.refresh_texts()
        self._modbus_debug_panel.refresh_texts()
        self._register_config_panel.refresh_texts()

    def _update_statusbar_message(self) -> None:
        """Update status bar message"""
        view_names = {
            VIEW_MOTOR_CONTROL: tr("status.view_motor"),
            VIEW_MODBUS_DEBUG: tr("status.view_modbus"),
            VIEW_REGISTER_CONFIG: tr("status.view_register"),
        }
        view_name = view_names.get(self._current_view, "")
        if self._service.is_connected:
            self._statusbar.showMessage(f"{tr('status.connected')} - {view_name}")
        else:
            self._statusbar.showMessage(f"{tr('status.ready')} - {view_name}")

    def _update_status(self) -> None:
        """Update status display"""
        if self._service.is_connected:
            self._status_panel.update_status()

    def pause_status_timer(self) -> None:
        """Pause status timer (used to avoid communication conflicts during blocking operations)"""
        if self._status_timer.isActive():
            self._status_timer.stop()
            logger.debug("Status timer paused")

    def resume_status_timer(self) -> None:
        """Resume status timer"""
        if self._service.is_connected and not self._status_timer.isActive():
            self._status_timer.start(100)
            logger.debug("Status timer resumed")

    def _update_panels_enabled(self, enabled: bool) -> None:
        """Update panel enabled state"""
        # Axis selection stays available so the target axis can be chosen before connecting
        # self._axis_panel.setEnabled(enabled)
        self._status_panel.setEnabled(enabled)
        self._motion_panel.setEnabled(enabled)
        self._parameter_panel.setEnabled(enabled)
        self._modbus_debug_panel.setEnabled(enabled)
        self._register_config_panel.setEnabled(enabled)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Window close event"""
        # Stop timer
        self._status_timer.stop()

        # Disconnect
        if self._service.is_connected:
            # Try to disable motors (ignore errors, as the device may already be disconnected)
            try:
                self._service.disable_all()
            except Exception as e:
                logger.debug(f"Failed to disable motors on close (can be ignored): {e}")

            # Disconnect serial port
            try:
                self._service.disconnect()
            except Exception as e:
                logger.debug(f"Failed to disconnect on close (can be ignored): {e}")

        event.accept()
