"""
Scripts in bench/ are run by a person at a rig. Here they only ever meet the
simulator.
"""

import pathlib
import subprocess
import sys

BENCH = pathlib.Path(__file__).parent.parent / "bench"


def run(script, *args):
    return subprocess.run(
        [sys.executable, str(BENCH / script), *args], capture_output=True, text=True, timeout=60
    )


def test_reply_time_reports_on_the_simulator():
    result = run("reply_time.py", "--port", "sim://", "--axis", "Y2", "--count", "50")

    assert result.returncode == 0, result.stderr
    assert "50 replies, 0 errors" in result.stdout
    for column in ("min", "median", "99%", "max"):
        assert column in result.stdout


def test_reply_time_needs_port_and_axis():
    result = run("reply_time.py")

    assert result.returncode == 2
    assert "--port" in result.stderr and "--axis" in result.stderr
