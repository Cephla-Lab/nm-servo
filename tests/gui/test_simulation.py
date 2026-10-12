"""
The GUI on simulated drives: the real ServoService, Modbus client and
controller, with "sim://" instead of a serial port
"""

import itertools

import pytest

from servo_gui.controller import DriveController
from servo_gui.main_window import MainWindow
from servo_service import AxisName, ServoService
from servo_service.simulation import SIMULATOR_PORT, SimulatedBus, install_bus, reset_buses

pytestmark = pytest.mark.usefixtures("qapp")

_urls = itertools.count()


@pytest.fixture
def sim_controller(qtbot):  # type: ignore[no-untyped-def]
    url = f"sim://gui{next(_urls)}"
    bus = install_bus(url, SimulatedBus(time_scale=20.0))
    service = ServoService()
    service.current_axis = AxisName.Y2  # no brake release delay
    c = DriveController(service, simulate=True)
    assert c.open_port(url, 115200)
    qtbot.waitUntil(lambda: c.is_connected and not c.busy, timeout=5000)
    yield c, bus
    c.shutdown(stop_motion=False)
    reset_buses()


def run(qtbot, c: DriveController, started: bool) -> None:  # type: ignore[no-untyped-def]
    assert started
    qtbot.waitUntil(lambda: not c.busy, timeout=15000)


def test_simulator_is_offered_as_a_port(qtbot) -> None:  # type: ignore[no-untyped-def]
    c = DriveController(ServoService(), simulate=True)
    assert c.ports()[0].device == SIMULATOR_PORT
    assert all(p.device != SIMULATOR_PORT for p in DriveController(ServoService()).ports())
    c.runner.shutdown()


def test_enable_home_move_on_the_simulator(qtbot, sim_controller) -> None:  # type: ignore
    c, _bus = sim_controller
    statuses = []
    c.status_updated.connect(statuses.append)
    run(qtbot, c, c.enable())
    run(qtbot, c, c.home())
    run(qtbot, c, c.move_to(30.0, 50.0))
    qtbot.waitUntil(lambda: bool(statuses) and abs(statuses[-1].position_mm - 30.0) < 1e-3)
    assert statuses[-1].is_enabled and statuses[-1].is_homed


def test_stop_ends_a_move_on_the_simulator(qtbot, sim_controller) -> None:  # type: ignore
    c, bus = sim_controller
    run(qtbot, c, c.enable())
    assert c.move_to(5.0, 20.0)
    qtbot.wait(100)
    c.stop()
    qtbot.waitUntil(lambda: not c.busy, timeout=5000)
    qtbot.wait(200)
    drive = bus.drive(2)
    assert drive._velocity == 0


def test_injected_fault_shows_in_status(qtbot, sim_controller) -> None:  # type: ignore
    c, bus = sim_controller
    statuses = []
    c.status_updated.connect(statuses.append)
    bus.inject_fault(2, 0x2300)
    qtbot.waitUntil(lambda: bool(statuses) and statuses[-1].is_fault, timeout=3000)
    run(qtbot, c, c.fault_reset())
    qtbot.waitUntil(lambda: not statuses[-1].is_fault, timeout=3000)


def test_offline_axis_reports_no_response(qtbot, sim_controller) -> None:  # type: ignore
    c, bus = sim_controller
    failures = []
    c.status_failed.connect(failures.append)
    bus.set_online(2, False)
    qtbot.waitUntil(lambda: bool(failures), timeout=15000)
    bus.set_online(2, True)


def test_window_marks_simulation(qtbot, sim_controller, dialogs) -> None:  # type: ignore
    c, bus = sim_controller
    w = MainWindow(c)
    qtbot.addWidget(w)
    assert "[Simulation]" in w.windowTitle()
    assert "[Simulation]" in w._connection_label.text()
    w._sync_simulation_menu()
    assert w._fault_action.isEnabled()
    w._toggle_offline(True)
    assert not bus.drive(2).online
    w._toggle_offline(False)
    w._inject_fault()
    assert bus.drive(2).error_code() == w.SIMULATED_FAULT
