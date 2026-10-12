"""
DriveController: drive I/O off the GUI thread, Stop reaching the moving axis
"""

from typing import List, Tuple

import pytest

from servo_gui.controller import DriveController
from servo_gui.register_catalog import BY_NAME
from servo_service import AxisName, AxisStatus, MotorError

from .fakes import FakeService, connect

pytestmark = pytest.mark.usefixtures("qapp")


def notices(controller: DriveController) -> List[Tuple[str, str]]:
    seen: List[Tuple[str, str]] = []
    controller.notice.connect(lambda level, text: seen.append((level, text)))
    return seen


def test_connect_runs_on_the_command_thread(qtbot, controller, service: FakeService) -> None:
    changes: List[bool] = []
    controller.connected_changed.connect(changes.append)
    connect(qtbot, controller)
    assert changes == [True]
    ((_, _, thread),) = service.called("connect")
    assert thread.startswith("drive-command")


def test_status_is_polled_in_the_background(qtbot, controller, service: FakeService) -> None:
    statuses: List[AxisStatus] = []
    controller.status_updated.connect(statuses.append)
    connect(qtbot, controller)
    qtbot.waitUntil(lambda: len(statuses) >= 2, timeout=3000)
    assert statuses[0].position_mm == 12.5
    assert all(t.startswith("drive-poll") for _, _, t in service.called("status"))


def test_poll_failure_is_reported(qtbot, controller, service: FakeService) -> None:
    failures: List[str] = []
    controller.status_failed.connect(failures.append)
    connect(qtbot, controller)
    service.status_fails = True
    qtbot.waitUntil(lambda: bool(failures), timeout=3000)
    assert "did not respond" in failures[0]


def test_one_command_at_a_time(qtbot, controller, service: FakeService) -> None:
    seen = notices(controller)
    connect(qtbot, controller)
    assert controller.home()
    qtbot.waitUntil(lambda: bool(service.called("home")), timeout=3000)
    assert not controller.enable()
    assert ("error", "A drive command is still running.") in seen
    service.release.set()
    qtbot.waitUntil(lambda: not controller.busy, timeout=3000)


def test_stop_reaches_the_moving_axis_and_ends_the_command(
    qtbot, controller, service: FakeService
) -> None:
    seen = notices(controller)
    connect(qtbot, controller)
    controller.home()
    qtbot.waitUntil(lambda: bool(service.called("home")), timeout=3000)

    controller.stop()
    qtbot.waitUntil(lambda: not controller.busy, timeout=3000)

    ((_, axis, thread),) = service.called("stop")
    assert axis == AxisName.Z4
    assert thread.startswith("drive-urgent")
    assert not [s for s in seen if s[0] == "error"]  # an interrupted move is not an error


def test_jog_start_and_stop_run_in_order(qtbot, controller, service: FakeService) -> None:
    connect(qtbot, controller)
    assert controller.jog_start(10.0)
    controller.jog_stop()
    qtbot.waitUntil(lambda: bool(service.called("stop")), timeout=3000)
    names = [c[0] for c in service.calls if c[0] in ("jog", "stop")]
    assert names == ["jog", "stop"]
    assert all(c[2].startswith("drive-urgent") for c in service.calls if c[0] in ("jog", "stop"))


def test_no_jog_while_a_command_runs(qtbot, controller, service: FakeService) -> None:
    connect(qtbot, controller)
    controller.home()
    qtbot.waitUntil(lambda: controller.busy, timeout=3000)
    assert not controller.jog_start(10.0)
    service.release.set()


def test_registers_can_be_read_while_a_command_runs(
    qtbot, controller, service: FakeService
) -> None:
    connect(qtbot, controller)
    service.client.registers[BY_NAME["STATUS_WORD"].address] = 0x0637
    service.client.registers[BY_NAME["POSITION_ACTUAL"].address] = -1000
    controller.home()
    qtbot.waitUntil(lambda: controller.busy, timeout=3000)

    results = []
    controller.read_registers([BY_NAME["STATUS_WORD"], BY_NAME["POSITION_ACTUAL"]], results.append)
    qtbot.waitUntil(lambda: bool(results), timeout=3000)
    assert [(reg.name, value) for reg, value in results[0]] == [
        ("STATUS_WORD", 0x0637),
        ("POSITION_ACTUAL", -1000),
    ]
    service.release.set()


def test_select_axis(qtbot, controller, service: FakeService) -> None:
    axes: List[AxisName] = []
    controller.axis_changed.connect(axes.append)
    controller.select_axis(AxisName.Y2)  # offline: immediate
    assert controller.current_axis == AxisName.Y2
    connect(qtbot, controller)
    controller.select_axis(AxisName.Z3)  # online: checked on the command thread
    qtbot.waitUntil(lambda: controller.current_axis == AxisName.Z3, timeout=3000)
    qtbot.waitUntil(lambda: axes == [AxisName.Y2, AxisName.Z3], timeout=3000)


def test_failed_axis_switch_keeps_the_axis(qtbot, controller, service: FakeService) -> None:
    connect(qtbot, controller)
    start = controller.current_axis
    assert start != AxisName.Z3
    axes: List[AxisName] = []
    controller.axis_changed.connect(axes.append)
    seen = notices(controller)
    service.switch_error = MotorError("Drive at slave 3 kept 6083h (ProfileAcceleration) = 500000")
    controller.select_axis(AxisName.Z3)
    qtbot.waitUntil(lambda: bool(axes), timeout=3000)
    assert axes == [start]  # the views go back to the axis still in use
    assert controller.current_axis == start
    assert seen[-1][0] == "error" and "6083h" in seen[-1][1]


def test_shutdown_stops_a_running_command(qtbot, controller, service: FakeService) -> None:
    connect(qtbot, controller)
    controller.home()
    qtbot.waitUntil(lambda: bool(service.called("home")), timeout=3000)
    controller.shutdown(stop_motion=True)
    assert service.called("stop")
    assert service.called("disable_all")
    assert service.called("disconnect")
