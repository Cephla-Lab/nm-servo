#!/usr/bin/env python3
"""
Read alarm history and detailed status
"""

import argparse
import sys

sys.path.insert(0, ".")

from servo_service.modbus_rtu import ModbusClient
from servo_service.serial_comm import SerialPort


class Reg:
    """Register addresses"""
    # Alarm-related
    ERROR_REGISTER = 0x0000    # 1001h
    ALARM_COUNT = 0x0001       # 1003h:00
    ALARM_1 = 0x0002           # 1003h:01 (newest)
    ALARM_2 = 0x0004           # 1003h:02
    ALARM_3 = 0x0006           # 1003h:03
    ALARM_4 = 0x0008           # 1003h:04

    # Control status
    CONTROL_WORD = 0x0380
    STATUS_WORD = 0x0381
    ERROR_CODE = 0x037F        # 603Fh

    # DI
    DI_MONITOR = 0x01E2
    DIGITAL_INPUTS = 0x0447

    # Homing
    HOMING_METHOD = 0x0416
    HOMING_SPEED_HIGH = 0x0417
    HOMING_SPEED_LOW = 0x0419
    HOMING_ACCEL = 0x041B

    # Position
    ACTUAL_POSITION = 0x03C8

    # Operation mode
    OP_MODE = 0x03C2
    OP_MODE_DISPLAY = 0x03C3


# Common alarm codes
ALARM_CODES = {
    0x2300: "Motor overcurrent",
    0x2311: "Motor overload (warning)",
    0x2312: "Motor stall",
    0x3210: "Power overvoltage",
    0x3220: "Power undervoltage",
    0x4210: "Over temperature",
    0x4220: "Low temperature",
    0x6320: "Parameter setting error",
    0x7301: "Encoder battery low voltage",
    0x7302: "Encoder battery warning",
    0x7310: "Overspeed",
    0x7501: "Communication watchdog timeout",
    0x8610: "Homing timeout",
    0x8611: "Following error",
    0x8613: "Software limit switch error",
    0x8614: "Limit switch error",
}


def main():
    parser = argparse.ArgumentParser(description="Read alarm history")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=3, help="Slave address")
    args = parser.parse_args()

    print("=" * 60)
    print("Alarm history and status diagnostics")
    print("=" * 60)

    try:
        serial = SerialPort(port=args.port, baudrate=115200, timeout=0.5)
        serial.open()
        client = ModbusClient(serial_port=serial)
        print("Connection successful")
    except Exception as e:
        print(f"Connection failed: {e}")
        return

    slave = args.slave_id

    def read_reg(addr):
        return client.read_holding_registers(slave, addr, 1)[0]

    def read_reg32(addr):
        values = client.read_holding_registers(slave, addr, 2)
        return ((values[0] & 0xFFFF) << 16) | (values[1] & 0xFFFF)

    def read_reg32_signed(addr):
        val = read_reg32(addr)
        if val >= 0x80000000:
            val -= 0x100000000
        return val

    try:
        # 1. Error register
        print("\n" + "-" * 50)
        print("1. Error register")
        print("-" * 50)

        error_reg = read_reg(Reg.ERROR_REGISTER)
        error_code = read_reg32(Reg.ERROR_CODE)

        print(f"  Error register (1001h): 0x{error_reg:04X}")
        print(f"  Error code (603Fh): 0x{error_code:08X}")

        if error_code in ALARM_CODES:
            print(f"    Meaning: {ALARM_CODES[error_code]}")

        # 2. Alarm history
        print("\n" + "-" * 50)
        print("2. Alarm history (1003h)")
        print("-" * 50)

        alarm_count = read_reg(Reg.ALARM_COUNT)
        print(f"  Alarm count: {alarm_count}")

        if alarm_count > 0:
            for i in range(min(alarm_count, 4)):
                alarm_addr = Reg.ALARM_1 + i * 2
                alarm = read_reg32(alarm_addr)
                alarm_name = ALARM_CODES.get(alarm & 0xFFFF, f"Unknown (0x{alarm & 0xFFFF:04X})")
                print(f"  Alarm {i+1}: 0x{alarm:08X} - {alarm_name}")
        else:
            print("  (no alarm records)")

        # 3. Current status
        print("\n" + "-" * 50)
        print("3. Current status")
        print("-" * 50)

        status = read_reg(Reg.STATUS_WORD)
        ctrl = read_reg(Reg.CONTROL_WORD)
        mode = read_reg(Reg.OP_MODE_DISPLAY)
        pos = read_reg32_signed(Reg.ACTUAL_POSITION)

        print(f"  Control word: 0x{ctrl:04X}")
        print(f"  Status word: 0x{status:04X}")
        print(f"    Bit 0 (Ready to switch on): {bool(status & 0x01)}")
        print(f"    Bit 1 (Switched on):        {bool(status & 0x02)}")
        print(f"    Bit 2 (Operation enabled):  {bool(status & 0x04)}")
        print(f"    Bit 3 (Fault):              {bool(status & 0x08)}")
        print(f"    Bit 4 (Voltage enabled):    {bool(status & 0x10)}")
        print(f"    Bit 5 (Quick stop):         {bool(status & 0x20)}")
        print(f"    Bit 6 (Switch on disabled): {bool(status & 0x40)}")
        print(f"    Bit 7 (Warning):            {bool(status & 0x80)}")
        print(f"    Bit 9 (Remote):             {bool(status & 0x200)}")
        print(f"    Bit 10 (Target reached):    {bool(status & 0x400)}")
        print(f"    Bit 11 (Internal limit):    {bool(status & 0x800)}")
        print(f"    Bit 12 (HM: op mode spec):  {bool(status & 0x1000)}")
        print(f"    Bit 13 (HM: homing error):  {bool(status & 0x2000)}")
        print(f"  Operation mode: {mode}")
        print(f"  Current position: {pos} ({pos/1000:.2f}mm)")

        # 4. DI status
        print("\n" + "-" * 50)
        print("4. DI status")
        print("-" * 50)

        di_phys = read_reg(Reg.DI_MONITOR)
        di_logic = read_reg32(Reg.DIGITAL_INPUTS)

        print(f"  Physical DI (0x01E2): 0x{di_phys:04X}")
        print(f"  Logical 60FDh: 0x{di_logic:08X}")
        print(f"    Bit 0 (negative limit switch): {(di_logic >> 0) & 1}")
        print(f"    Bit 1 (positive limit switch): {(di_logic >> 1) & 1}")
        print(f"    Bit 2 (home):   {(di_logic >> 2) & 1}")

        # 5. Homing parameters
        print("\n" + "-" * 50)
        print("5. Homing parameters")
        print("-" * 50)

        hm_method = read_reg(Reg.HOMING_METHOD)
        hm_speed_high = read_reg32(Reg.HOMING_SPEED_HIGH)
        hm_speed_low = read_reg32(Reg.HOMING_SPEED_LOW)
        hm_accel = read_reg32(Reg.HOMING_ACCEL)

        print(f"  Homing method (6098h): {hm_method}")
        print(f"  Fast speed (6099h:01): {hm_speed_high}")
        print(f"  Slow speed (6099h:02): {hm_speed_low}")
        print(f"  Homing acceleration (609Ah): {hm_accel}")

        # 6. Attempt to clear fault
        print("\n" + "-" * 50)
        print("6. Attempt to clear fault")
        print("-" * 50)

        if status & 0x08:
            print("  Fault detected, attempting to clear...")
            import time
            client.write_single_register(slave, Reg.CONTROL_WORD, 0x80)
            time.sleep(0.1)
            client.write_single_register(slave, Reg.CONTROL_WORD, 0x00)
            time.sleep(0.1)

            status = read_reg(Reg.STATUS_WORD)
            error_code = read_reg32(Reg.ERROR_CODE)

            print(f"  Status after clear: 0x{status:04X}")
            print(f"  Error code after clear: 0x{error_code:08X}")

            if status & 0x08:
                print("  >>> Fault could not be cleared!")
            else:
                print("  >>> Fault cleared")
        else:
            print("  No current fault")

        print("\n" + "=" * 60)

    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        serial.close()


if __name__ == "__main__":
    main()
