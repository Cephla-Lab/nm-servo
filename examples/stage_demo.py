#!/usr/bin/env python3
"""
Example: the XYG321-A stage, three axes on one bus

    python examples/stage_demo.py                # simulated drives
    python examples/stage_demo.py --port COM11   # the stage itself

On a real port this homes and moves all three axes: keep the stage clear.

It shows what an application that embeds the library does: hand the service
the rig's axes, connect, enable and home them, start a move on each axis
without waiting, poll until all are done, and see a bad target refused.
"""

import argparse
import dataclasses
import logging
import sys
import time
from pathlib import Path
from typing import List, Optional

# Make the repository importable when run as `python examples/stage_demo.py`
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from servo_service import AxisName, MotionState, ServoService, ServoValueError  # noqa: E402
from servo_service.rigs import XYG321A_AXES  # noqa: E402

TARGETS_MM = {AxisName.X1: 20.0, AxisName.Y2: 15.0, AxisName.Z3: 10.0}
SPEED_MM_S = 20.0
POLL_INTERVAL_S = 0.05
MOVE_TIMEOUT_S = 30.0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Home the XYG321-A stage and move its axes.")
    parser.add_argument("--port", default="sim://", help="serial port (default: the simulator)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")

    # The rig's numbers come from the library's table. A rig that differs
    # replaces the field in its own copy; here Z3 may travel to 50 mm only.
    axes = dict(XYG321A_AXES)
    axes[AxisName.Z3] = dataclasses.replace(axes[AxisName.Z3], stroke_max=50.0)

    # connect() sets up and verifies every axis the service was given
    with ServoService(port=args.port, axis_configs=axes) as service:
        service.enable_all()
        service.home_all()  # Z3 first, then X1 and Y2 (AxisConfig.home_order)

        # Start every axis, then poll: no call blocks while they move
        for axis, position in TARGETS_MM.items():
            service.move_to(position, velocity_mm_s=SPEED_MM_S, axis=axis, wait=False)
        deadline = time.monotonic() + MOVE_TIMEOUT_S
        # motion_state raises what a blocking move would raise (a fault, a limit
        # switch). Every axis is asked on every pass: a fault on one must not
        # wait until the others have arrived.
        while MotionState.MOVING in [service.motion_state(axis) for axis in TARGETS_MM]:
            if time.monotonic() > deadline:  # the poller owns the deadline
                service.stop_all()  # every Halt first; leaving the block holds the axes
                raise TimeoutError("the moves did not finish; every axis was stopped")
            time.sleep(POLL_INTERVAL_S)
        for axis in TARGETS_MM:
            print(f"{axis.value} at {service.get_position(axis):.3f} {axes[axis].unit}")

        # A target outside the stroke is refused before anything is sent
        try:
            service.move_to(55.0, axis=AxisName.Z3)
        except ServoValueError as error:
            print(f"refused: {error}")

        service.disable_all()
    return 0  # leaving the block halts whatever is still enabled and closes the port


if __name__ == "__main__":
    sys.exit(main())
