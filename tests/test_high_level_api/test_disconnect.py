"""
Closing the connection halts what is moving: once the port is closed nothing
can stop an axis any more. Axes are left enabled and holding, never disabled.
"""

import itertools
import threading
import time

import pytest
from serial import SerialException

from servo_service import AxisName, ServoError, ServoService
from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
from servo_service.motor_control.registers import Registers as R
from servo_service.simulation import SimulatedBus, install_bus, reset_buses
from tests.simtools import frames_to_a_silent_axis_before_the_others_stop

X1, Y2, Z3 = AxisName.X1, AxisName.Y2, AxisName.Z3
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
            service.jog(20.0, require_homed=False)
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

    assert time.monotonic() - start < 1.0  # Y2 gets a request's three attempts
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


def test_disconnect_retries_a_halt_that_gets_lost(make_service, monkeypatch):
    service, bus = make_service(time_scale=1.0)
    service.enable()
    service.jog(20.0)
    time.sleep(0.2)
    handle_frame = bus.handle_frame
    dropped = []

    def lossy(frame):
        halt = frame[1] == 0x06 and frame[2:4] == b"\x03\x80" and frame[4] & 0x01
        if halt and not dropped:
            dropped.append(frame)
            return b""
        return handle_frame(frame)

    monkeypatch.setattr(bus, "handle_frame", lossy)

    service.disconnect()

    assert dropped
    assert bus.drive(2).read(R.CONTROL_WORD.address, 1)[0] & HALT
    time.sleep(0.3)
    rest = bus.drive(2).position()
    time.sleep(0.2)
    assert bus.drive(2).position() == rest


def test_disconnect_leaves_axes_that_never_answered_alone(monkeypatch):
    # The ISS instrument's case: the default table configured, one axis on the bus
    url = f"sim://disconnect{next(_urls)}"
    bus = install_bus(url, SimulatedBus(time_scale=20.0))
    service = ServoService(port=url)
    service.current_axis = Y2
    service.connect()
    for slave in (1, 3, 4):
        bus.set_online(slave, False)
    handle_frame = bus.handle_frame
    asked = set()

    def recording(frame):
        asked.add(frame[0])
        return handle_frame(frame)

    monkeypatch.setattr(bus, "handle_frame", recording)

    start = time.monotonic()
    service.disconnect()

    assert asked <= {2}
    assert time.monotonic() - start < 0.3  # probing three absent axes would cost 0.9 s


def test_disconnect_closes_the_port_when_the_halt_is_interrupted(make_service, monkeypatch):
    service, _ = make_service()
    service.enable()

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(service.get_motor(Y2), "stop", interrupted)

    with pytest.raises(KeyboardInterrupt):
        service.disconnect()

    assert not service.is_connected


# ---------------------------------------------- a silent axis and the others


def three_axes_moving_and_x1_silent(make_service):
    service, bus = make_service(axes=(X1, Y2, Z3))
    service.enable_all()
    for axis in (X1, Y2, Z3):
        service.move_to(40.0, velocity_mm_s=5.0, axis=axis, wait=False)
    bus.set_online(1, False)
    return service, bus


def test_quick_stop_all_reaches_the_other_axes_before_it_retries_a_silent_one(
    make_service, monkeypatch
):
    service, bus = three_axes_moving_and_x1_silent(make_service)

    def act():
        with pytest.raises(ServoError, match="X1"):
            service.quick_stop_all()

    # One look and one stop word, an attempt each. Was 4: the word's three
    # attempts (0.3 s) came before Y2 and Z3 were told to stop
    assert frames_to_a_silent_axis_before_the_others_stop(bus, monkeypatch, 0x0002, act) <= 2


def test_disconnect_halts_the_other_axes_before_it_retries_a_silent_one(make_service, monkeypatch):
    service, bus = three_axes_moving_and_x1_silent(make_service)

    # was 3: every attempt of X1's state read came before the others' Halt
    assert (
        frames_to_a_silent_axis_before_the_others_stop(bus, monkeypatch, 0x010F, service.disconnect)
        <= 1
    )


def test_stop_all_halts_the_other_axes_before_it_retries_a_silent_one(make_service, monkeypatch):
    service, bus = three_axes_moving_and_x1_silent(make_service)

    def act():
        with pytest.raises(ServoError, match="X1"):
            service.stop_all()

    assert frames_to_a_silent_axis_before_the_others_stop(bus, monkeypatch, 0x010F, act) <= 1


def test_quick_stop_all_takes_the_axes_in_the_order_given(make_service, monkeypatch):
    # The caller knows which axis is moving, and names it first
    service, _ = make_service(axes=(X1, Y2, Z3))
    service.enable_all()
    order = []
    quick_stop = service.quick_stop
    monkeypatch.setattr(
        service, "quick_stop", lambda axis=None: (order.append(axis), quick_stop(axis))[1]
    )

    service.quick_stop_all([Z3, X1])

    assert order == [Z3, X1]
    assert service.get_axis_status(Y2).is_enabled  # not named, not stopped


def test_which_axes_have_answered_is_known_without_waiting_for_the_port(make_service):
    # A GUI thread asks this before it sends a stop: it must not wait behind
    # a request that holds the port while a silent axis times out
    service, _ = make_service(axes=(X1, Y2))
    release = threading.Event()
    held = threading.Event()

    def hold_the_port():
        with service._serial_port._lock:
            held.set()
            release.wait(2.0)

    thread = threading.Thread(target=hold_the_port)
    thread.start()
    held.wait(2.0)
    try:
        start = time.monotonic()
        answered = service.answered_axes
        took = time.monotonic() - start
    finally:
        release.set()
        thread.join()

    assert answered == [X1, Y2] and took < 0.1
