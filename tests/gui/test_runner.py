"""
DriveRunner tests
"""

import threading
from typing import Any, List

import pytest

from servo_gui.runner import DriveRunner

pytestmark = pytest.mark.usefixtures("qapp")


@pytest.fixture
def runner():  # type: ignore[no-untyped-def]
    r = DriveRunner()
    yield r
    r.shutdown()


def test_result_is_delivered_on_the_gui_thread(qtbot, runner: DriveRunner) -> None:
    seen: List[Any] = []
    worker_thread: List[threading.Thread] = []

    def task() -> int:
        worker_thread.append(threading.current_thread())
        return 42

    runner.run(task, on_done=lambda r: seen.append((r, threading.current_thread())))
    qtbot.waitUntil(lambda: bool(seen), timeout=2000)
    assert seen[0][0] == 42
    assert seen[0][1] is threading.main_thread()
    assert worker_thread[0] is not threading.main_thread()


def test_errors_go_to_on_error(qtbot, runner: DriveRunner) -> None:
    errors: List[Exception] = []

    def task() -> None:
        raise RuntimeError("no response")

    runner.run(task, on_error=errors.append)
    qtbot.waitUntil(lambda: bool(errors), timeout=2000)
    assert str(errors[0]) == "no response"
    assert not runner.busy


def test_one_command_at_a_time_but_urgent_still_runs(qtbot, runner: DriveRunner) -> None:
    release = threading.Event()
    urgent_done: List[bool] = []
    busy_states: List[bool] = []
    runner.busy_changed.connect(busy_states.append)

    assert runner.run(lambda: release.wait(5))
    assert runner.busy
    assert not runner.run(lambda: None)  # refused while busy

    runner.run_urgent(lambda: True, on_done=urgent_done.append)
    qtbot.waitUntil(lambda: bool(urgent_done), timeout=2000)
    assert runner.busy  # the command is still running

    release.set()
    qtbot.waitUntil(lambda: not runner.busy, timeout=2000)
    assert busy_states == [True, False]


def test_poll_is_skipped_while_the_previous_one_runs(qtbot, runner: DriveRunner) -> None:
    release = threading.Event()
    assert runner.poll(lambda: release.wait(5))
    assert not runner.poll(lambda: None)
    release.set()
    assert runner.wait_idle(2.0)
    assert runner.poll(lambda: None)


def test_wait_idle_waits_for_urgent_and_debug_tasks(qtbot, runner: DriveRunner) -> None:
    release = threading.Event()
    done: List[str] = []
    runner.run_urgent(lambda: release.wait(5), on_done=lambda _: done.append("urgent"))
    runner.run_debug(lambda: release.wait(5), on_done=lambda _: done.append("debug"))
    assert not runner.wait_idle(0.2)  # both still running
    release.set()
    assert runner.wait_idle(2.0)
    assert sorted(done) == ["debug", "urgent"]  # and their callbacks have run


def test_debug_tasks_run_in_order_while_a_command_runs(qtbot, runner: DriveRunner) -> None:
    release = threading.Event()
    order: List[int] = []
    runner.run(lambda: release.wait(5))
    for i in range(3):
        runner.run_debug(lambda i=i: i, on_done=order.append)
    qtbot.waitUntil(lambda: len(order) == 3, timeout=2000)
    assert order == [0, 1, 2]
    assert runner.busy
    release.set()
