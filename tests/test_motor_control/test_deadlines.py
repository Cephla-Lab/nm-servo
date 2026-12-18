"""
Deadlines use the monotonic clock: a step of the wall clock (NTP, a user
setting the time) neither ends a wait early nor stretches it
"""

import itertools
import pathlib

import pytest

import servo_service
from servo_service import AxisName, ServoService
from servo_service.motor_control import motor as motor_module
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

_urls = itertools.count()


@pytest.fixture
def service():
    url = f"sim://deadlines{next(_urls)}"
    install_bus(url, SimulatedBus(time_scale=20.0))
    service = ServoService(port=url)
    service.current_axis = AxisName.Y2
    service.connect()
    yield service
    service.disconnect()
    reset_buses()


def test_a_clock_step_does_not_end_a_wait(service, monkeypatch):
    service.enable()
    service.home()

    # The wall clock jumps an hour ahead every time it is read
    wall = itertools.count(start=0, step=3600)
    monkeypatch.setattr(motor_module.time, "time", lambda: float(next(wall)))

    service.move_to(40.0, velocity_mm_s=50.0)

    assert service.get_position() == pytest.approx(40.0, abs=0.01)


def test_library_has_no_wall_clock_deadline():
    root = pathlib.Path(servo_service.__file__).parent
    offenders = [
        str(path.relative_to(root))
        for path in sorted(root.rglob("*.py"))
        if "time.time(" in path.read_text(encoding="utf-8")
    ]

    assert offenders == []
