"""
One error box per window, and it never blocks the window

A modal box takes the keyboard: while "Move failed" was showing, Space closed
the box instead of stopping the axis. This box is non-modal, so the window's
Stop and E-stop shortcuts keep working, and there is one of it: a new error
replaces the text of the box that is open.
"""

from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QMessageBox, QWidget

from .i18n import tr


class ErrorBox:
    """Shows errors for one window"""

    def __init__(self, parent: Optional[QWidget]) -> None:
        self._parent = parent
        self._box: Optional[QMessageBox] = None

    @property
    def box(self) -> Optional[QMessageBox]:
        """The box, once an error has been shown (it is reused)"""
        return self._box

    def show(self, text: str) -> None:
        if self._box is None:
            box = QMessageBox(self._parent)
            box.setIcon(QMessageBox.Warning)
            box.setWindowTitle(tr("app.error"))
            box.setStandardButtons(QMessageBox.Ok)
            box.setWindowModality(Qt.NonModal)
            # Enter and the mouse close it. Space is Stop and Esc is E-stop,
            # also while the box has the focus.
            box.setEscapeButton(QMessageBox.NoButton)
            self._box = box
        self._box.setText(text)
        self._box.show()
        self._box.raise_()
