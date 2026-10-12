"""
Registers View

Browse, read, write and verify drive registers of the selected axis, and save
the drive's parameters to its flash.
"""

from typing import Dict, List, Optional

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..controller import DriveController, RegisterValues
from ..i18n import is_chinese, tr
from ..register_catalog import REGISTERS, Category, RegisterInfo, expected_values

COLUMNS = ["name", "address", "index", "value", "expected", "unit", "description"]
MISMATCH = QColor("#c62828")

# (label, size, signed) for the free-address editor
TYPES = [("UINT16", 1, False), ("INT16", 1, True), ("UINT32", 2, False), ("INT32", 2, True)]


def parse_int(text: str) -> int:
    """Decimal, or hex with a 0x prefix"""
    text = text.strip().lower()
    return int(text, 16) if text.startswith(("0x", "-0x")) else int(text)


def value_range(size: int, signed: bool) -> range:
    bits = 16 * size
    return range(-(1 << (bits - 1)), 1 << (bits - 1)) if signed else range(0, 1 << bits)


class RegistersView(QWidget):
    """Register table of the selected axis"""

    def __init__(self, controller: DriveController, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._c = controller
        self._values: Dict[str, int] = {}
        self._expected: Dict[str, int] = {}
        self._io_widgets: List[QWidget] = []

        layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel(tr("regs.category")))
        self._category = QComboBox()
        self._category.addItem(tr("regs.all"), None)
        for category in Category:
            self._category.addItem(tr(f"regs.cat.{category.value}"), category)
        self._category.currentIndexChanged.connect(self._fill_table)
        toolbar.addWidget(self._category)
        for key, slot in (
            ("regs.read", self._read_shown),
            ("regs.verify", self._verify),
            ("regs.save", self._save),
        ):
            button = QPushButton(tr(key))
            button.setToolTip(tr(f"{key}_tip"))
            button.clicked.connect(slot)
            toolbar.addWidget(button)
            self._io_widgets.append(button)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        self._table = QTableWidget(0, len(COLUMNS))
        self._table.setHorizontalHeaderLabels([tr(f"regs.col.{c}") for c in COLUMNS])
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(len(COLUMNS) - 1, QHeaderView.Stretch)
        self._table.itemSelectionChanged.connect(self._on_selection)
        layout.addWidget(self._table)

        edit_row = QHBoxLayout()
        self._selected = QLabel(tr("regs.none_selected"))
        edit_row.addWidget(self._selected)
        self._new_value = QLineEdit()
        self._new_value.setPlaceholderText(tr("regs.value_hint"))
        self._new_value.returnPressed.connect(self._write_selected)
        edit_row.addWidget(self._new_value)
        self._write_btn = QPushButton(tr("regs.write"))
        self._write_btn.clicked.connect(self._write_selected)
        edit_row.addWidget(self._write_btn)
        layout.addLayout(edit_row)

        layout.addWidget(self._build_free_editor())

        self._c.connected_changed.connect(self._sync)
        self._c.axis_changed.connect(self._on_axis_changed)
        self._on_axis_changed()
        self._sync()

    def _build_free_editor(self) -> QGroupBox:
        group = QGroupBox(tr("regs.free"))
        grid = QGridLayout(group)
        grid.addWidget(QLabel(tr("regs.address")), 0, 0)
        self._free_address = QLineEdit()
        self._free_address.setPlaceholderText("0x0381")
        grid.addWidget(self._free_address, 0, 1)
        self._free_type = QComboBox()
        for label, size, signed in TYPES:
            self._free_type.addItem(label, (size, signed))
        grid.addWidget(self._free_type, 0, 2)
        self._free_value = QLineEdit()
        self._free_value.setPlaceholderText(tr("regs.value_hint"))
        grid.addWidget(self._free_value, 0, 3)
        read = QPushButton(tr("regs.read_one"))
        read.clicked.connect(self._free_read)
        grid.addWidget(read, 0, 4)
        write = QPushButton(tr("regs.write"))
        write.clicked.connect(self._free_write)
        grid.addWidget(write, 0, 5)
        self._free_result = QLabel()
        self._free_result.setTextInteractionFlags(Qt.TextSelectableByMouse)
        grid.addWidget(self._free_result, 1, 0, 1, 6)
        self._io_widgets += [read, write, self._write_btn]
        return group

    # ------------------------------------------------------------ table

    def _shown_registers(self) -> List[RegisterInfo]:
        category = self._category.currentData()
        return [r for r in REGISTERS if category is None or r.category == category]

    def _fill_table(self, *_args: object) -> None:
        registers = self._shown_registers()
        self._table.setRowCount(len(registers))
        for row, reg in enumerate(registers):
            description = reg.description_zh if is_chinese() else reg.description_en
            if reg.critical:
                description = "⚠ " + description
            cells = [
                reg.name,
                f"0x{reg.address:04X}",
                reg.index,
                self._format(self._values.get(reg.name)),
                self._format(self._expected.get(reg.name)),
                reg.unit,
                description,
            ]
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setData(Qt.UserRole, reg)
                if COLUMNS[column] in ("value", "expected", "address"):
                    item.setTextAlignment(int(Qt.AlignRight | Qt.AlignVCenter))
                self._table.setItem(row, column, item)
            self._mark(row, reg)

    def _mark(self, row: int, reg: RegisterInfo) -> None:
        value, expected = self._values.get(reg.name), self._expected.get(reg.name)
        bad = value is not None and expected is not None and value != expected
        item = self._table.item(row, COLUMNS.index("value"))
        if item is None:
            return
        item.setForeground(MISMATCH if bad else self._table.palette().text().color())
        item.setToolTip(tr("regs.mismatch") if bad else "")

    @staticmethod
    def _format(value: Optional[int]) -> str:
        return "" if value is None else str(value)

    def _selected_register(self) -> Optional[RegisterInfo]:
        items = self._table.selectedItems()
        return items[0].data(Qt.UserRole) if items else None

    def _on_selection(self) -> None:
        reg = self._selected_register()
        if reg is None:
            self._selected.setText(tr("regs.none_selected"))
            return
        self._selected.setText(f"{reg.name} (0x{reg.address:04X}, {reg.access})")
        self._write_btn.setEnabled(self._c.is_connected and reg.access == "RW")

    def _on_axis_changed(self, *_args: object) -> None:
        self._values.clear()
        self._expected = expected_values(self._c.axis_config())
        self._fill_table()

    def _sync(self, *_args: object) -> None:
        for widget in self._io_widgets:
            widget.setEnabled(self._c.is_connected)
        if not self._c.is_connected:
            self._values.clear()
            self._fill_table()

    def _show_values(self, values: RegisterValues) -> None:
        for reg, value in values:
            self._values[reg.name] = value
        self._fill_table()

    # ------------------------------------------------------------ actions

    def _read_shown(self) -> None:
        self._c.read_registers(self._shown_registers(), self._show_values)

    def _verify(self) -> None:
        """Compare with what the axis configuration writes to the drive"""
        registers = [r for r in REGISTERS if r.name in self._expected]

        def report(values: RegisterValues) -> None:
            self._show_values(values)
            bad = [
                f"{reg.name}: {value} ({tr('regs.col.expected')} {self._expected[reg.name]})"
                for reg, value in values
                if value != self._expected[reg.name]
            ]
            if bad:
                QMessageBox.warning(
                    self, tr("regs.verify"), tr("regs.verify_bad") + "\n\n" + "\n".join(bad)
                )
            else:
                QMessageBox.information(self, tr("regs.verify"), tr("regs.verify_ok"))

        self._c.read_registers(registers, report)

    def _save(self) -> None:
        reply = QMessageBox.question(
            self,
            tr("app.confirm"),
            tr("regs.save_confirm", axis=self._c.current_axis.value),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self._c.save_parameters()

    def _write_selected(self) -> None:
        reg = self._selected_register()
        if reg is None or reg.access != "RW":
            return
        value = self._parse_value(self._new_value.text(), reg.size, reg.signed)
        if value is None:
            return
        if reg.critical:
            reply = QMessageBox.warning(
                self,
                tr("app.confirm"),
                tr("regs.critical_confirm", name=reg.name, value=value),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return

        def written(actual: int) -> None:
            self._show_values([(reg, actual)])
            if actual != value:
                QMessageBox.warning(
                    self, tr("regs.write"), tr("regs.readback_differs", value=actual)
                )

        self._c.write_register(reg, value, written)

    def _free_register(self) -> Optional[RegisterInfo]:
        try:
            address = int(self._free_address.text().strip().lower().removeprefix("0x"), 16)
        except ValueError:
            QMessageBox.warning(self, tr("app.warning"), tr("regs.bad_address"))
            return None
        size, signed = self._free_type.currentData()
        return RegisterInfo(
            f"0x{address:04X}", address, "", size, "RW", signed, Category.CONTROL, "", ""
        )

    def _free_read(self) -> None:
        reg = self._free_register()
        if reg is not None:
            self._c.read_registers(
                [reg], lambda values: self._show_free(values[0][0], values[0][1])
            )

    def _free_write(self) -> None:
        reg = self._free_register()
        if reg is None:
            return
        value = self._parse_value(self._free_value.text(), reg.size, reg.signed)
        if value is not None:
            self._c.write_register(reg, value, lambda actual: self._show_free(reg, actual))

    def _show_free(self, reg: RegisterInfo, value: int) -> None:
        width = 4 * reg.size
        raw = value & ((1 << (16 * reg.size)) - 1)
        self._free_result.setText(f"{reg.name} = {value}  (0x{raw:0{width}X})")

    def _parse_value(self, text: str, size: int, signed: bool) -> Optional[int]:
        try:
            value = parse_int(text)
        except ValueError:
            QMessageBox.warning(self, tr("app.warning"), tr("regs.bad_value"))
            return None
        if value not in value_range(size, signed):
            QMessageBox.warning(self, tr("app.warning"), tr("regs.out_of_range"))
            return None
        return value
