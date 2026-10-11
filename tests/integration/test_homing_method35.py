#!/usr/bin/env python3
"""
Dedicated test for homing method 35 (set current position as origin)

Method 35 requires no motion and should complete immediately
"""

import argparse
import sys
import time

sys.path.insert(0, ".")

from servo_service.modbus_rtu import ModbusClient
from servo_service.serial_comm import SerialPort


class Reg:
    """Register addresses"""

    CONTROL_WORD = 0x0380
    STATUS_WORD = 0x0381
    OP_MODE = 0x03C2
    OP_MODE_DISPLAY = 0x03C3
    ACTUAL_POSITION = 0x03C8

    # Homing parameters
    HOMING_METHOD = 0x0416
    HOMING_SPEED_HIGH = 0x0417
    HOMING_SPEED_LOW = 0x0419
    HOMING_ACCEL = 0x041B
    HOME_OFFSET = 0x03ED
    HOMING_TIMEOUT = 0x012E  # 2005h:1Ch

    # Alarm
    ERROR_CODE = 0x037F


def main():
    parser = argparse.ArgumentParser(description="Test homing method 35")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=3, help="Slave address")
    args = parser.parse_args()

    print("=" * 60)
    print("Test homing method 35 (set current position as origin)")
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

    def write_reg(addr, value):
        client.write_single_register(slave, addr, value & 0xFFFF)

    def write_reg32(addr, value):
        if value < 0:
            value += 0x100000000
        high = (value >> 16) & 0xFFFF
        low = value & 0xFFFF
        client.write_multiple_registers(slave, addr, [high, low])

    try:
        # 0. Clear fault
        print("\n" + "-" * 50)
        print("0. Clear fault")
        print("-" * 50)

        status = read_reg(Reg.STATUS_WORD)
        if status & 0x08:
            print("  Clearing fault...")
            write_reg(Reg.CONTROL_WORD, 0x80)
            time.sleep(0.1)
            write_reg(Reg.CONTROL_WORD, 0x00)
            time.sleep(0.1)
            status = read_reg(Reg.STATUS_WORD)
            print(f"  Status: 0x{status:04X}")

        # 1. Check homing timeout parameter
        print("\n" + "-" * 50)
        print("1. Check homing parameters")
        print("-" * 50)

        timeout = read_reg(Reg.HOMING_TIMEOUT)
        print(f"  Homing timeout (2005h:1Ch): {timeout}ms")

        # Set a longer timeout
        write_reg(Reg.HOMING_TIMEOUT, 30000)  # 30 seconds
        timeout = read_reg(Reg.HOMING_TIMEOUT)
        print(f"  Timeout set to: {timeout}ms")

        # 2. Set homing method 35
        print("\n" + "-" * 50)
        print("2. Set homing method 35")
        print("-" * 50)

        write_reg(Reg.HOMING_METHOD, 35)
        method = read_reg(Reg.HOMING_METHOD)
        print(f"  Homing method: {method}")

        # Also set other parameters (although method 35 does not need them)
        write_reg32(Reg.HOMING_SPEED_HIGH, 10000)
        write_reg32(Reg.HOMING_SPEED_LOW, 2000)
        write_reg32(Reg.HOMING_ACCEL, 50000)
        write_reg32(Reg.HOME_OFFSET, 0)

        # 3. Switch to HM mode
        print("\n" + "-" * 50)
        print("3. Switch to HM mode")
        print("-" * 50)

        # Disable first
        write_reg(Reg.CONTROL_WORD, 0x00)
        time.sleep(0.1)

        # Set HM mode
        write_reg(Reg.OP_MODE, 6)
        time.sleep(0.1)

        mode = read_reg(Reg.OP_MODE_DISPLAY)
        print(f"  Operation mode: {mode} (should be 6)")

        # 4. CiA402 state machine: enable step by step
        print("\n" + "-" * 50)
        print("4. State machine transitions")
        print("-" * 50)

        pos_before = read_reg32_signed(Reg.ACTUAL_POSITION)
        print(f"  Start position: {pos_before} ({pos_before/1000:.2f}mm)")

        # Step 1: Shutdown
        print("  Step 1: Shutdown (0x06)")
        write_reg(Reg.CONTROL_WORD, 0x06)
        time.sleep(0.05)
        status = read_reg(Reg.STATUS_WORD)
        print(f"    Status: 0x{status:04X}")

        # Step 2: Switch on
        print("  Step 2: Switch on (0x07)")
        write_reg(Reg.CONTROL_WORD, 0x07)
        time.sleep(0.05)
        status = read_reg(Reg.STATUS_WORD)
        print(f"    Status: 0x{status:04X}")

        # Step 3: Enable operation
        print("  Step 3: Enable operation (0x0F)")
        write_reg(Reg.CONTROL_WORD, 0x0F)
        time.sleep(0.1)
        status = read_reg(Reg.STATUS_WORD)
        print(f"    Status: 0x{status:04X}")

        if not (status & 0x04):
            print("  >>> Enable failed!")
            error = read_reg32(Reg.ERROR_CODE)
            print(f"  Error code: 0x{error:08X}")
            return

        # 5. Start homing (bit4 changes from 0 to 1)
        print("\n" + "-" * 50)
        print("5. Start homing")
        print("-" * 50)

        print("  Sending 0x1F (bit4=1, start homing)")
        write_reg(Reg.CONTROL_WORD, 0x1F)
        time.sleep(0.1)

        # Monitor status
        for i in range(20):
            status = read_reg(Reg.STATUS_WORD)
            pos = read_reg32_signed(Reg.ACTUAL_POSITION)
            error = read_reg32(Reg.ERROR_CODE)

            homing_attained = bool(status & 0x1000)
            homing_error = bool(status & 0x2000)
            target_reached = bool(status & 0x400)
            fault = bool(status & 0x08)

            print(
                f"  t={i*0.1:.1f}s | Status:0x{status:04X} | Position:{pos} | "
                f"Attained:{homing_attained} Error:{homing_error} Fault:{fault}"
            )

            if homing_attained:
                print("\n  >>> Homing successful!")
                break

            if homing_error or fault:
                print(f"\n  >>> Homing failed! Error code: 0x{error:08X}")
                break

            time.sleep(0.1)

        # 6. Result
        print("\n" + "-" * 50)
        print("6. Result")
        print("-" * 50)

        pos_after = read_reg32_signed(Reg.ACTUAL_POSITION)
        status = read_reg(Reg.STATUS_WORD)

        print(f"  Final position: {pos_after} ({pos_after/1000:.2f}mm)")
        print(f"  Final status: 0x{status:04X}")

        if status & 0x1000:
            print("\n>>> Homing method 35 successful!")
            print(f"    Origin has been set at position {pos_after}")
        else:
            print("\n>>> Homing method 35 failed")

    except Exception as e:
        print(f"Error: {e}")
        import traceback

        traceback.print_exc()
    finally:
        try:
            write_reg(Reg.CONTROL_WORD, 0x00)
        except:
            pass
        serial.close()


if __name__ == "__main__":
    main()
