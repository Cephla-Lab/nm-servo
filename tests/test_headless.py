"""
The library must stay usable without Qt (the ISS instrument runs it headless)
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_servo_service_does_not_import_qt() -> None:
    code = (
        "import sys; import servo_service; "
        "from servo_service.high_level_api.servo_service import ServoService; "
        "qt = sorted(m for m in sys.modules if m.startswith(('PyQt', 'PySide')));"
        "print(qt); sys.exit(1 if qt else 0)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stdout + result.stderr
