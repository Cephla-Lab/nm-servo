"""
T5 tilt bring-up entry point

    python -m servo_gui.tilt            (or `servo-tilt` after pip install ".[gui]")
    python -m servo_gui.tilt --simulate
"""

import argparse
import logging
import sys

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from .main import STYLE, install_excepthook
from .tilt_window import TiltWindow


def main() -> int:
    parser = argparse.ArgumentParser(description="NiMotion T5 tilt bring-up")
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
    app.setApplicationName("NiMotion Tilt")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)

    window = TiltWindow(simulate=args.simulate)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
