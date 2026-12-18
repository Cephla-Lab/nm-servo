"""
Watch one axis while something else drives it: every change of state is printed

Read-only: it connects without writing the axis parameters and sends nothing
but reads. Run it at the rig, on a second adapter or while the axis is driven
by hand:

    python bench/monitor.py --port COM11 --axis Z3
    python bench/monitor.py --port COM11 --axis Z3 --seconds 60

Without --seconds it runs until Ctrl+C. Only one program can hold a serial
port: this cannot share the port of a running instrument or GUI.
"""

import argparse
import sys
import time
from typing import List, Optional, Tuple

from servo_service import AxisName, AxisStatus, ServoService, get_axis_config
from servo_service.modbus_rtu import ModbusError

INTERVAL = 0.2
HALT = 0x0100


def line(status: AxisStatus, control_word: int, unit: str) -> str:
    notes = []
    if control_word & HALT:
        notes.append("halt")
    if status.is_target_reached:
        notes.append("target reached")
    if status.error_code:
        notes.append(f"error 0x{status.error_code:04X}")
    return (
        f"{status.state.name:<22} {status.position_mm:9.3f} {unit}"
        f" {status.velocity_mm_s + 0.0:8.2f} {unit}/s"  # + 0.0: no "-0.00" at rest
        f"   status 0x{status.status_word:04X} control 0x{control_word:04X}"
        f"   {', '.join(notes)}"
    ).rstrip()


def monitor(service: ServoService, axis: AxisName, seconds: Optional[float]) -> int:
    motor = service.get_motor(axis)
    unit = service.get_axis_config(axis).unit
    deadline = None if seconds is None else time.monotonic() + seconds
    last: Optional[Tuple[int, int, int]] = None
    errors = 0

    while deadline is None or time.monotonic() < deadline:
        try:
            status = service.get_axis_status(axis)
            control_word = motor.read_control_word()
        except ModbusError as e:
            errors += 1
            print(f"{time.strftime('%H:%M:%S')}  no answer: {e}")
        else:
            seen = (status.status_word, control_word, status.error_code)
            # A line per change of state, and every reading while the axis moves
            if seen != last or abs(status.velocity_mm_s) > 0:
                print(f"{time.strftime('%H:%M:%S')}  {line(status, control_word, unit)}")
                last = seen
        time.sleep(INTERVAL)
    return 1 if errors else 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Print an axis' state as it changes (read-only)")
    parser.add_argument("--port", required=True, help="serial port, e.g. COM11")
    parser.add_argument("--axis", required=True, choices=[axis.value for axis in AxisName])
    parser.add_argument("--seconds", type=float, default=None, help="stop after this long")
    parser.add_argument("--baud", type=int, default=115200)
    args = parser.parse_args(argv)

    axis = AxisName(args.axis)
    # The one axis asked for, from whichever table has it (T5 is in no default table)
    service = ServoService(
        port=args.port, baudrate=args.baud, axis_configs={axis: get_axis_config(axis)}
    )
    service.current_axis = axis
    service.connect(initialize=False)  # checks that the axis answers; writes nothing
    try:
        return monitor(service, axis, args.seconds)
    except KeyboardInterrupt:
        return 0
    finally:
        service.disconnect(halt=False)  # read-only: not even a Halt


if __name__ == "__main__":
    sys.exit(main())
