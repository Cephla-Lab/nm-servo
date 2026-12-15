"""
Closing the connection halts what is moving: once the port is closed nothing
can stop an axis any more. Axes are left enabled and holding, never disabled.
"""

import itertools
import time

import pytest
from serial import SerialException

from servo_service import AxisName, ServoService
from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
from servo_service.motor_control.registers import Registers as R
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

X1, Y2 = AxisName.X1, AxisName.Y2
HALT = 0x0100
OPERATION_ENABLED = 0x0027  # status word bits 0-3, 5, 6

_urls = itertools.count()


@pytest.fixture(autouse=True)
def _fresh_buses():
    yield
    reset_buses()


def test_leaving_the_context_halts_a_jog():
    url = f"sim://disconnect{next(_urls)}"
    config = DEFAULT_AXIS_CONFIGS[Y2]
    bus = install_bus(url, SimulatedBus([config], time_scale=1.0))
    service = ServoService(port=url, axis_configs={Y2: config})
    service.current_axis = Y2

    with pytest.raises(RuntimeError, match="the script failed"):
        with service:
            start = service.get_position()
            service.enable()
            service.jog(20.0)
            time.sleep(0.2)
            raise RuntimeError("the script failed")

    assert not service.is_connected
    drive = bus.drive(2)
    assert drive.read(R.CONTROL_WORD.address, 1)[0] & HALT
    assert drive.status_word() & 0x006F == OPERATION_ENABLED  # halted, not disabled
    time.sleep(0.3)
    rest = bus.drive(2).position()
    time.sleep(0.2)
    assert bus.drive(2).position() == rest
    assert rest / config.pulses_per_mm < start + 10  # 20 mm/s for 0.2 s, then the ramp


def test_disconnect_with_a_silent_axis_still_closes(make_service):
    service, bus = make_service(axes=(X1, Y2))
    service.enable(X1)
    bus.set_online(2, False)

    start = time.monotonic()
    service.disconnect()

    assert time.monotonic() - start < 0.5
    assert not service.is_connected
    assert bus.drive(1).read(R.CONTROL_WORD.address, 1)[0] & HALT  # the axis that answers


def test_disconnect_with_a_dead_port_returns(make_service, monkeypatch):
    service, _ = make_service()
    service.enable()

    def unplugged(data):
        raise SerialException("device reports readiness to read but returned no data")

    monkeypatch.setattr(service._serial_port._serial, "write", unplugged)

    service.disconnect()

    assert not service.is_connected


def test_disconnect_without_halt_sends_nothing(make_service, monkeypatch):
    service, bus = make_service()
    service.enable()
    handle_frame = bus.handle_frame
    frames = []

    def recording(frame):
        frames.append(frame)
        return handle_frame(frame)

    monkeypatch.setattr(bus, "handle_frame", recording)

    service.disconnect(halt=False)

    assert frames == []
    assert not service.is_connected
