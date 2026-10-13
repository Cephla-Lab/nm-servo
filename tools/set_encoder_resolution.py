#!/usr/bin/env python3
"""
Set a drive's encoder resolution (608Fh) and save it to the drive's flash

Used on X1 (2026-10-12) to replace the factory 10000 with 131072. The drive
must hold the value its AxisConfig.encoder_resolution gives: connect writes
that value, and every change of 608Fh shifts the position reading.

The save command stores every parameter, not only 608Fh, so the write has to
come right after a power cycle, before anything else (ServoService.connect,
the GUI) has written to the drive. The script holds the serial port the whole
time, so nothing else can open it, and watches the drive go off and come back:

1. You power-cycle the drive. After it, 608Fh reads the saved value.
2. The script writes 608Fh = value/1 and saves (the drive is disabled after
   power-up).
3. You power-cycle again; the script checks the drive starts with the value.

Home the axis afterwards. Nothing moves.

    python tools/set_encoder_resolution.py --port COM11 --axis X1
    python tools/set_encoder_resolution.py --port COM11 --slave 1 --value 131072
"""

import argparse
import logging
import os
import sys
import time
from typing import Callable, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS, AxisName  # noqa: E402
from servo_service.modbus_rtu import ModbusClient  # noqa: E402
from servo_service.modbus_rtu.exceptions import ModbusError  # noqa: E402
from servo_service.motor_control.motor import Motor, MotorError  # noqa: E402
from servo_service.motor_control.registers import Registers  # noqa: E402
from servo_service.serial_comm import SerialPort  # noqa: E402

POWER_CYCLE_TIMEOUT = 120.0  # s allowed for switching the drive off, and again for on
BOOT_TIME = 1.0  # s to let the drive finish starting after it answers again
POLL = 0.2  # s between checks while waiting for the power cycle

Say = Callable[[str], None]
Confirm = Callable[[str], bool]


def answers(client: ModbusClient, slave: int) -> bool:
    """Whether the drive answers a status word read"""
    try:
        client.read_register(slave, Registers.STATUS_WORD.address)
        return True
    except ModbusError:
        return False


def wait_for_power_cycle(
    client: ModbusClient,
    slave: int,
    say: Say,
    timeout: float = POWER_CYCLE_TIMEOUT,
    boot_time: float = BOOT_TIME,
) -> None:
    """Wait until the drive stops answering and then answers again"""
    say(f"Power-cycle the drive at slave {slave} now (supply off, wait 2 s, on).")
    for online, what in ((False, "go off"), (True, "come back")):
        deadline = time.monotonic() + timeout
        while answers(client, slave) != online:
            if time.monotonic() > deadline:
                raise TimeoutError(f"the drive did not {what} within {timeout:g} s")
            time.sleep(POLL)
        if not online:
            say("  drive off; waiting for it to come back")
    time.sleep(boot_time)
    say("  drive back")


def read_resolution(client: ModbusClient, slave: int) -> Tuple[int, int]:
    """608Fh:01 (encoder increments) and 608Fh:02 (motor revolutions)"""
    return (
        client.read_register_32bit(slave, Registers.ENCODER_RESOLUTION_NUM.address),
        client.read_register_32bit(slave, Registers.ENCODER_RESOLUTION_DEN.address),
    )


def describe(client: ModbusClient, slave: int) -> str:
    num, den = read_resolution(client, slave)
    status = client.read_register(slave, Registers.STATUS_WORD.address)
    error = client.read_register(slave, Registers.ERROR_CODE.address)
    return f"608Fh {num}/{den}, status 0x{status:04X}, error 0x{error:04X}"


def set_encoder_resolution(
    client: ModbusClient,
    slave: int,
    value: int,
    confirm: Confirm,
    say: Say,
    timeout: float = POWER_CYCLE_TIMEOUT,
    boot_time: float = BOOT_TIME,
) -> bool:
    """
    Save 608Fh = value/1 on the drive, with a power cycle before and after

    Returns:
        True when the drive starts with value/1 saved, False if not confirmed

    Raises:
        TimeoutError: a power cycle did not happen in time
        RuntimeError: the drive is enabled, or did not keep the value
        MotorError: the save failed (see Motor.save_parameters)
    """
    say(f"Slave {slave} now: {describe(client, slave)}")
    if not confirm(
        f"Set 608Fh to {value}/1 and save all parameters to the drive's flash? "
        "This takes two power cycles."
    ):
        say("Nothing changed.")
        return False

    wait_for_power_cycle(client, slave, say, timeout, boot_time)
    saved = read_resolution(client, slave)
    say(f"After the power cycle (saved values): {describe(client, slave)}")
    if saved == (value, 1):
        say(f"608Fh is already saved as {value}/1; nothing written.")
        return True
    status = client.read_register(slave, Registers.STATUS_WORD.address)
    if status & 0x6F == 0x27:
        raise RuntimeError("the drive is enabled after power-up; not writing")

    client.write_register_32bit(slave, Registers.ENCODER_RESOLUTION_NUM.address, value)
    client.write_register_32bit(slave, Registers.ENCODER_RESOLUTION_DEN.address, 1)
    if read_resolution(client, slave) != (value, 1):
        raise RuntimeError(f"the drive kept 608Fh {read_resolution(client, slave)}")
    Motor(client, slave_id=slave).save_parameters()
    say(f"Saved 608Fh {value}/1 (was {saved[0]}/{saved[1]}).")

    wait_for_power_cycle(client, slave, say, timeout, boot_time)
    say(f"After the second power cycle: {describe(client, slave)}")
    if read_resolution(client, slave) != (value, 1):
        raise RuntimeError("the drive did not start with the new value: the save did not hold")
    say("Done. The position reading has changed: home the axis before using it.")
    return True


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Set a drive's encoder resolution (608Fh) and save it to flash"
    )
    parser.add_argument("--port", required=True, help="serial port, e.g. COM11")
    parser.add_argument(
        "--axis", default="X1", choices=[a.value for a in AxisName], help="axis (default X1)"
    )
    parser.add_argument("--slave", type=int, help="slave address (default: the axis's)")
    parser.add_argument(
        "--value", type=int, help="counts per revolution (default: the axis's encoder_resolution)"
    )
    parser.add_argument("--baudrate", type=int, default=115200)
    parser.add_argument("--yes", action="store_true", help="do not ask before writing")
    args = parser.parse_args(argv)

    config = DEFAULT_AXIS_CONFIGS[AxisName(args.axis)]
    slave = args.slave or config.slave_id
    value = args.value or config.encoder_resolution
    if value != config.encoder_resolution:
        print(
            f"Note: {args.axis}'s encoder_resolution is {config.encoder_resolution}; "
            f"connect will write that back unless the config is changed to {value}."
        )
    # The client logs every unanswered read while the drive is off
    logging.getLogger("servo_service").setLevel(logging.CRITICAL)

    def ask(question: str) -> bool:
        return args.yes or input(f"{question} [y/N] ").strip().lower() == "y"

    port = SerialPort(port=args.port, baudrate=args.baudrate, timeout=0.3)
    port.open()
    try:
        client = ModbusClient(serial_port=port, timeout=0.3, retries=1)
        if not answers(client, slave):
            print(f"No answer from slave {slave} on {args.port}.")
            return 1
        ok = set_encoder_resolution(client, slave, value, confirm=ask, say=print)
        return 0 if ok else 1
    except (RuntimeError, TimeoutError, ModbusError, MotorError) as e:
        print(f"Failed: {e}")
        return 1
    finally:
        port.close()


if __name__ == "__main__":
    sys.exit(main())
