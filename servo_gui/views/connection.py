"""
Connection Panel

Serial port, baud rate, connect / disconnect, and axis selection.
"""

from typing import Dict, Optional

from PyQt5.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QWidget,
)

from servo_service import AxisName

from ..controller import DriveController
from ..i18n import tr


class ConnectionPanel(QGroupBox):
    """Port settings, connect / disconnect, axis selection"""

    BAUDRATES = [9600, 19200, 38400, 57600, 115200, 230400]

    def __init__(self, controller: DriveController, parent: Optional[QWidget] = None) -> None:
        super().__init__(tr("conn.title"), parent)
        self._c = controller

        layout = QGridLayout(self)

        layout.addWidget(QLabel(tr("conn.port")), 0, 0)
        self._port = QComboBox()
        self._port.setEditable(True)  # allow typing a port that is not listed
        self._port.setMinimumWidth(160)
        layout.addWidget(self._port, 0, 1)
        self._refresh_btn = QPushButton(tr("conn.refresh"))
        self._refresh_btn.clicked.connect(self._refresh_ports)
        layout.addWidget(self._refresh_btn, 0, 2)

        layout.addWidget(QLabel(tr("conn.baud")), 1, 0)
        self._baud = QComboBox()
        for rate in self.BAUDRATES:
            self._baud.addItem(str(rate), rate)
        self._baud.setCurrentIndex(self.BAUDRATES.index(115200))
        layout.addWidget(self._baud, 1, 1)

        buttons = QHBoxLayout()
        self._connect_btn = QPushButton(tr("conn.connect"))
        self._connect_btn.clicked.connect(self._connect)
        buttons.addWidget(self._connect_btn)
        self._disconnect_btn = QPushButton(tr("conn.disconnect"))
        self._disconnect_btn.clicked.connect(self._c.close_port)
        buttons.addWidget(self._disconnect_btn)
        layout.addLayout(buttons, 2, 0, 1, 3)

        self._state = QLabel()
        layout.addWidget(self._state, 3, 0, 1, 3)

        layout.addWidget(QLabel(tr("conn.axis")), 4, 0)
        axes = QHBoxLayout()
        self._axis_group = QButtonGroup(self)
        self._axis_buttons: Dict[AxisName, QPushButton] = {}
        for axis in self._c.axes:  # the axes the service was built with
            button = QPushButton(axis.value)
            button.setCheckable(True)
            button.clicked.connect(lambda _checked, a=axis: self._select_axis(a))
            self._axis_group.addButton(button)
            self._axis_buttons[axis] = button
            axes.addWidget(button)
        layout.addLayout(axes, 4, 1, 1, 2)

        self._axis_info = QLabel()
        self._axis_info.setWordWrap(True)
        layout.addWidget(self._axis_info, 5, 0, 1, 3)

        self._c.connected_changed.connect(self._sync)
        self._c.busy_changed.connect(self._sync)
        self._c.axis_changed.connect(self._show_axis)

        self._refresh_ports()
        self._show_axis(self._c.current_axis)
        self._sync()

    def _refresh_ports(self) -> None:
        previous = self._port.currentText()
        self._port.clear()
        for port in self._c.ports():
            self._port.addItem(port.display_name, port.device)
        index = self._port.findText(previous)
        if index >= 0:
            self._port.setCurrentIndex(index)

    def _port_name(self) -> str:
        """Selected port device, or the text typed into the box"""
        index = self._port.findText(self._port.currentText())
        if index >= 0 and self._port.itemData(index):
            return str(self._port.itemData(index))
        return self._port.currentText().strip()

    def _connect(self) -> None:
        port = self._port_name()
        if not port:
            QMessageBox.warning(self, tr("app.warning"), tr("conn.select_port"))
            return
        self._c.open_port(port, int(self._baud.currentData()))

    def _select_axis(self, axis: AxisName) -> None:
        if not self._c.select_axis(axis):
            self._show_axis(self._c.current_axis)

    def _sync(self, *_args: object) -> None:
        connected, busy = self._c.is_connected, self._c.busy
        idle = not connected and not busy
        self._connect_btn.setEnabled(idle)
        self._disconnect_btn.setEnabled(connected and not busy)
        for widget in (self._port, self._baud, self._refresh_btn):
            widget.setEnabled(idle)
        for button in self._axis_buttons.values():
            button.setEnabled(not busy)

        if connected:
            self._state.setText(tr("conn.connected"))
            self._state.setStyleSheet("color: #2e7d32; font-weight: bold;")
        elif busy:
            self._state.setText(tr("conn.connecting"))
            self._state.setStyleSheet("color: #f9a825; font-weight: bold;")
        else:
            self._state.setText(tr("conn.disconnected"))
            self._state.setStyleSheet("color: #757575;")

    def _show_axis(self, axis: AxisName) -> None:
        self._axis_buttons[axis].setChecked(True)
        config = self._c.axis_config(axis)
        brake = f" · {tr('conn.brake')}" if config.has_brake else ""
        self._axis_info.setText(
            tr(
                "conn.axis_info",
                slave=config.slave_id,
                model=config.model,
                lo=f"{config.stroke_min:g}",
                hi=f"{config.stroke_max:g}",
                unit=config.unit,
            )
            + brake
        )
