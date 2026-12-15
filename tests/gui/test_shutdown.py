"""
Closing a window: the axes are halted and seen at rest before anything else
is done to the drives
"""

import itertools
import time

import pytest

from servo_gui.controller import DriveController
from servo_gui.shutdown import stop_and_drain
from servo_gui.stage_controller import StageController
from servo_service import AxisName, ServoService
from servo_service.motor_control.registers import Registers as R
from servo_service.rigs import XYG321A_AXES
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

X1, Y2, Z3 = AxisName.X1, AxisName.Y2, AxisName.Z3
HALT = 0x0100
DISABLE_OPERATION = 0x0007

_urls = itertools.count()


@pytest.fixture(autouse=True)
def _fresh_buses():
    yield
    reset_buses()


def test_drain_halts_and_waits_for_rest(make_service):
    service, _ = make_service(axes=(X1, Y2), time_scale=1.0)
    service.enable(X1)
    service.enable(Y2)
    service.jog(20.0, axis=X1)
    service.jog(20.0, axis=Y2)
    time.sleep(0.2)

    moving = stop_and_drain(service, [X1, Y2])

    assert moving == []
    for axis in (X1, Y2):
        first = service.get_motor(axis).read_position()
        time.sleep(0.1)
        assert service.get_motor(axis).read_position() == first
        assert service.get_axis_status(axis).is_enabled  # halted, not disabled


def test_drain_reports_an_axis_it_could_not_bring_to_rest(make_service):
    service, bus = make_service(axes=(X1, Y2), time_scale=1.0)
    service.enable(X1)
    service.jog(20.0, axis=X1)
    time.sleep(0.2)
    bus.set_online(1, False)  # it no longer hears the Halt

    start = time.monotonic()
    moving = stop_and_drain(service, [X1, Y2], limit=0.8)

    assert moving == [X1]
    assert time.monotonic() - start < 2.5  # bounded: the limit, and one request's attempts


def test_drain_halts_in_the_order_given(make_service, monkeypatch):
    # The caller knows which axis is moving, and names it first
    service, _ = make_service(axes=(X1, Y2), time_scale=1.0)
    service.enable(X1)
    service.enable(Y2)
    service.jog(20.0, axis=Y2)
    time.sleep(0.2)
    order = []
    stop = service.stop

    def recording(axis=None, wait=True):
        order.append(axis)
        return stop(axis=axis, wait=wait)

    monkeypatch.setattr(service, "stop", recording)

    stop_and_drain(service, [Y2, X1])

    assert order == [Y2, X1]


def test_drain_with_nothing_connected_returns_at_once():
    service = ServoService(axis_configs=dict(XYG321A_AXES))

    assert stop_and_drain(service, [X1, Y2, Z3]) == []


def test_closing_during_a_jog_halts_first(qtbot, monkeypatch):
    url = f"sim://shutdown{next(_urls)}"
    configs = {Y2: XYG321A_AXES[Y2]}
    bus = install_bus(url, SimulatedBus(configs.values(), time_scale=1.0))
    service = ServoService(port=url, axis_configs=configs)
    c = DriveController(service)
    c.open_port(url, 115200)
    qtbot.waitUntil(lambda: c.is_connected and not c.busy, timeout=5000)
    c.enable()
    qtbot.waitUntil(lambda: not c.busy, timeout=5000)
    assert c.jog_start(5.0)
    qtbot.waitUntil(lambda: abs(service.get_velocity(Y2)) > 0, timeout=3000)

    drive = bus.drive(2)
    words = []  # (control word written, was the axis moving then)
    write = drive.write

    def recording(address, values):
        if address == R.CONTROL_WORD.address:
            words.append((values[0], bus.drive(2)._velocity != 0.0))
        return write(address, values)

    monkeypatch.setattr(drive, "write", recording)

    c.shutdown(stop_motion=True)  # what closing the window calls

    assert any(word & HALT for word, _ in words)
    # was: Disable Operation written to a drive that was still travelling
    assert not [word for word, moving in words if word == DISABLE_OPERATION and moving]
    assert not service.is_connected


def test_close_during_connect_leaves_the_port_closed(qtbot):
    url = f"sim://shutdown{next(_urls)}"
    install_bus(url, SimulatedBus(dict(XYG321A_AXES).values(), time_scale=20.0))
    c = StageController()

    assert c.open_port(url)
    c.shutdown(stop_motion=True)  # the window is closed while the connect is running

    assert not c.service.is_connected
    qtbot.wait(1000)  # was: the connect finished afterwards, and the port was open again
    assert not c.service.is_connected
    assert not c.is_connected
