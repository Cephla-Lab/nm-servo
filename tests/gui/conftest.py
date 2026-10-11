"""
GUI test fixtures
"""

from typing import List, Tuple

import pytest
from PyQt5.QtWidgets import QMessageBox

from servo_gui import i18n
from servo_gui.controller import DriveController

from .fakes import FakeService


@pytest.fixture
def service() -> FakeService:
    return FakeService()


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
    return shown


@pytest.fixture(autouse=True)
def english(monkeypatch):  # type: ignore[no-untyped-def]
    """Start every test in English without touching the user's saved setting"""
    monkeypatch.setattr(i18n, "load_language", lambda: i18n.Language.ENGLISH)
    monkeypatch.setattr(i18n, "_current", i18n.Language.ENGLISH)
    monkeypatch.setattr(
        i18n, "set_language", lambda lang: monkeypatch.setattr(i18n, "_current", lang)
    )
