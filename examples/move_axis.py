#!/usr/bin/env python3
"""
Headless example: connect, enable, home and move one axis

    python examples/move_axis.py --port COM3 --axis Z4 --position 30 --velocity 50

This moves real hardware; make sure the stage is clear.
"""

import argparse
import logging
import sys
from pathlib import Path

# Make the repository importable when run as `python examples/move_axis.py`
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from servo_service import AxisName, ServoService  # noqa: E402
from servo_service.rigs import ISS_AXES, XYG321A_AXES  # noqa: E402

AXES = {**ISS_AXES, **XYG321A_AXES}  # the axes this example can configure


def main() -> int:
    parser = argparse.ArgumentParser(description="Connect, enable, home and move one axis.")
    parser.add_argument("--port", required=True, help="serial port, e.g. COM3 or /dev/ttyUSB0")
    parser.add_argument("--axis", default="Z4", choices=[a.value for a in AXES])
    parser.add_argument("--position", type=float, required=True, help="target position (mm)")
    parser.add_argument("--velocity", type=float, default=50.0, help="move velocity (mm/s)")
    parser.add_argument(
        "--no-home",
        action="store_true",
        help="skip homing: you vouch that the drive's position is the axis' position",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    axis = AxisName(args.axis)
    config = AXES[axis]
    # Checked here, before the port is opened: move_to would refuse it too,
    # but only after the axis had been enabled and homed
    if not config.stroke_min <= args.position <= config.stroke_max:
        parser.error(
            f"--position {args.position:g} is outside {axis.value}'s stroke"
            f" ({config.stroke_min:g} to {config.stroke_max:g} {config.unit})"
        )

    # The service is given the one axis it drives: connect() sets it up and verifies it
    service = ServoService(port=args.port, axis_configs={axis: config})
    with service:  # connects; halts and disconnects on exit
        service.enable(axis)
        if not args.no_home:
            service.home(axis)
        # move_to refuses an axis that was not homed on this connection
        service.move_to(
            args.position, velocity_mm_s=args.velocity, axis=axis, require_homed=not args.no_home
        )
        print(f"{axis.value} at {service.get_position(axis):.3f} mm")
        service.disable(axis)
    return 0


if __name__ == "__main__":
    sys.exit(main())
