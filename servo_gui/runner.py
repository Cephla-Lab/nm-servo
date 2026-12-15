"""
Drive Runner Module

Runs drive I/O off the Qt GUI thread.

Any ServoService call that talks to the drive can block: a move or homing run
for up to a minute, and any single request for about 0.3 s when the drive does
not answer (attempts x timeout). DriveRunner runs such calls on worker threads
and hands results back to callbacks on the GUI thread.

Four lanes, one thread each:

- command: user commands (moves, homing, enable, parameter writes, ...), one
  at a time; run() refuses a new command while one is running
- urgent: stop / quick stop / jog, run in order and never behind a command
- poll: status reads; poll() skips if the previous poll has not returned
- debug: register and raw Modbus reads/writes from the debugging views,
  queued in order; allowed while a command runs

ModbusClient serializes each request/response, so the lanes can interleave
on the bus safely.
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, Optional

from PyQt5.QtCore import QCoreApplication, QObject, pyqtSignal

logger = logging.getLogger(__name__)

Task = Callable[[], Any]
DoneCallback = Optional[Callable[[Any], None]]
ErrorCallback = Optional[Callable[[Exception], None]]

COMMAND = "command"
URGENT = "urgent"
POLL = "poll"
DEBUG = "debug"


class DriveRunner(QObject):
    """Runs blocking drive calls on worker threads; callbacks run on the GUI thread"""

    # Emitted when the command lane becomes busy / idle
    busy_changed = pyqtSignal(bool)

    # Internal: (on_done, on_error, result, error, lane), emitted from worker threads
    _finished = pyqtSignal(object, object, object, object, str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._executors: Dict[str, ThreadPoolExecutor] = {
            lane: ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"drive-{lane}")
            for lane in (COMMAND, URGENT, POLL, DEBUG)
        }
        self._running = {COMMAND: False, POLL: False}
        self._pending = 0  # tasks submitted on any lane whose callbacks have not run yet
        self._finished.connect(self._deliver)

    @property
    def busy(self) -> bool:
        """Whether a command is running"""
        return self._running[COMMAND]

    def run(self, task: Task, on_done: DoneCallback = None, on_error: ErrorCallback = None) -> bool:
        """
        Run a command on the command lane

        Returns:
            False (and does nothing) if a command is already running
        """
        if self._running[COMMAND]:
            return False
        self._running[COMMAND] = True
        self.busy_changed.emit(True)
        self._submit(COMMAND, task, on_done, on_error)
        return True

    def run_urgent(
        self, task: Task, on_done: DoneCallback = None, on_error: ErrorCallback = None
    ) -> None:
        """Run a stop-type command at once, even while a command is running"""
        self._submit(URGENT, task, on_done, on_error)

    def run_debug(
        self, task: Task, on_done: DoneCallback = None, on_error: ErrorCallback = None
    ) -> None:
        """Queue a register / raw Modbus task from a debugging view"""
        self._submit(DEBUG, task, on_done, on_error)

    def poll(
        self, task: Task, on_done: DoneCallback = None, on_error: ErrorCallback = None
    ) -> bool:
        """
        Run a status read on the poll lane

        Returns:
            False (and does nothing) if the previous poll is still running
        """
        if self._running[POLL]:
            return False
        self._running[POLL] = True
        self._submit(POLL, task, on_done, on_error)
        return True

    def wait_idle(self, timeout: float) -> bool:
        """
        Wait (processing Qt events) until every task on every lane has finished
        and its callback has run, so that a stop queued just before is sent
        before the caller disconnects

        Returns:
            Whether the runner went idle within the timeout
        """
        deadline = time.monotonic() + timeout
        while self._pending:
            if time.monotonic() > deadline:
                return False
            QCoreApplication.processEvents()
            time.sleep(0.01)
        return True

    def shutdown(self) -> None:
        """Stop accepting work; queued tasks are dropped, running ones finish"""
        for executor in self._executors.values():
            executor.shutdown(wait=False, cancel_futures=True)

    def _submit(
        self, lane: str, task: Task, on_done: DoneCallback, on_error: ErrorCallback
    ) -> None:
        def job() -> None:
            try:
                result = task()
            except Exception as e:  # delivered to on_error on the GUI thread
                self._finished.emit(on_done, on_error, None, e, lane)
            else:
                self._finished.emit(on_done, on_error, result, None, lane)

        self._pending += 1  # only touched on the GUI thread, like _running
        self._executors[lane].submit(job)

    def _deliver(
        self,
        on_done: DoneCallback,
        on_error: ErrorCallback,
        result: Any,
        error: Optional[Exception],
        lane: str,
    ) -> None:
        self._pending -= 1
        if lane in self._running:
            self._running[lane] = False
            if lane == COMMAND:
                self.busy_changed.emit(False)
        try:
            if error is None:
                if on_done is not None:
                    on_done(result)
            elif on_error is not None:
                on_error(error)
            else:
                logger.error(f"Drive {lane} task failed: {error}")
        except Exception:
            logger.exception("Drive task callback failed")
