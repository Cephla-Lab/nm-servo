#!/usr/bin/env python3
"""
NiMotion Servo Motor Control System

Application main entry point.
"""

import logging
import sys
from pathlib import Path

# Add project root directory to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtGui import QFont, QIcon  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from app.main_window import MainWindow  # noqa: E402


def setup_logging() -> None:
    """Configure logging"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
        ],
    )


def main() -> int:
    """Main function"""
    # Configure logging
    setup_logging()
    logger = logging.getLogger(__name__)

    logger.info("Starting NiMotion Servo Motor Control System")

    # High DPI support
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    # Create application
    app = QApplication(sys.argv)  # noqa: F841 - must stay alive while widgets exist
    app.setApplicationName("NiMotion Servo")  # English name to avoid garbled text in taskbar
    app.setOrganizationName("NiMotion")
    app.setOrganizationDomain("nimotion.com")

    # Set default font (larger font for better readability)
    font = QFont("Microsoft YaHei", 12)
    app.setFont(font)

    # Set application icon
    icon_path = Path(__file__).parent / "resources" / "motor_icon.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
        logger.info(f"Application icon loaded: {icon_path}")
    else:
        logger.warning(f"Icon file does not exist: {icon_path}")

    # Create main window
    window = MainWindow()
    window.show()

    logger.info("Application started")

    # Run event loop
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
