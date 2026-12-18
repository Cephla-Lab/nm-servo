"""
tools/set_encoder_resolution.py on the simulator; power cycles are the drive
going offline and coming back
"""

import importlib.util
import itertools
import threading
import time
from pathlib import Path

import pytest

from servo_service import AxisName
from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
from servo_service.modbus_rtu import ModbusClient
from servo_service.motor_control.registers import Registers as R
from servo_service.serial_comm import SerialPort
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

_PATH = Path(__file__).resolve().parents[1] / "tools" / "set_encoder_resolution.py"
_spec = importlib.util.spec_from_file_location("set_encoder_resolution", _PATH)
assert _spec is not None and _spec.loader is not None
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

SLAVE = DEFAULT_AXIS_CONFIGS[AxisName.X1].slave_id
_urls = itertools.count()


@pytest.fixture
def bus_client(monkeypatch):
    monkeypatch.setattr(tool, "POLL", 0.01)
    url = f"sim://encoder{next(_urls)}"
    bus = install_bus(url, SimulatedBus(commissioned=False))  # factory drives: 608Fh = 10000
    port = SerialPort(port=url, timeout=0.05)
    port.open()
    yield bus, ModbusClient(serial_port=port, timeout=0.05, retries=0)
    port.close()
    reset_buses()


def power_cycling(bus, messages):
    """A say() that power-cycles the drive whenever the tool asks for it"""

    def cycle():
        time.sleep(0.05)
        bus.set_online(SLAVE, False)
        time.sleep(0.1)
        bus.set_online(SLAVE, True)

    def say(text):
        messages.append(text)
        if text.startswith("Power-cycle"):
            threading.Thread(target=cycle, daemon=True).start()

    return say


def saved(client):
    return client.read_register(SLAVE, R.SAVE_PARAMETERS.address + 1) == 1


def run(bus, client, messages, confirm=True):
    return tool.set_encoder_resolution(
        client,
        SLAVE,
        131072,
        confirm=lambda question: confirm,
        say=power_cycling(bus, messages),
        timeout=5.0,
        boot_time=0.0,
    )


def test_writes_and_saves_between_two_power_cycles(bus_client):
    bus, client = bus_client
    messages = []
    assert tool.read_resolution(client, SLAVE) == (10000, 1)  # factory value

    assert run(bus, client, messages)
    assert tool.read_resolution(client, SLAVE) == (131072, 1)
    assert saved(client)
    assert sum(m.startswith("Power-cycle") for m in messages) == 2


def test_nothing_is_written_when_the_value_is_already_saved(bus_client):
    bus, client = bus_client
    client.write_register_32bit(SLAVE, R.ENCODER_RESOLUTION_NUM.address, 131072)
    messages = []

    assert run(bus, client, messages)
    assert not saved(client)
    assert sum(m.startswith("Power-cycle") for m in messages) == 1


def test_nothing_happens_unless_confirmed(bus_client):
    bus, client = bus_client
    messages = []

    assert not run(bus, client, messages, confirm=False)
    assert tool.read_resolution(client, SLAVE) == (10000, 1)
    assert not saved(client)
    assert not any(m.startswith("Power-cycle") for m in messages)


def test_waiting_for_a_power_cycle_times_out(bus_client):
    _, client = bus_client
    with pytest.raises(TimeoutError):
        tool.wait_for_power_cycle(client, SLAVE, say=lambda text: None, timeout=0.2)
