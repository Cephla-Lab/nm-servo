"""
GUI test fixtures
"""

from typing import List, Tuple

import pytest
from PyQt5.QtWidgets import QMessageBox

from servo_gui.controller import DriveController
from servo_gui.error_box import ErrorBox

from .fakes import FakeService


@pytest.fixture
def service(request) -> FakeService:  # type: ignore[no-untyped-def]
    """
    The default table's axes. A test that needs others gives them:
    @pytest.mark.parametrize("service", [configs], indirect=True)
    """
    return FakeService(axis_configs=getattr(request, "param", None))


@pytest.fixture
def controller(qtbot, service: FakeService):  # type: ignore[no-untyped-def]
    c = DriveController(service)
    yield c
    service.release.set()
    c._poll_timer.stop()
    c.runner.wait_idle(5)
    c.runner.shutdown()


@pytest.fixture
def dialogs(monkeypatch):  # type: ignore[no-untyped-def]
    """Answer Yes to questions; record warnings/information instead of showing them"""
    shown: List[Tuple[str, str]] = []
    for kind in ("information", "warning", "critical"):
        monkeypatch.setattr(
            QMessageBox, kind, lambda *args, _k=kind, **kw: shown.append((_k, str(args[2])))
        )
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kw: QMessageBox.Yes)
    # The windows' own error box (non-modal) is recorded as a warning
    monkeypatch.setattr(ErrorBox, "show", lambda self, text: shown.append(("warning", str(text))))
    return shown


@pytest.fixture
def bench(qtbot, monkeypatch):
    from servo_service.simulation import reset_buses

    from .tilt_bench import Bench

    b = Bench(qtbot, monkeypatch)
    yield b
    b.c.shutdown(stop_motion=False)
    reset_buses()
