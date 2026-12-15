"""
A ServoService without hardware, for the GUI tests
"""

import threading
import time
from typing import Dict, List, Optional, Tuple

from servo_gui.controller import DriveController
from servo_service import AxisName, AxisStatus, DriveState, ServoService
from servo_service.motor_control import MotionInterruptedError

Call = Tuple[str, Optional[AxisName], str]  # (method, axis, thread name)


class FakeClient:
    """Modbus client backed by a register dict"""

    def __init__(self) -> None:
        self.registers: Dict[int, int] = {}

    def read_register(self, slave: int, address: int) -> int:
        return self.registers.get(address, 0) & 0xFFFF

    def read_register_32bit(self, slave: int, address: int, signed: bool = False) -> int:
        value = self.registers.get(address, 0)
        return value if signed else value & 0xFFFFFFFF

    def write_register(self, slave: int, address: int, value: int) -> None:
        self.registers[address] = value

    def write_register_32bit(
        self, slave: int, address: int, value: int, signed: bool = False
    ) -> None:
        self.registers[address] = value

    def read_holding_registers(self, slave: int, address: int, count: int) -> List[int]:
        return [self.registers.get(address + i, 0) & 0xFFFF for i in range(count)]


class FakeService(ServoService):
    """Records calls and the thread they ran on; home() blocks until stopped/released"""

    def __init__(self, axis_configs=None) -> None:  # type: ignore[no-untyped-def]
        super().__init__(axis_configs=axis_configs)
        self.connected = False
        self.calls: List[Call] = []
        self.status_fails = False
        self.homed = False  # what the polled status reports
        self.switch_error: Optional[Exception] = None  # raised when an axis is set up
        self.release = threading.Event()
        self.stopped = threading.Event()
        self.client = FakeClient()

    def _record(self, name: str, axis: Optional[AxisName] = None) -> None:
        self.calls.append((name, axis, threading.current_thread().name))

    def called(self, name: str) -> List[Call]:
        return [c for c in self.calls if c[0] == name]

    @property
    def is_connected(self) -> bool:  # type: ignore[override]
        return self.connected

    def get_available_ports(self):  # type: ignore[no-untyped-def]
        return []

    def get_modbus_client(self):  # type: ignore[no-untyped-def]
        return self.client if self.connected else None

    def connect(  # type: ignore[no-untyped-def]
        self, port=None, baudrate=None, initialize=True, axes=None, overwrite_scaling=False
    ) -> None:
        self._record("connect")
        self.connect_axes = axes
        time.sleep(0.05)
        self.connected = True

    def disconnect(self) -> None:
        self._record("disconnect")
        self.connected = False

    def verify_axis_connection(self, axis: Optional[AxisName] = None) -> bool:
        self._record("verify", axis)
        return True

    def initialize_motor_parameters(  # type: ignore[no-untyped-def]
        self, axis=None, verbose=True, config=None, overwrite_scaling=False
    ) -> None:
        self._record("initialize", axis)
        if self.switch_error is not None:
            raise self.switch_error

    def get_axis_status(self, axis: Optional[AxisName] = None) -> AxisStatus:
        self._record("status", axis)
        if self.status_fails:
            raise RuntimeError("Slave 4 did not respond")
        return AxisStatus(
            axis=axis or self._current_axis,
            connected=True,
            state=DriveState.OPERATION_ENABLED,
            position_mm=12.5,
            velocity_mm_s=0.0,
            is_enabled=True,
            is_fault=False,
            is_homed=self.homed,
            is_target_reached=True,
            error_code=0,
            status_word=0x0637,
            torque=-15,
            operation_mode=1,
        )

    def _block(self, name: str, axis: Optional[AxisName]) -> None:
        self._record(name, axis)
        self.release.wait(10)
        if self.stopped.is_set():
            raise MotionInterruptedError("Motion stopped")

    def home(self, axis=None, method=None, wait=True) -> None:  # type: ignore[no-untyped-def]
        self._block("home", axis)

    def move_to(  # type: ignore[no-untyped-def]
        self, position_mm, velocity_mm_s=None, axis=None, wait=True
    ) -> None:
        self._block("move_to", axis)

    def jog(self, velocity_mm_s, axis=None) -> None:  # type: ignore[no-untyped-def]
        self._record("jog", axis)

    def stop(self, axis=None, wait=True) -> None:  # type: ignore[no-untyped-def]
        self._record("stop", axis)
        self.stopped.set()
        self.release.set()

    def quick_stop(self, axis=None) -> None:  # type: ignore[no-untyped-def]
        self._record("quick_stop", axis)
        self.stopped.set()
        self.release.set()

    def enable(self, axis=None) -> None:  # type: ignore[no-untyped-def]
        self._record("enable", axis)

    def disable_all(self) -> None:
        self._record("disable_all")


def connect(qtbot, controller: DriveController) -> None:  # type: ignore[no-untyped-def]
    controller.open_port("FAKE", 115200)
    qtbot.waitUntil(lambda: controller.is_connected and not controller.busy, timeout=3000)
