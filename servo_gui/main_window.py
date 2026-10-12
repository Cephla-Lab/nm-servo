"""
Main Window

Connection and status on the left; Motion, Registers and Modbus console tabs
on the right. Everything that talks to the drive goes through the
DriveController.
"""

import logging
from pathlib import Path
from typing import Callable, Optional

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QCloseEvent, QIcon, QKeySequence
from PyQt5.QtWidgets import (
    QAbstractSpinBox,
    QAction,
    QActionGroup,
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import __version__, i18n
from .controller import DriveController
from .i18n import Language, get_language, tr
from .views.connection import ConnectionPanel
from .views.console import ModbusConsole
from .views.motion import MotionView
from .views.registers import RegistersView
from .views.status import StatusPanel

logger = logging.getLogger(__name__)

ICON = Path(__file__).parent / "resources" / "motor_icon.png"


class MainWindow(QMainWindow):
    """Application window"""

    def __init__(
        self, controller: Optional[DriveController] = None, simulate: bool = False
    ) -> None:
        super().__init__()
        i18n.load_language()
        if controller is None:
            controller = DriveController(parent=self, simulate=simulate)
        self._c = controller
        self._c.notice.connect(self._on_notice)
        self._c.connected_changed.connect(self._update_connection_label)
        self._c.axis_changed.connect(self._update_connection_label)

        self.resize(1280, 860)
        if ICON.exists():
            self.setWindowIcon(QIcon(str(ICON)))

        self._connection_label = QLabel()
        self.statusBar().addPermanentWidget(self._connection_label)
        self._tabs: Optional[QTabWidget] = None
        self._build()

        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.focusChanged.connect(self._on_focus_changed)

    @property
    def controller(self) -> DriveController:
        return self._c

    # ------------------------------------------------------------ building

    def _build(self) -> None:
        """(Re)build menus and views; views take their state from the controller"""
        tab = self._tabs.currentIndex() if self._tabs is not None else 0
        old = self.takeCentralWidget()
        if old is not None:
            old.deleteLater()

        title = tr("app.title")
        if self._c.simulate:
            title += f" [{tr('sim.title')}]"
        self.setWindowTitle(title)

        central = QWidget()
        row = QHBoxLayout(central)
        left = QVBoxLayout()
        self.connection_panel = ConnectionPanel(self._c)
        self.status_panel = StatusPanel(self._c)
        left.addWidget(self.connection_panel)
        left.addWidget(self.status_panel)
        left.addStretch()
        row.addLayout(left, 0)

        self._tabs = QTabWidget()
        self.motion_view = MotionView(self._c)
        self.registers_view = RegistersView(self._c)
        self.console = ModbusConsole(self._c)
        self._tabs.addTab(self.motion_view, tr("tab.motion"))
        self._tabs.addTab(self.registers_view, tr("tab.registers"))
        self._tabs.addTab(self.console, tr("tab.console"))
        self._tabs.setCurrentIndex(tab)
        row.addWidget(self._tabs, 1)
        self.setCentralWidget(central)

        self._build_menus()
        self._update_connection_label()

    def _build_menus(self) -> None:
        menu_bar = self.menuBar()
        menu_bar.clear()

        file_menu = menu_bar.addMenu(tr("menu.file"))
        self._action(file_menu, tr("menu.exit"), self.close, "Ctrl+Q")

        control = menu_bar.addMenu(tr("menu.control"))
        self._action(control, tr("motion.enable"), self._c.enable, "Ctrl+E")
        self._action(control, tr("motion.disable"), self._c.disable)
        self._action(control, tr("motion.home"), self.motion_view._home, "Ctrl+H")
        control.addSeparator()
        self._stop_action = self._action(control, tr("motion.stop"), self._c.stop, "Space")
        self._action(control, tr("motion.estop"), self._c.quick_stop, "Esc")

        view = menu_bar.addMenu(tr("menu.view"))
        tabs = self._tabs
        assert tabs is not None  # built in _build() before the menus
        for i, key in enumerate(("tab.motion", "tab.registers", "tab.console")):
            self._action(
                view, tr(key), lambda _=False, i=i: tabs.setCurrentIndex(i), f"Ctrl+{i + 1}"
            )

        language = menu_bar.addMenu(tr("menu.language"))
        group = QActionGroup(self)
        for lang, label in ((Language.ENGLISH, "English"), (Language.CHINESE, "中文")):
            action = self._action(language, label, lambda _=False, lg=lang: self._set_language(lg))
            action.setCheckable(True)
            action.setChecked(get_language() == lang)
            group.addAction(action)

        if self._c.simulate:
            simulation = menu_bar.addMenu(tr("menu.simulation"))
            simulation.aboutToShow.connect(self._sync_simulation_menu)
            self._fault_action = self._action(
                simulation, tr("sim.inject_fault"), self._inject_fault
            )
            self._offline_action = self._action(simulation, tr("sim.offline"), self._toggle_offline)
            self._offline_action.setCheckable(True)
            self._sync_simulation_menu()

        help_menu = menu_bar.addMenu(tr("menu.help"))
        self._action(help_menu, tr("menu.about"), self._about)

    def _action(
        self, menu: QMenu, text: str, slot: Callable[..., object], shortcut: Optional[str] = None
    ) -> QAction:
        action = QAction(text, self)
        action.triggered.connect(slot)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        menu.addAction(action)
        return action

    # ------------------------------------------------------------ behaviour

    def _on_focus_changed(self, _old: Optional[QWidget], new: Optional[QWidget]) -> None:
        """Space means Stop, except while typing (it would swallow every space)"""
        typing = isinstance(new, (QLineEdit, QAbstractSpinBox, QPlainTextEdit, QTextEdit))
        self._stop_action.setShortcut(QKeySequence() if typing else QKeySequence(Qt.Key_Space))

    def _on_notice(self, level: str, text: str) -> None:
        if level == "error":
            QMessageBox.warning(self, tr("app.error"), text)
        else:
            self.statusBar().showMessage(text, 8000)

    def _update_connection_label(self, *_args: object) -> None:
        if self._c.is_connected:
            config = self._c.axis_config()
            text = tr("app.connected_to", axis=self._c.current_axis.value, slave=config.slave_id)
            if self._c.simulator() is not None:
                text += f" [{tr('sim.title')}]"
        else:
            text = tr("conn.disconnected")
        self._connection_label.setText(text)

    # ------------------------------------------------------------ simulation

    SIMULATED_FAULT = 0x2300  # motor overcurrent

    def _sync_simulation_menu(self) -> None:
        bus = self._c.simulator()
        slave = self._c.axis_config().slave_id
        for action in (self._fault_action, self._offline_action):
            action.setEnabled(bus is not None)
        self._offline_action.setChecked(bus is not None and not bus.drive(slave).online)

    def _inject_fault(self) -> None:
        bus = self._c.simulator()
        if bus is not None:
            bus.inject_fault(self._c.axis_config().slave_id, self.SIMULATED_FAULT)

    def _toggle_offline(self, offline: bool) -> None:
        bus = self._c.simulator()
        if bus is not None:
            bus.set_online(self._c.axis_config().slave_id, not offline)

    def _set_language(self, language: Language) -> None:
        if language != get_language():
            i18n.set_language(language)
            self._build()

    def _about(self) -> None:
        QMessageBox.about(self, tr("menu.about"), tr("app.about", version=__version__))

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._c.busy:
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
