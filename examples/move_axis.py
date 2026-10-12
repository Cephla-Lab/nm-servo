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


def main() -> int:
    parser = argparse.ArgumentParser(description="Connect, enable, home and move one axis.")
    parser.add_argument("--port", required=True, help="serial port, e.g. COM3 or /dev/ttyUSB0")
    parser.add_argument("--axis", default="Z4", choices=[a.value for a in AxisName])
    parser.add_argument("--position", type=float, required=True, help="target position (mm)")
    parser.add_argument("--velocity", type=float, default=50.0, help="move velocity (mm/s)")
    parser.add_argument("--no-home", action="store_true", help="skip homing")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    axis = AxisName(args.axis)

    service = ServoService(port=args.port)
    service.current_axis = axis  # connect() checks communication with the current axis
    with service:  # connects and writes the axis parameters; disconnects on exit
        service.enable(axis)
        if not args.no_home:
            service.home(axis)
        service.move_to(args.position, velocity_mm_s=args.velocity, axis=axis)
        print(f"{axis.value} at {service.get_position(axis):.3f} mm")
        service.disable(axis)
    return 0


if __name__ == "__main__":
    sys.exit(main())
