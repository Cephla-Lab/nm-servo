"""
DriveController: drive I/O off the GUI thread, Stop reaching the moving axis
"""

import itertools
import threading
from typing import List, Tuple

import pytest

from servo_gui.controller import DriveController
from servo_gui.register_catalog import BY_NAME
from servo_service import AxisName, AxisStatus, MotorError, ServoService
from servo_service.motor_control import Registers
from servo_service.rigs import XYG321A_AXES
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

from .fakes import FakeService, connect

pytestmark = pytest.mark.usefixtures("qapp")


_urls = itertools.count()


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
    # Which axes are then disabled is for the simulator to show (see
    # test_closing_leaves_an_axis_enabled_that_was_not_seen_at_rest)
    assert service.called("disconnect")


# ---------------------------------------------------------------- the Stop target
# On the simulator: these are about where an axis really is


@pytest.fixture
def sim_controller(qtbot):  # type: ignore[no-untyped-def]
    """A DriveController on simulated X1 and Y2, connected, X1 current and enabled"""
    url = f"sim://controller{next(_urls)}"
    configs = {axis: XYG321A_AXES[axis] for axis in (AxisName.X1, AxisName.Y2)}
    bus = install_bus(url, SimulatedBus(configs.values(), time_scale=1.0))
    real = ServoService(port=url, axis_configs=configs)
    c = DriveController(real)
    c.open_port(url, 115200)
    qtbot.waitUntil(lambda: c.is_connected and not c.busy, timeout=5000)
    c.enable()
    qtbot.waitUntil(lambda: not c.busy, timeout=5000)
    yield c, real, bus
    c._poll_timer.stop()
    c.runner.wait_idle(5)
    c.runner.shutdown()
    real.disconnect()
    reset_buses()


def velocity(real: ServoService, axis: AxisName) -> float:
    return abs(real.get_velocity(axis))


def start_a_move_that_fails(  # type: ignore[no-untyped-def]
    c: DriveController, real: ServoService, monkeypatch
) -> None:
    """Move to: the axis sets off, and the command ends with an error while it travels"""
    move_to = real.move_to

    def loses_sight(  # type: ignore[no-untyped-def]
        position_mm, velocity_mm_s=None, axis=None, **_
    ):
        move_to(position_mm, velocity_mm_s, axis=axis, wait=False, require_homed=False)
        raise MotorError("lost sight of the move")

    monkeypatch.setattr(real, "move_to", loses_sight)
    assert c.move_to(150.0, 5.0)


def test_stop_target_outlives_a_failed_move(  # type: ignore[no-untyped-def]
    qtbot, sim_controller, monkeypatch
) -> None:
    c, real, _bus = sim_controller
    start_a_move_that_fails(c, real, monkeypatch)
    qtbot.waitUntil(lambda: not c.busy, timeout=5000)  # "Move failed"
    c.select_axis(AxisName.Y2)
    qtbot.waitUntil(lambda: c.current_axis == AxisName.Y2 and not c.busy, timeout=5000)

    assert velocity(real, AxisName.X1) > 0
    assert c.active_axis() == AxisName.X1  # was: Y2, the axis that is selected


def test_stop_reaches_the_moving_axis_after_another_is_selected(  # type: ignore[no-untyped-def]
    qtbot, sim_controller, monkeypatch
) -> None:
    c, real, _bus = sim_controller
    start_a_move_that_fails(c, real, monkeypatch)
    qtbot.waitUntil(lambda: not c.busy, timeout=5000)
    c.select_axis(AxisName.Y2)
    qtbot.waitUntil(lambda: c.current_axis == AxisName.Y2 and not c.busy, timeout=5000)

    c.stop()

    # was: the Stop went to Y2, and X1 ran on to its target
    qtbot.waitUntil(lambda: velocity(real, AxisName.X1) == 0, timeout=3000)
    assert real.get_position(AxisName.X1) < 140.0
    # Once it has been seen at rest, Stop is for the selected axis again
    qtbot.waitUntil(lambda: c.active_axis() == AxisName.Y2, timeout=5000)


def test_estop_reaches_every_axis(qtbot, sim_controller) -> None:  # type: ignore[no-untyped-def]
    c, real, _bus = sim_controller
    c.select_axis(AxisName.Y2)
    qtbot.waitUntil(lambda: c.current_axis == AxisName.Y2 and not c.busy, timeout=5000)
    c.enable()
    qtbot.waitUntil(lambda: not c.busy, timeout=5000)
    assert all(real.get_axis_status(a).is_enabled for a in (AxisName.X1, AxisName.Y2))

    c.quick_stop()

    # was: only the selected axis
    qtbot.waitUntil(
        lambda: not any(real.get_axis_status(a).is_enabled for a in (AxisName.X1, AxisName.Y2)),
        timeout=3000,
    )


def test_a_stop_pressed_before_the_command_starts_cancels_it(  # type: ignore[no-untyped-def]
    qtbot, controller, service: FakeService, monkeypatch
) -> None:
    connect(qtbot, controller)
    seen = notices(controller)
    gate = threading.Event()
    run = controller.runner.run

    def held(task, on_done=None, on_error=None):  # type: ignore[no-untyped-def]
        # The command thread is slow to pick the task up
        return run(lambda: (gate.wait(5), task())[1], on_done, on_error)

    monkeypatch.setattr(controller.runner, "run", held)

    assert controller.move_to(10.0, 5.0)
    controller.stop()  # Go, then Stop at once
    gate.set()
    qtbot.waitUntil(lambda: not controller.busy, timeout=3000)

    assert service.called("move_to") == []  # was: the move started after the Stop
    assert not [s for s in seen if s[0] == "error"]


def test_no_disconnect_while_jogging(qtbot, controller, service: FakeService) -> None:
    connect(qtbot, controller)
    seen = notices(controller)
    assert controller.jog_start(10.0)

    assert not controller.close_port()  # a jog counts as busy

    assert seen[-1][0] == "error"
    controller.jog_stop()


# ---------------------------------------------------------------- found by review


def test_a_silent_stop_target_does_not_blind_the_selected_axis(  # type: ignore[no-untyped-def]
    qtbot, sim_controller, monkeypatch
) -> None:
    c, real, bus = sim_controller
    start_a_move_that_fails(c, real, monkeypatch)  # X1 becomes the Stop target
    qtbot.waitUntil(lambda: not c.busy, timeout=5000)
    c.select_axis(AxisName.Y2)
    qtbot.waitUntil(lambda: c.current_axis == AxisName.Y2 and not c.busy, timeout=5000)
    shown: List[AxisStatus] = []
    c.status_updated.connect(shown.append)

    bus.set_online(1, False)  # X1 stops answering

    # was: every poll failed with X1's read, and Y2 showed nothing
    qtbot.waitUntil(lambda: len(shown) >= 5, timeout=5000)
    assert all(status.axis == AxisName.Y2 for status in shown)
    # and an axis that cannot be reached does not keep Stop from the selected one
    stopped: List[AxisName] = []
    stop = real.stop
    monkeypatch.setattr(
        real, "stop", lambda axis=None, wait=True: (stopped.append(axis), stop(axis, wait))[1]
    )
    c.stop()
    qtbot.waitUntil(lambda: AxisName.Y2 in stopped, timeout=5000)


def test_stop_reaches_the_moving_axis_after_it_missed_some_reads(  # type: ignore[no-untyped-def]
    qtbot, sim_controller, monkeypatch
) -> None:
    # A loose plug: the moving axis misses its status reads for a while and
    # answers again, still travelling, while another axis is selected
    c, real, bus = sim_controller
    start_a_move_that_fails(c, real, monkeypatch)  # X1 becomes the Stop target
    qtbot.waitUntil(lambda: not c.busy, timeout=5000)
    c.select_axis(AxisName.Y2)
    qtbot.waitUntil(lambda: c.current_axis == AxisName.Y2 and not c.busy, timeout=5000)
    shown: List[AxisStatus] = []
    c.status_updated.connect(shown.append)
    bus.set_online(1, False)
    qtbot.waitUntil(lambda: len(shown) >= 8, timeout=8000)  # more polls than it took to drop it
    bus.set_online(1, True)
    assert bus.drive(1)._velocity != 0.0

    c.stop()

    # was: X1 had been dropped as the Stop target, Stop went to Y2, and X1 ran on
    qtbot.waitUntil(lambda: bus.drive(1)._velocity == 0.0, timeout=3000)


def test_a_new_connection_forgets_the_old_stop_target(  # type: ignore[no-untyped-def]
    qtbot, sim_controller, monkeypatch
) -> None:
    c, real, _bus = sim_controller
    start_a_move_that_fails(c, real, monkeypatch)
    qtbot.waitUntil(lambda: not c.busy, timeout=5000)
    c.select_axis(AxisName.Y2)
    qtbot.waitUntil(lambda: c.current_axis == AxisName.Y2 and not c.busy, timeout=5000)
    assert c.active_axis() == AxisName.X1
    c.stop()
    qtbot.waitUntil(lambda: velocity(real, AxisName.X1) == 0, timeout=3000)

    assert c.close_port()
    qtbot.waitUntil(lambda: not c.is_connected and not c.busy, timeout=5000)

    assert c.active_axis() == AxisName.Y2  # was: still X1, across the reconnect


def test_estop_gives_every_axis_one_attempt_before_it_retries_one(  # type: ignore[no-untyped-def]
    qtbot, sim_controller, monkeypatch
) -> None:
    # The library's Stop All does that; the window used to stop the axes one
    # by one, each with its retries
    c, real, _bus = sim_controller
    c.select_axis(AxisName.Y2)  # selecting sets the axis up
    qtbot.waitUntil(lambda: c.current_axis == AxisName.Y2 and not c.busy, timeout=5000)
    calls = []
    monkeypatch.setattr(real, "quick_stop_all", lambda axes=None: calls.append(list(axes)))

    c.quick_stop()

    qtbot.waitUntil(lambda: bool(calls), timeout=3000)
    assert calls == [[AxisName.Y2, AxisName.X1]]  # the active axis first


def test_closing_leaves_an_axis_enabled_that_was_not_seen_at_rest(  # type: ignore[no-untyped-def]
    qtbot, sim_controller, monkeypatch
) -> None:
    c, real, bus = sim_controller
    c.select_axis(AxisName.Y2)  # selecting sets the axis up; X1 stays enabled
    qtbot.waitUntil(lambda: c.current_axis == AxisName.Y2 and not c.busy, timeout=5000)
    c.enable()
    qtbot.waitUntil(lambda: not c.busy, timeout=5000)
    monkeypatch.setattr(
        "servo_gui.controller.stop_and_drain", lambda service, axes, limit: [AxisName.X1]
    )
    status = Registers.STATUS_WORD.address

    c.shutdown()

    # was: every axis disabled, the holding torque of one still travelling among them
    assert bus.drive(1).read(status, 1)[0] & 0x006F == 0x0027  # X1: still Operation Enabled
    assert bus.drive(2).read(status, 1)[0] & 0x006F != 0x0027  # Y2 was at rest: disabled
