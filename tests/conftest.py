"""
Pytest configuration
"""

import itertools
import threading
from typing import Callable, List, Optional, Sequence, Tuple

import pytest

from servo_service import AxisName, ServoService
from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
from servo_service.motor_control import Motor
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

_urls = itertools.count()


@pytest.fixture
def make_service():
    """
    make_service(axes=(AxisName.Y2,), time_scale=20.0, homed=True) -> (service, bus)

    A connected ServoService on its own simulated bus, holding only the axes
    given. The first one is current; every one has its parameters written.

    homed=True marks every axis homed without running a homing (the flag a
    blocking home() sets), so that a test about something else can move at
    once from mid-stroke. homed=False leaves them as a real connect does.
    Disconnected when the test ends.
    """
    services: List[ServoService] = []

    def make(
        axes: Sequence[AxisName] = (AxisName.Y2,), time_scale: float = 20.0, homed: bool = True
    ) -> Tuple[ServoService, SimulatedBus]:
        url = f"sim://fixture{next(_urls)}"
        configs = {axis: DEFAULT_AXIS_CONFIGS[axis] for axis in axes}
        bus = install_bus(url, SimulatedBus(configs.values(), time_scale=time_scale))
        service = ServoService(port=url, axis_configs=configs)
        service.connect()  # sets up every axis given; the first one is current
        services.append(service)
        if homed:
            for axis in axes:
                service.get_motor(axis)._mark_homed()
        return service, bus

    yield make
    for service in services:
        service.disconnect()
    reset_buses()


class Trigger:
    """What on_control_word started: set once the matching write was seen"""

    def __init__(self) -> None:
        self.fired = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self.error: Optional[BaseException] = None

    def join(self, timeout: float = 10.0) -> None:
        """Wait for the action to return; re-raise what it raised"""
        assert self.fired.wait(timeout), "no matching control word was written"
        assert self.thread is not None
        self.thread.join(timeout)
        assert not self.thread.is_alive(), "the action did not return"
        if self.error is not None:
            raise self.error


@pytest.fixture
def on_control_word(monkeypatch):
    """
    on_control_word(motor, when, action, give=0.2) -> Trigger

    The first time motor.write_control_word(value) is called with when(value)
    true, run action() on a new thread, wait up to `give` seconds for it, and
    only then let the write through: the action lands between a command's
    decision to write and the write itself.
    """

    def arm(
        motor: Motor,
        when: Callable[[int], object],
        action: Callable[[], None],
        give: float = 0.2,
    ) -> Trigger:
        trigger = Trigger()
        write = motor.write_control_word
        once = threading.Lock()  # taken by the one write that fires the action

        def run() -> None:
            try:
                action()
            except BaseException as e:  # reported by Trigger.join
                trigger.error = e

        def intercepted(value: int) -> None:
            if when(value) and once.acquire(blocking=False):
                trigger.thread = threading.Thread(target=run, daemon=True)
                trigger.thread.start()
                trigger.fired.set()
                trigger.thread.join(give)
            write(value)

        monkeypatch.setattr(motor, "write_control_word", intercepted)
        return trigger

    return arm
