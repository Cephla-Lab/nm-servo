"""
Scripts in bench/ are run by a person at a rig. Here they only ever meet the
simulator.
"""

import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).parent.parent
BENCH = ROOT / "bench"
SCRIPTS = sorted(path.name for path in BENCH.glob("*.py"))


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


def test_limit_switches_reports_on_the_simulator():
    result = run("limit_switches.py", "--port", "sim://", "--axis", "Y2")

    assert result.returncode == 0, result.stderr
    # The drive beside the configuration: this one was never set up (the
    # script does not write), and Y2's table has DI2 and DI3 as the limits
    assert "DI2  function 0 (configured 15)" in result.stdout
    assert "DI3  function 0 (configured 14)" in result.stdout
    assert "60FDh" in result.stdout


def test_limit_switches_watches_for_a_while():
    result = run("limit_switches.py", "--port", "sim://", "--axis", "Y2", "--watch", "0.3")

    assert result.returncode == 0, result.stderr
    assert "watching" in result.stdout


def test_alarm_history_reports_on_the_simulator():
    result = run("alarm_history.py", "--port", "sim://", "--axis", "Y2")

    assert result.returncode == 0, result.stderr
    assert "603Fh" in result.stdout and "1003h" in result.stdout


def test_monitor_reports_on_the_simulator():
    result = run("monitor.py", "--port", "sim://", "--axis", "X1", "--seconds", "0.3")

    assert result.returncode == 0, result.stderr
    # In the axis' own units: X1 starts at mid-stroke
    assert "100.250 mm" in result.stdout
    assert "0.00 mm/s" in result.stdout and "-0.00" not in result.stdout


def test_there_are_bench_scripts():
    assert SCRIPTS == ["alarm_history.py", "limit_switches.py", "monitor.py", "reply_time.py"]


@pytest.mark.parametrize("script", SCRIPTS)
def test_bench_scripts_need_port_and_axis(script):
    result = run(script)

    assert result.returncode == 2
    assert "--port" in result.stderr and "--axis" in result.stderr


@pytest.mark.parametrize("script", SCRIPTS)
def test_bench_scripts_never_write(script):
    # Nothing in bench/ changes a drive: no write, no enable, no motion
    writes = re.compile(r"\.(write_\w*|save_parameters|enable|home|move_\w*|jog|set_\w*)\(")
    source = (BENCH / script).read_text(encoding="utf-8")

    assert writes.findall(source) == []


def test_no_hardware_script_under_tests():
    # Scripts that move motors were kept beside the tests; pytest must never meet one
    assert not (ROOT / "tests" / "integration").exists()
    assert not (ROOT / "tools" / "realtime_monitor.py").exists()


def test_bench_scripts_disconnect_without_a_halt():
    # ServoService.disconnect() halts the enabled axes by default: a write
    for path in sorted(BENCH.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        assert source.count(".disconnect(") == source.count(".disconnect(halt=False)"), path.name


@pytest.mark.parametrize(
    "script, extra",
    [
        ("reply_time.py", ("--count", "5")),
        ("limit_switches.py", ()),
        ("alarm_history.py", ()),
        ("monitor.py", ("--seconds", "0.2")),
    ],
)
def test_the_tilt_axis_can_be_named(script, extra):
    # T5 is in no default table: was "Axis T5 is not configured", before the port was opened
    result = run(script, "--port", "sim://", "--axis", "T5", *extra)

    assert result.returncode == 0, result.stderr
