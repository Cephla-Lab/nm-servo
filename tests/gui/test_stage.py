"""
3-axis stage window and controller, on simulated drives
"""

import dataclasses
import itertools
import threading
import time
from typing import Dict, List, Tuple

import pytest
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QDoubleSpinBox

from servo_gui.stage_controller import STAGE_AXES, StageController
from servo_gui.stage_window import StageWindow
from servo_service import AxisName, AxisStatus, ServoService
from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
from servo_service.motor_control.registers import Registers as R
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

pytestmark = pytest.mark.usefixtures("qapp")

X1, Y2, Z3 = AxisName.X1, AxisName.Y2, AxisName.Z3
_urls = itertools.count()


def make_controller(qtbot, offline=(), homed=True, time_scale=20.0):  # type: ignore[no-untyped-def]
    """
    homed=True marks the axes that answer homed without running a homing, so
    that a test about something else can move at once from mid-stroke
    """
    url = f"sim://stage{next(_urls)}"
    bus = SimulatedBus([DEFAULT_AXIS_CONFIGS[a] for a in STAGE_AXES], time_scale=time_scale)
    for axis in offline:
        bus.set_online(DEFAULT_AXIS_CONFIGS[axis].slave_id, False)
    install_bus(url, bus)
    c = StageController(simulate=True)
    statuses: Dict[AxisName, AxisStatus] = {}
    c.status_updated.connect(lambda s: statuses.__setitem__(s.axis, s))
    notices: List[Tuple[str, str]] = []
    c.notice.connect(lambda level, text: notices.append((level, text)))
    assert c.open_port(url)
    qtbot.waitUntil(lambda: c.is_connected and not c.any_busy, timeout=15000)
    if homed:
        for axis in STAGE_AXES:
            if c.is_online(axis):
                c._service.get_motor(axis)._mark_homed()
    return c, statuses, notices, bus


@pytest.fixture
def stage(qtbot):  # type: ignore[no-untyped-def]
    c, statuses, notices, _bus = make_controller(qtbot)
    yield c, statuses, notices
    c.shutdown(stop_motion=False)
    reset_buses()


def idle(qtbot, c: StageController, timeout: int = 20000) -> None:  # type: ignore[no-untyped-def]
    qtbot.waitUntil(lambda: not c.any_busy, timeout=timeout)


def near(statuses, axis, mm):  # type: ignore[no-untyped-def]
    return axis in statuses and abs(statuses[axis].position_mm - mm) < 1e-2


def enabled(statuses, axis):  # type: ignore[no-untyped-def]
    return axis in statuses and statuses[axis].is_enabled


def test_connects_every_axis(stage) -> None:  # type: ignore[no-untyped-def]
    c, _statuses, notices = stage
    assert all(c.is_online(a) for a in STAGE_AXES)
    assert not [n for n in notices if n[0] == "error"]


def test_missing_axis_is_reported(qtbot) -> None:  # type: ignore[no-untyped-def]
    c, _statuses, notices, _bus = make_controller(qtbot, offline=(Z3,))
    try:
        assert c.is_online(X1) and c.is_online(Y2)
        assert not c.is_online(Z3)
        assert any("Z3" in text for level, text in notices if level == "error")
        assert not c.home(Z3)
    finally:
        c.shutdown(stop_motion=False)
        reset_buses()


def test_axis_with_rejected_parameters_stays_offline(qtbot) -> None:  # type: ignore[no-untyped-def]
    url = f"sim://stage{next(_urls)}"
    install_bus(url, SimulatedBus([DEFAULT_AXIS_CONFIGS[a] for a in STAGE_AXES], time_scale=20.0))
    configs = {a: DEFAULT_AXIS_CONFIGS[a] for a in STAGE_AXES}
    # a limit below the profile: the drive caps 6083h, so X1's parameters do not check out
    configs[X1] = dataclasses.replace(configs[X1], max_acceleration=300.0)
    c = StageController(service=ServoService(axis_configs=configs), simulate=True)
    notices: List[Tuple[str, str]] = []
    c.notice.connect(lambda level, text: notices.append((level, text)))
    try:
        assert c.open_port(url)
        qtbot.waitUntil(lambda: c.is_connected and not c.any_busy, timeout=15000)
        assert c.is_online(Y2) and c.is_online(Z3)
        assert not c.is_online(X1)
        errors = [text for level, text in notices if level == "error"]
        assert len(errors) == 1 and "X1" in errors[0] and "6083h" in errors[0]
    finally:
        c.shutdown(stop_motion=False)
        reset_buses()


def test_axes_move_at_the_same_time(qtbot, stage) -> None:  # type: ignore[no-untyped-def]
    c, statuses, _notices = stage
    c.enable_all()
    idle(qtbot, c)
    assert c.move_to(X1, 50.0, 40.0)
    assert c.move_to(Y2, 40.0, 40.0)
    assert c.is_busy(X1) and c.is_busy(Y2)  # both running at once
    assert not c.move_to(X1, 10.0, 40.0)  # one command per axis
    idle(qtbot, c)
    qtbot.waitUntil(
        lambda: near(statuses, X1, 50.0) and near(statuses, Y2, 40.0),
        timeout=5000,
    )


def test_home_all_homes_z_first(qtbot, stage) -> None:  # type: ignore[no-untyped-def]
    c, statuses, _notices = stage
    started: List[AxisName] = []
    c.busy_changed.connect(lambda axis, busy: busy and started.append(axis))
    c.enable_all()
    idle(qtbot, c)
    started.clear()
    assert c.home_all()
    qtbot.waitUntil(lambda: len(started) == 3, timeout=20000)
    idle(qtbot, c)
    assert started[0] == Z3
    assert set(started[1:]) == {X1, Y2}
    qtbot.waitUntil(
        lambda: all(a in statuses and statuses[a].is_homed for a in STAGE_AXES), timeout=20000
    )


def test_stop_all_ends_running_moves(qtbot, stage) -> None:  # type: ignore[no-untyped-def]
    c, statuses, _notices = stage
    c.enable_all()
    idle(qtbot, c)
    # long, slow moves (simulated time runs 20x): several real seconds each
    c.move_to(X1, 195.0, 2.0)  # from mid-stroke (100 mm)
    c.move_to(Y2, 100.0, 2.0)  # from mid-stroke (51 mm)
    # Both under way, as the poll sees them: is_busy is true from the moment a
    # move is queued, before its thread has sent anything
    qtbot.waitUntil(
        lambda: all(a in statuses and abs(statuses[a].velocity_mm_s) > 1e-6 for a in (X1, Y2)),
        timeout=20000,
    )
    assert c.is_busy(X1) and c.is_busy(Y2)
    c.stop_all()
    idle(qtbot, c, timeout=20000)
    qtbot.waitUntil(
        lambda: all(a in statuses and abs(statuses[a].velocity_mm_s) < 1e-6 for a in (X1, Y2)),
        timeout=20000,
    )
    assert statuses[X1].position_mm < 190.0
    assert statuses[Y2].position_mm < 95.0


def test_estop_all_disables_every_axis(qtbot, stage) -> None:  # type: ignore[no-untyped-def]
    c, statuses, _notices = stage
    c.enable_all()
    idle(qtbot, c)
    qtbot.waitUntil(lambda: all(enabled(statuses, a) for a in STAGE_AXES), timeout=5000)
    c.quick_stop_all()
    qtbot.waitUntil(lambda: not any(enabled(statuses, a) for a in STAGE_AXES), timeout=5000)


def test_jog_moves_and_stops(qtbot, stage) -> None:  # type: ignore[no-untyped-def]
    c, statuses, _notices = stage
    c.enable(Y2)
    idle(qtbot, c)
    qtbot.waitUntil(lambda: Y2 in statuses, timeout=5000)
    start = statuses[Y2].position_mm
    assert c.jog_start(Y2, 10.0)
    qtbot.wait(400)
    c.jog_stop(Y2)
    qtbot.wait(600)
    moved = statuses[Y2].position_mm
    qtbot.wait(400)
    assert moved > start + 0.5
    assert abs(statuses[Y2].position_mm - moved) < 1e-3  # stopped


def test_window_has_a_panel_per_axis(qtbot, stage) -> None:  # type: ignore[no-untyped-def]
    c, _statuses, _notices = stage
    w = StageWindow(c)
    qtbot.addWidget(w)
    w.show()
    assert list(w.panels) == list(STAGE_AXES)
    assert "[Simulation]" in w.windowTitle()
    assert w.panels[X1].home_btn.isEnabled()
    spin = w.panels[X1].findChild(QDoubleSpinBox)
    spin.setFocus()
    qtbot.waitUntil(lambda: not w._stop_shortcut.isEnabled(), timeout=2000)


def test_closing_while_jogging_stops_the_axis_before_disconnecting(
    qtbot, dialogs, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    c, _statuses, notices, bus = make_controller(qtbot)
    real_stop = c.service.stop

    def stop(*args, **kwargs):  # type: ignore[no-untyped-def]
        time.sleep(0.05)  # on a real bus each request takes milliseconds; here none
        return real_stop(*args, **kwargs)

    monkeypatch.setattr(c.service, "stop", stop)
    try:
        w = StageWindow(c)
        qtbot.addWidget(w)
        w.show()
        c.enable(Y2)
        idle(qtbot, c)
        slave = DEFAULT_AXIS_CONFIGS[Y2].slave_id

        def position() -> int:
            return bus.drive(slave).position()  # bus.drive() advances it to now

        start = position()
        assert c.jog_start(Y2, 1.0)  # slow: ~2.5 s to the stroke end (time runs 20x)
        qtbot.wait(300)
        assert position() != start
        w.close()  # no command is running, so nothing used to wait for the stop
        assert not c.is_connected
        qtbot.wait(100)
        stopped_at = position()
        qtbot.wait(300)
        assert position() == stopped_at  # the stop reached the drive
        assert not [d for d in dialogs if d[0] != "information"]
        assert not [n for n in notices if n[0] == "error"]
    finally:
        c.shutdown(stop_motion=False)
        reset_buses()


def test_go_is_disabled_until_homed(qtbot) -> None:  # type: ignore[no-untyped-def]
    c, statuses, _notices, _bus = make_controller(qtbot, homed=False)
    try:
        w = StageWindow(c)
        qtbot.addWidget(w)
        panel = w.panels[Y2]
        creep = DEFAULT_AXIS_CONFIGS[Y2].homing_velocity_high
        qtbot.waitUntil(lambda: Y2 in statuses, timeout=5000)

        assert panel.home_btn.isEnabled()
        assert not panel.go_btn.isEnabled()
        assert panel.jog_speed.maximum() == creep

        c.enable(Y2)
        idle(qtbot, c)
        assert c.home(Y2)
        idle(qtbot, c)
        qtbot.waitUntil(lambda: panel.go_btn.isEnabled(), timeout=5000)
        assert panel.jog_speed.maximum() == DEFAULT_AXIS_CONFIGS[Y2].max_velocity
    finally:
        c.shutdown(stop_motion=False)
        reset_buses()


def test_stage_home_all_refuses_when_z_is_offline(qtbot) -> None:  # type: ignore[no-untyped-def]
    c, _statuses, notices, _bus = make_controller(qtbot, offline=(Z3,), homed=False)
    try:
        c.enable_all()
        idle(qtbot, c)
        notices.clear()

        assert not c.home_all()  # was: X and Y homed together, with Z still down

        assert not c.is_busy(X1) and not c.is_busy(Y2)
        assert notices and notices[-1][0] == "error" and "Z3" in notices[-1][1]
    finally:
        c.shutdown(stop_motion=False)
        reset_buses()


@pytest.fixture
def stage_and_bus(qtbot):  # type: ignore[no-untyped-def]
    c, statuses, notices, bus = make_controller(qtbot)
    yield c, statuses, notices, bus
    c.shutdown(stop_motion=False)
    reset_buses()


def test_a_silent_axis_goes_offline(qtbot, stage_and_bus) -> None:  # type: ignore[no-untyped-def]
    c, _statuses, notices, bus = stage_and_bus
    assert c.is_online(X1)

    bus.set_online(1, False)

    # was: online for ever, every poll and every Stop All paying its retries
    qtbot.waitUntil(lambda: not c.is_online(X1), timeout=3000)
    assert c.is_online(Y2) and c.is_online(Z3)
    assert any(level == "error" and "X1" in text for level, text in notices)


def test_stop_all_is_fast_with_a_silent_axis(  # type: ignore[no-untyped-def]
    qtbot, stage_and_bus
) -> None:
    c, statuses, _notices, bus = stage_and_bus
    bus.set_online(1, False)
    qtbot.waitUntil(lambda: not c.is_online(X1), timeout=3000)
    c.enable(Y2)
    idle(qtbot, c)
    # Slowly: at 20 mm/s the simulated axis could reach the end of its stroke
    # before the first status arrived, the silent axis' polls being in the way
    assert c.jog_start(Y2, 2.0)
    qtbot.waitUntil(lambda: abs(statuses[Y2].velocity_mm_s) > 1e-6, timeout=5000)

    c.stop_all()

    qtbot.waitUntil(lambda: abs(statuses[Y2].velocity_mm_s) < 1e-6, timeout=1000)


def test_an_axis_comes_back(qtbot, stage_and_bus) -> None:  # type: ignore[no-untyped-def]
    c, _statuses, notices, bus = stage_and_bus
    bus.set_online(1, False)
    qtbot.waitUntil(lambda: not c.is_online(X1), timeout=3000)

    bus.set_online(1, True)

    qtbot.waitUntil(lambda: c.is_online(X1), timeout=6000)  # probed every 2 s
    assert any(level == "info" and "X1" in text for level, text in notices)


def test_an_axis_absent_at_connect_is_found_later(qtbot) -> None:  # type: ignore[no-untyped-def]
    c, _statuses, _notices, bus = make_controller(qtbot, offline=(Z3,))
    try:
        assert not c.is_online(Z3)

        bus.set_online(3, True)  # plugged in

        qtbot.waitUntil(lambda: c.is_online(Z3), timeout=6000)
    finally:
        c.shutdown(stop_motion=False)
        reset_buses()


def test_is_connected_does_not_touch_the_port(  # type: ignore[no-untyped-def]
    qtbot, stage_and_bus
) -> None:
    c, _statuses, _notices, _bus = stage_and_bus
    lock = c.service._serial_port._lock
    held, release = threading.Event(), threading.Event()

    def hold() -> None:
        with lock:  # as a request waiting 0.1 s for its reply does
            held.set()
            release.wait(5)

    holder = threading.Thread(target=hold, daemon=True)
    holder.start()
    assert held.wait(5)
    try:
        start = time.monotonic()
        assert c.is_connected
        assert time.monotonic() - start < 0.1  # was: waited for the lock, on the GUI thread
    finally:
        release.set()
        holder.join(5)


def test_a_stop_pressed_before_the_move_starts_cancels_it(  # type: ignore[no-untyped-def]
    qtbot, stage, monkeypatch
) -> None:
    c, _statuses, notices = stage
    c.enable(Y2)
    idle(qtbot, c)
    before = c.service.get_position(Y2)
    gate = threading.Event()
    run = c._runners[Y2].run

    def held(task, on_done=None, on_error=None):  # type: ignore[no-untyped-def]
        # The command thread is slow to pick the task up
        return run(lambda: (gate.wait(5), task())[1], on_done, on_error)

    monkeypatch.setattr(c._runners[Y2], "run", held)

    assert c.move_to(Y2, 90.0, 20.0)
    c.stop(Y2)  # Go, then Stop at once
    gate.set()
    idle(qtbot, c)
    qtbot.wait(200)

    # was: the move started after the Stop
    assert c.service.get_position(Y2) == pytest.approx(before, abs=0.01)
    assert not [n for n in notices if n[0] == "error"]


def test_space_and_escape_work_while_an_error_box_is_open(  # type: ignore[no-untyped-def]
    qtbot, stage, monkeypatch
) -> None:
    c, _statuses, _notices = stage
    w = StageWindow(c)
    qtbot.addWidget(w)
    w.show()
    calls = []
    monkeypatch.setattr(c, "stop_all", lambda: calls.append("stop"))
    monkeypatch.setattr(c, "quick_stop_all", lambda: calls.append("estop"))
    w._bind_shortcuts()  # to the patched methods
    c.notice.emit("error", "Move failed: no response")
    box = w.error_box.box
    assert box is not None and box.isVisible() and not box.isModal()
    box.activateWindow()
    QApplication.setActiveWindow(box)
    qtbot.waitUntil(lambda: QApplication.activeWindow() is box, timeout=3000)

    QTest.keyClick(box, Qt.Key_Space)
    QTest.keyClick(box, Qt.Key_Escape)

    assert calls == ["stop", "estop"]  # was: Space closed the box
    assert box.isVisible()


# ---------------------------------------------------------------- found by review


@pytest.mark.parametrize("press", ["stop", "stop_all", "quick_stop_all", "jog_stop"])
def test_a_stop_reaches_an_axis_that_went_offline_while_moving(  # type: ignore[no-untyped-def]
    qtbot, press
) -> None:
    # A loose plug: X1 misses two polls during a move and is taken offline,
    # then answers again. It is still travelling, and the operator presses Stop.
    c, statuses, _notices, bus = make_controller(qtbot, time_scale=1.0)
    try:
        c._probe_timer.stop()  # the probe would bring it back online within 2 s
        c.enable(X1)
        idle(qtbot, c)
        if press == "jog_stop":
            assert c.jog_start(X1, 5.0)
        else:
            assert c.move_to(X1, 190.0, 10.0)
        qtbot.waitUntil(lambda: bus.drive(1)._velocity != 0.0, timeout=5000)

        bus.set_online(1, False)
        qtbot.waitUntil(lambda: not c.is_online(X1), timeout=3000)
        bus.set_online(1, True)
        assert not c.is_online(X1) and bus.drive(1)._velocity != 0.0

        if press == "stop":
            c.stop(X1)
        elif press == "jog_stop":
            c.jog_stop(X1)  # the jog button is released
        else:
            getattr(c, press)()

        # was: nothing was sent to an "offline" axis, and it ran on
        qtbot.waitUntil(lambda: bus.drive(1)._velocity == 0.0, timeout=2000)
    finally:
        c.shutdown(stop_motion=True)
        reset_buses()


def test_the_stop_button_stays_usable_for_an_axis_that_went_offline(  # type: ignore[no-untyped-def]
    qtbot,
) -> None:
    c, _statuses, _notices, bus = make_controller(qtbot, offline=(Z3,))
    try:
        c._probe_timer.stop()
        w = StageWindow(c)
        qtbot.addWidget(w)
        assert w.panels[X1].stop_btn.isEnabled()

        bus.set_online(1, False)
        qtbot.waitUntil(lambda: not c.is_online(X1), timeout=3000)

        # It answered on this connection: it may be moving
        assert w.panels[X1].stop_btn.isEnabled()
        assert not w.panels[X1].go_btn.isEnabled()
        assert not w.panels[Z3].stop_btn.isEnabled()  # never answered: never commanded
    finally:
        c.shutdown(stop_motion=False)
        reset_buses()


def test_stop_all_is_quiet_about_an_axis_known_to_be_silent(  # type: ignore[no-untyped-def]
    qtbot, stage_and_bus
) -> None:
    c, _statuses, notices, bus = stage_and_bus
    c._probe_timer.stop()
    bus.set_online(1, False)
    qtbot.waitUntil(lambda: not c.is_online(X1), timeout=3000)
    notices.clear()

    c.stop_all()  # X1 is sent a stop too, in case it hears it
    idle(qtbot, c)
    qtbot.wait(800)  # its three attempts go unanswered

    assert not [text for level, text in notices if level == "error"]


# ------------------------------------------------- found by the third review


@pytest.mark.parametrize("press", ["stop", "stop_all", "quick_stop_all"])
def test_a_stop_reaches_an_axis_that_answers_but_failed_its_set_up(  # type: ignore[no-untyped-def]
    qtbot, press
) -> None:
    # A program was killed during a slow X1 move, and X1's drive holds one
    # set-up value that differs: the set-up is refused, and X1 stays offline
    url = f"sim://stage-left-moving{next(_urls)}"
    configs = {axis: DEFAULT_AXIS_CONFIGS[axis] for axis in STAGE_AXES}
    bus = install_bus(url, SimulatedBus(configs.values(), time_scale=1.0))
    first = ServoService(port=url, axis_configs=configs)
    first.connect()
    first.enable(X1)
    first.move_to(190.0, velocity_mm_s=3.0, axis=X1, wait=False, require_homed=False)
    first.disconnect(halt=False)
    bus.drive(1).write(R.HOMING_TIMEOUT.address, [1234])
    c = StageController(simulate=True)
    try:
        assert c.open_port(url)
        qtbot.waitUntil(lambda: c.is_connected and not c.any_busy, timeout=15000)
        assert not c.is_online(X1) and bus.drive(1)._velocity != 0.0
        w = StageWindow(c)
        qtbot.addWidget(w)
        assert w.panels[X1].stop_btn.isEnabled()  # was: disabled

        if press == "stop":
            c.stop(X1)
        else:
            getattr(c, press)()

        # was: no stop was sent to X1, which had "not answered": it ran on
        qtbot.waitUntil(lambda: bus.drive(1)._velocity == 0.0, timeout=3000)
    finally:
        c.shutdown(stop_motion=False)


def test_asking_whether_an_axis_answered_does_not_wait_for_the_port(  # type: ignore[no-untyped-def]
    qtbot, stage_and_bus
) -> None:
    # Stop All asks this on the GUI thread, before it sends anything
    c, _statuses, _notices, _bus = stage_and_bus
    c._answered[X1] = False  # as for an axis whose set-up was refused
    port = c.service._serial_port
    release = threading.Event()
    held = threading.Event()

    def hold_the_port() -> None:
        with port._lock:  # a request waiting out a silent axis holds it like this
            held.set()
            release.wait(2.0)

    thread = threading.Thread(target=hold_the_port)
    thread.start()
    held.wait(2.0)
    try:
        start = time.monotonic()
        answered = c.has_answered(X1)
        took = time.monotonic() - start
    finally:
        release.set()
        thread.join()

    assert answered and took < 0.1  # was: as long as the port was held
