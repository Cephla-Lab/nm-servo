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


def test_move_axis_refuses_a_position_outside_the_stroke_before_connecting():
    # Y2's stroke ends at 109 mm. On a port that cannot be opened, a script that
    # connected first would end with a serial error (exit 1), after homing on a rig.
    result = run("move_axis.py", "--port", "no-such-port", "--axis", "Y2", "--position", "150")

    assert result.returncode == 2, result.stderr[-2000:]
    assert "outside Y2's stroke" in result.stderr


def test_stage_demo_runs_on_the_simulator():
    result = run("stage_demo.py")  # the simulator is its default port

    assert result.returncode == 0, result.stderr[-2000:]
    for line in ("X1 at 20.000 mm", "Y2 at 15.000 mm", "Z3 at 10.000 mm"):
        assert line in result.stdout
    # It shows a move outside the stroke being refused, and that the rig's own
    # stroke (50 mm in the demo, 58.5 in the table) is the one that counts
    assert "refused" in result.stdout
    assert "50" in result.stdout.split("refused", 1)[1]
