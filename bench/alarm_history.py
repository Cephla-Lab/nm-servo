"""
Alarm history of one axis: the present error and the drive's last four alarms

Read-only: it connects without writing the axis parameters and sends nothing
but reads. It does not reset a fault. Run it at the rig:

    python bench/alarm_history.py --port COM11 --axis Z3

Each code is printed with its name (manual B06 chapter 8).
"""

import argparse
import sys
from typing import List, Optional

from servo_service import AxisName, Motor, ServoService, get_axis_config
from servo_service.motor_control import decode_status_word, describe_fault

# Modbus addresses from manual B06; the library has no register definition for
# them because nothing else reads them
ERROR_REGISTER = 0x0000  # 1001h
ALARM_COUNT = 0x0001  # 1003h:00h
FIRST_ALARM = 0x0002  # 1003h:01h, the newest; each entry is 32 bits
HISTORY_LENGTH = 4


def report(motor: Motor, name: str, slave_id: int) -> None:
    state = decode_status_word(motor.read_status_word())
    print(f"{name} (slave {slave_id}): {state.name}")
    code = motor.read_error_code()
    print(f"  error code (603Fh): 0x{code:04X} {describe_fault(code)}".rstrip())
    print(f"  error register (1001h): 0x{motor.read_raw(ERROR_REGISTER):04X}")

    count = motor.read_raw(ALARM_COUNT)
    print(f"  alarm history (1003h): {count} entries, newest first")
    for entry in range(min(count, HISTORY_LENGTH)):
        alarm = motor.read_raw(FIRST_ALARM + 2 * entry, size=2)
        print(
            f"    {entry + 1}: 0x{alarm & 0xFFFF:04X} {describe_fault(alarm)} (raw 0x{alarm:08X})"
        )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Read an axis' alarm history (read-only)")
    parser.add_argument("--port", required=True, help="serial port, e.g. COM11")
    parser.add_argument("--axis", required=True, choices=[axis.value for axis in AxisName])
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
        report(service.get_motor(axis), axis.value, service.get_axis_config(axis).slave_id)
        return 0
    finally:
        service.disconnect(halt=False)  # read-only: not even a Halt


if __name__ == "__main__":
    sys.exit(main())
