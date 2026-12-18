"""
GUI entry point

    python -m servo_gui          (or `servo-motor-control` after pip install ".[gui]")
    python -m servo_gui --simulate     simulated drives instead of hardware
"""

import argparse
import logging
import sys

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from .error_box import ErrorBox
from .main_window import MainWindow

STYLE = """
QLabel[role="value"] { font-family: Consolas, "Courier New", monospace; font-size: 11pt; }
QPushButton#estop { background: #c62828; color: white; font-weight: bold; padding: 6px 14px; }
QPushButton#estop:disabled { background: #e0a0a0; }
QPushButton#stop { background: #f9a825; font-weight: bold; padding: 6px 14px; }
QPushButton#stop:disabled { background: #f0dca0; }
"""


def install_excepthook() -> None:
    """
    Log and report unhandled exceptions. PyQt5 otherwise aborts the whole
    application when a slot raises, leaving a moving axis without its GUI.
    """
    logger = logging.getLogger(__name__)
    box = ErrorBox(None)  # non-modal: the window must stay usable to stop the axis

    def hook(exc_type, exc, tb) -> None:  # type: ignore[no-untyped-def]
        logger.critical("Unhandled exception", exc_info=(exc_type, exc, tb))
        if QApplication.instance() is not None:
            box.show(f"{exc_type.__name__}: {exc}")

    sys.excepthook = hook


def main() -> int:
    parser = argparse.ArgumentParser(description="NiMotion servo control")
    parser.add_argument(
        "--simulate",
        action="store_true",
        help='offer simulated drives as the port "sim://" (no hardware needed)',
    )
    args, qt_args = parser.parse_known_args()

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    install_excepthook()

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv[:1] + qt_args)
    app.setApplicationName("NiMotion Servo")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)

    window = MainWindow(simulate=args.simulate)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
