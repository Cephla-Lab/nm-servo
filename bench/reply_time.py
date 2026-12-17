"""
Reply time of one axis: how long a read of the status word takes

Read-only: it connects without writing the axis parameters and sends nothing
but status-word reads. Run it at the rig, on the PC that runs the instrument:

    python bench/reply_time.py --port COM11 --axis X1 --count 10000

ModbusClient waits DEFAULT_TIMEOUT (0.1 s) for a reply before it tries again,
and that is also how long a stop can wait behind an axis that does not answer.
The maximum printed here should stay under half of it (50 ms), with no errors.
If it does not, raise the timeout.

Each time includes the 1.75 ms of silence the client keeps between frames.
"""

import argparse
import sys
import time
from typing import Dict, List, Optional

from servo_service import AxisName, ServoService, get_axis_config
from servo_service.modbus_rtu import ModbusClient, ModbusError


def measure(service: ServoService, axis: AxisName, count: int) -> int:
    motor = service.get_motor(axis)
    client = service.get_modbus_client()
    assert client is not None
    times: List[float] = []
    errors: Dict[str, int] = {}

    # One try each: a missed or damaged reply is counted, not retried
    with client.attempts(1):
        for _ in range(count):
            start = time.perf_counter()
            try:
                motor.read_status_word()
            except ModbusError as e:
                errors[type(e).__name__] = errors.get(type(e).__name__, 0) + 1
                continue
            times.append(time.perf_counter() - start)

    failed = sum(errors.values())
    print(f"{axis.value}: {len(times)} replies, {failed} errors")
    for name, number in sorted(errors.items()):
        print(f"  {name}: {number}")
    if not times:
        return 1

    times.sort()
    last = len(times) - 1
    columns = {
        "min": times[0],
        "median": times[last // 2],
        "99%": times[min(last, int(0.99 * len(times)))],
        "max": times[last],
    }
    print("  " + "   ".join(f"{name} {value * 1000:.2f} ms" for name, value in columns.items()))

    limit = ModbusClient.DEFAULT_TIMEOUT / 2
    if times[last] > limit:
        print(f"  max is over {limit * 1000:.0f} ms: raise ModbusClient.DEFAULT_TIMEOUT")
    return 1 if failed or times[last] > limit else 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Measure an axis' Modbus reply time (read-only)")
    parser.add_argument("--port", required=True, help="serial port, e.g. COM11")
    parser.add_argument("--axis", required=True, choices=[axis.value for axis in AxisName])
    parser.add_argument("--count", type=int, default=1000, help="number of reads (default 1000)")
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
        return measure(service, axis, args.count)
    finally:
        service.disconnect(halt=False)  # read-only: not even a Halt


if __name__ == "__main__":
    sys.exit(main())
