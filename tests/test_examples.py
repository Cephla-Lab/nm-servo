"""
The shipped examples, run as a user runs them (on the simulator)
"""

import pathlib
import subprocess
import sys

EXAMPLES = pathlib.Path(__file__).parent.parent / "examples"


def run(script, *args):
    return subprocess.run(
        [sys.executable, str(EXAMPLES / script), *args], capture_output=True, text=True, timeout=120
    )


def test_move_axis_example_runs_on_the_simulator():
    result = run("move_axis.py", "--port", "sim://", "--axis", "Y2", "--position", "30")

    assert result.returncode == 0, result.stderr[-2000:]
    assert "Y2 at 30.000 mm" in result.stdout


def test_move_axis_without_homing_runs():
    # --no-home is the user vouching for the position: it must not be refused as unhomed
    result = run(
        "move_axis.py", "--port", "sim://", "--axis", "Y2", "--position", "60", "--no-home"
    )

    assert result.returncode == 0, result.stderr[-2000:]
    assert "Y2 at 60.000 mm" in result.stdout


def test_move_axis_offers_only_axes_it_can_configure():
    # T5 is in no default table: offering it ended in "not configured"
    result = run("move_axis.py", "--port", "sim://", "--axis", "T5", "--position", "1")

    assert result.returncode == 2
    assert "invalid choice" in result.stderr


def test_basic_usage_prints_code_that_sets_its_axes_up():
    result = run("basic_usage.py")

    assert result.returncode == 0, result.stderr[-2000:]
    # Selecting an axis after connect() no longer sets it up: the examples
    # must hand the service its axes instead
    assert "axis_configs=" in result.stdout
    assert "service.current_axis = " not in result.stdout
