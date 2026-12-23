"""
Limit switches of one axis: how its inputs are configured, and what they read

Read-only: it connects without writing the axis parameters and sends nothing
but reads. Run it at the rig:

    python bench/limit_switches.py --port COM11 --axis X1
    python bench/limit_switches.py --port COM11 --axis X1 --watch 30

With --watch, press each switch by hand: every change of the inputs is
printed, the wired level (200Bh:05h) beside what the drive makes of it
(60FDh). That is how to find which 60FDh bit belongs to which switch: manual
B06 does not say, and bits 0 and 1 as the two limits is an observation, not a
documented layout.
"""

import argparse
import sys
import time
from typing import List, Optional, Tuple

from servo_service import AxisConfig, AxisName, Motor, ServoService, get_axis_config
from servo_service.motor_control import decode_status_word
from servo_service.motor_control.registers import Registers as R

WATCH_INTERVAL = 0.05


def configured(value: Optional[int]) -> str:
    return "none" if value is None else str(int(value))  # an IntEnum prints its name


def inputs(motor: Motor) -> Tuple[int, int]:
    """The wired levels of DI1..DI3, and 60FDh"""
    return motor.read_di_physical_state(), motor.read_digital_inputs()


def describe(levels: int, logical: int) -> str:
    wired = "  ".join(f"DI{n} {(levels >> (n - 1)) & 1}" for n in (1, 2, 3))
    return f"wired {wired}   60FDh 0x{logical:08X} (bits 0-2: {logical & 0b111:03b})"


def report(motor: Motor, config: AxisConfig, slave_id: int) -> None:
    state = decode_status_word(motor.read_status_word())
    position = config.pulses_to_mm(motor.read_position())
    print(f"{config.name.value} (slave {slave_id}): {state.name}, at {position:.3f} {config.unit}")

    wanted = (
        (config.di1_function, config.di1_logic),
        (config.di2_function, config.di2_logic),
        (config.di3_function, config.di3_logic),
    )
    for number, (function, logic) in enumerate(wanted, start=1):
        on_drive, drive_logic = motor.read_di_config(number)
        print(
            f"  DI{number}  function {on_drive} (configured {configured(function)})"
            f"  logic {drive_logic} (configured {logic})"
        )

    method = motor.read_raw(R.HOMING_METHOD.address, signed=True)
    search = motor.read_raw(R.HOMING_SPEED_HIGH.address, R.HOMING_SPEED_HIGH.size)
    approach = motor.read_raw(R.HOMING_SPEED_LOW.address, R.HOMING_SPEED_LOW.size)
    print(
        f"  homing method {method} (configured {configured(config.homing_method)}),"
        f" search {config.velocity_pulses_to_mm(search):.1f} {config.unit}/s,"
        f" approach {config.velocity_pulses_to_mm(approach):.1f} {config.unit}/s"
    )
    print(f"  inputs: {describe(*inputs(motor))}")


def watch(motor: Motor, seconds: float) -> None:
    print(f"  watching for {seconds:g} s: press each switch by hand")
    last = inputs(motor)
    changes = 0
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        time.sleep(WATCH_INTERVAL)
        now = inputs(motor)
        if now != last:
            changes += 1
            print(f"  {time.strftime('%H:%M:%S')}  {describe(*now)}")
            last = now
    print(f"  {changes} changes seen")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Report an axis' limit switch inputs (read-only)")
    parser.add_argument("--port", required=True, help="serial port, e.g. COM11")
    parser.add_argument("--axis", required=True, choices=[axis.value for axis in AxisName])
    parser.add_argument("--watch", type=float, default=0.0, metavar="SECONDS")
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
        config = service.get_axis_config(axis)
        motor = service.get_motor(axis)
        report(motor, config, config.slave_id)
        if args.watch > 0:
            watch(motor, args.watch)
        return 0
    finally:
        service.disconnect(halt=False)  # read-only: not even a Halt


if __name__ == "__main__":
    sys.exit(main())
