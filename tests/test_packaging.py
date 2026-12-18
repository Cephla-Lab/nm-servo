"""
The version is written once, and the installed distribution carries it
"""

from importlib import metadata

import servo_gui
import servo_service


def test_versions_agree():
    assert servo_gui.__version__ == servo_service.__version__ == metadata.version("nm-servo")
