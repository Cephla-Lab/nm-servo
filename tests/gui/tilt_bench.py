"""
A simulated bench for the tilt bring-up tests: the tilt motor at its factory
address (1) and at 5, a log of every Modbus frame, and the controller
"""

import itertools
from typing import List, Optional, Tuple

from servo_gui.tilt_controller import TiltController
from servo_gui.tilt_model import T5_ADDRESS, tilt_config
from servo_service.simulation import SimulatedBus, SimulatedDrive, install_bus

NEW_MOTOR = 1  # the STM28's factory address
_urls = itertools.count()


class Bench:
    def __init__(self, qtbot, monkeypatch) -> None:
        self.qtbot = qtbot
        self.url = f"sim://tilt{next(_urls)}"
        configs = [tilt_config(NEW_MOTOR), tilt_config(T5_ADDRESS)]
        self.bus = install_bus(self.url, SimulatedBus(configs, time_scale=20.0, commissioned=False))
        self.frames: List[bytes] = []
        real = self.bus.handle_frame

        def record(frame: bytes) -> bytes:
            self.frames.append(frame)
            return real(frame)

        monkeypatch.setattr(self.bus, "handle_frame", record)
        self.c = TiltController(simulate=True)
        self.notices: List[Tuple[str, str]] = []
        self.c.notice.connect(lambda level, text: self.notices.append((level, text)))

    def connect(self, address: int = T5_ADDRESS) -> None:
        assert self.c.open_port(self.url, address)
        self.qtbot.waitUntil(lambda: self.c.is_connected and not self.c.busy, timeout=10000)

    def idle(self, timeout: int = 10000) -> None:
        self.qtbot.waitUntil(lambda: not self.c.busy, timeout=timeout)

    def apply(self, final: bool = False) -> None:
        assert self.c.apply(final)
        self.idle()

    def writes(self, slave: Optional[int] = None) -> List[int]:
        """Register addresses written (FC 06 / 10), in order"""
        return [
            (f[2] << 8) | f[3]
            for f in self.frames
            if f[1] in (0x06, 0x10) and (slave is None or f[0] == slave)
        ]

    def drive(self, address: int = T5_ADDRESS) -> SimulatedDrive:
        return self.bus.drive(address)

    def state(self, address: int = T5_ADDRESS) -> int:
        """CiA402 state bits of the simulated drive's status word"""
        return self.drive(address).status_word() & 0x6F

    def errors(self) -> List[str]:
        return [text for level, text in self.notices if level == "error"]
