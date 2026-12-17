"""
Halting the axes before a window lets go of them

stop_and_drain() halts the given axes and waits until each has been seen at
rest. It has no Qt in it: a controller runs it where it runs its other drive
calls.
"""

import logging
import time
from typing import Dict, List, Sequence, Tuple

from servo_service import AxisName, ServoService
from servo_service.motor_control import Registers

logger = logging.getLogger(__name__)

REST_TIME = 0.3  # an axis is at rest when its position has stayed put this long (seconds)
POLL_INTERVAL = 0.02


def stop_and_drain(
    service: ServoService, axes: Sequence[AxisName], limit: float = 3.0
) -> List[AxisName]:
    """
    Halt the given axes, in the order given, and wait until each is at rest

    Give the axis that is moving first: the halts are sent one after another,
    and an axis that does not answer is retried only after the others have theirs.
    An axis is at rest when its position has stayed within the drive's
    position window (6067h) for REST_TIME. Axes that were not set up on this
    connection are left alone. The axes stay enabled.

    Args:
        service: the service the axes belong to
        axes: the axes to halt
        limit: how long to wait for rest (seconds)

    Returns:
        The axes that were not seen at rest within the limit: still moving,
        or no longer answering. Empty when every axis is at rest.
    """
    if not service.is_connected:
        return []
    client = service.get_modbus_client()
    connected = service.connected_axes
    pending = [axis for axis in axes if axis in connected]

    try:
        service.stop_all(pending)  # one attempt each before any axis is retried
    except Exception as e:  # noqa: BLE001 - not at rest is what the wait below finds
        logger.error(f"Not every axis could be halted: {e}")

    windows: Dict[AxisName, int] = {}
    seen: Dict[AxisName, Tuple[int, float]] = {}  # position, and since when it has stayed there
    deadline = time.monotonic() + limit
    while pending and time.monotonic() < deadline:
        for axis in list(pending):
            try:
                motor = service.get_motor(axis)
                # One try each: an axis that is silent must not hold up the others
                with client.attempts(1):  # type: ignore[union-attr]
                    if axis not in windows:
                        windows[axis] = motor.read_register(Registers.POSITION_WINDOW)
                    position = motor.read_position()
            except Exception:  # noqa: BLE001 - not seen at rest: it stays pending
                # and what it did while it was silent is not known: rest is
                # counted from its next answer
                seen.pop(axis, None)
                continue
            now = time.monotonic()
            reference = seen.get(axis)
            if reference is None or abs(position - reference[0]) > windows[axis]:
                seen[axis] = (position, now)
            elif now - reference[1] >= REST_TIME:
                pending.remove(axis)
        time.sleep(POLL_INTERVAL)

    if pending:
        names = ", ".join(axis.value for axis in pending)
        logger.warning(f"Not seen at rest within {limit:g} s: {names}")
    return pending
