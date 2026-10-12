"""
3-axis stage GUI entry point

    python -m servo_gui.stage            (or `servo-stage` after pip install ".[gui]")
    python -m servo_gui.stage --simulate
"""

import argparse
import logging
import sys

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from .main import STYLE, install_excepthook
from .stage_window import StageWindow

STAGE_STYLE = (
    STYLE
    + """
QLabel#position {
    font-family: Consolas, "Courier New", monospace; font-size: 20pt; font-weight: bold;
}
"""
)


def main() -> int:
    parser = argparse.ArgumentParser(description="NiMotion 3-axis stage control")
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
    app.setApplicationName("NiMotion Stage")
    app.setStyle("Fusion")
    app.setStyleSheet(STAGE_STYLE)

    window = StageWindow(simulate=args.simulate)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
