#!/usr/bin/env python3
"""
Test blocking homing (methods 37/38)

Test blocking homing after confirming that the homing timeout parameter is correct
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
    ACTUAL_VELOCITY = 0x03D5

    # Homing parameters
    HOMING_METHOD = 0x0416
    HOMING_SPEED_HIGH = 0x0417
    HOMING_SPEED_LOW = 0x0419
    HOMING_ACCEL = 0x041B
    HOME_OFFSET = 0x03ED
    HOMING_TIMEOUT = 0x012E  # 2005h:1Ch

    # Blocking parameters
    BLOCKING_TORQUE = 0x0170  # 2007h:13h
    BLOCKING_TIME = 0x0172  # 2007h:15h

    # DI
    DIGITAL_INPUTS = 0x0447

    # Alarm
    ERROR_CODE = 0x037F

    # Save parameters
    SAVE_PARAMS = 0x0026


def main():
    parser = argparse.ArgumentParser(description="Test blocking homing")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=3, help="Slave address")
    parser.add_argument(
        "--method", type=int, default=38, help="Homing method (37=forward, 38=reverse)"
    )
    parser.add_argument("--save", action="store_true", help="Save parameters to EEPROM")
    args = parser.parse_args()

    print("=" * 60)
    print(f"Test blocking homing (method {args.method})")
    print("=" * 60)

    if args.method == 37:
        print("Method 37: forward blocking homing")
    elif args.method == 38:
        print("Method 38: reverse blocking homing")

    try:
        serial = SerialPort(port=args.port, baudrate=115200, timeout=0.5)
        serial.open()
        client = ModbusClient(serial_port=serial)
        print("Connected successfully")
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
        # 0. Clear faults
        print("\n" + "-" * 50)
        print("0. Clear faults")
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
        else:
            print("  No fault")

        # 1. Set homing parameters
        print("\n" + "-" * 50)
        print("1. Set homing parameters")
        print("-" * 50)

        # Homing timeout
        timeout = read_reg(Reg.HOMING_TIMEOUT)
        print(f"  Current homing timeout: {timeout}ms")

        if timeout < 30000:
            write_reg(Reg.HOMING_TIMEOUT, 60000)  # 60 seconds
            timeout = read_reg(Reg.HOMING_TIMEOUT)
            print(f"  Set homing timeout: {timeout}ms")

        # Homing method
        write_reg(Reg.HOMING_METHOD, args.method)
        method = read_reg(Reg.HOMING_METHOD)
        print(f"  Homing method: {method}")

        # Homing speed (slow speed used for blocking detection)
        write_reg32(Reg.HOMING_SPEED_HIGH, 5000)  # 5mm/s
        write_reg32(Reg.HOMING_SPEED_LOW, 2000)  # 2mm/s
        write_reg32(Reg.HOMING_ACCEL, 20000)  # 20mm/s²
        write_reg32(Reg.HOME_OFFSET, 0)

        hs_high = read_reg32(Reg.HOMING_SPEED_HIGH)
        hs_low = read_reg32(Reg.HOMING_SPEED_LOW)
        accel = read_reg32(Reg.HOMING_ACCEL)

        print(f"  Fast homing speed: {hs_high} (user units/s)")
        print(f"  Slow homing speed: {hs_low} (user units/s)")
        print(f"  Homing acceleration: {accel} (user units/s²)")

        # Blocking parameters
        write_reg(Reg.BLOCKING_TORQUE, 200)  # 20% torque
        write_reg(Reg.BLOCKING_TIME, 500)  # 500ms

        bt = read_reg(Reg.BLOCKING_TORQUE)
        btime = read_reg(Reg.BLOCKING_TIME)
        print(f"  Blocking torque: {bt/10:.1f}%")
        print(f"  Blocking time: {btime}ms")

        # 2. Save parameters (optional)
        if args.save:
            print("\n" + "-" * 50)
            print("2. Save parameters to EEPROM")
            print("-" * 50)

            save_value = 0x65766173  # "save"
            high = (save_value >> 16) & 0xFFFF
            low = save_value & 0xFFFF
            client.write_multiple_registers(slave, Reg.SAVE_PARAMS, [high, low])
            print("  Parameters saved")
            time.sleep(0.5)

        # 3. Switch to HM mode
        print("\n" + "-" * 50)
        print("3. Switch to HM mode and enable")
        print("-" * 50)

        # Disable
        write_reg(Reg.CONTROL_WORD, 0x00)
        time.sleep(0.1)

        # Set HM mode
        write_reg(Reg.OP_MODE, 6)
        time.sleep(0.1)

        mode = read_reg(Reg.OP_MODE_DISPLAY)
        print(f"  Operation mode: {mode}")

        # State machine enable
        write_reg(Reg.CONTROL_WORD, 0x06)
        time.sleep(0.05)
        write_reg(Reg.CONTROL_WORD, 0x07)
        time.sleep(0.05)
        write_reg(Reg.CONTROL_WORD, 0x0F)
        time.sleep(0.1)

        status = read_reg(Reg.STATUS_WORD)
        if not (status & 0x04):
            print(f"  Enable failed! Status: 0x{status:04X}")
            return

        print(f"  Enable succeeded, status: 0x{status:04X}")

        # 4. Record start position
        start_pos = read_reg32_signed(Reg.ACTUAL_POSITION)
        print(f"  Start position: {start_pos} ({start_pos/1000:.2f}mm)")

        # 5. Start homing
        print("\n" + "-" * 50)
        print("4. Start blocking homing")
        print("-" * 50)
        print("  The motor will move in the negative direction until blocked...")
        print("  You can block the motor by hand to simulate a stall")
        print()

        write_reg(Reg.CONTROL_WORD, 0x1F)

        # Monitor
        start_time = time.time()
        last_print = 0
        max_duration = 60  # Maximum 60 seconds

        while True:
            elapsed = time.time() - start_time

            status = read_reg(Reg.STATUS_WORD)
            pos = read_reg32_signed(Reg.ACTUAL_POSITION)
            vel = read_reg32_signed(Reg.ACTUAL_VELOCITY)
            di_logic = read_reg32(Reg.DIGITAL_INPUTS)

            moved_mm = (pos - start_pos) / 1000
            homing_attained = bool(status & 0x1000)
            homing_error = bool(status & 0x2000)
            fault = bool(status & 0x08)

            # Print (every 0.5 seconds)
            if elapsed - last_print >= 0.5:
                print(
                    f"  t={elapsed:5.1f}s | moved:{moved_mm:+8.2f}mm | speed:{vel:5d}rpm | "
                    f"status:0x{status:04X}"
                )
                last_print = elapsed

            # Check completion
            if homing_attained:
                print(f"\n  >>> Blocking homing complete!")
                print(f"      Total movement: {moved_mm:.2f}mm")
                break

            if homing_error or fault:
                error = read_reg32(Reg.ERROR_CODE)
                print(f"\n  >>> Homing failed! Error code: 0x{error:08X}")
                break

            # Timeout
            if elapsed > max_duration:
                print(f"\n  >>> Timeout ({max_duration}s)")
                break

            time.sleep(0.1)

        # 6. Result
        print("\n" + "-" * 50)
        print("5. Result")
        print("-" * 50)

        final_pos = read_reg32_signed(Reg.ACTUAL_POSITION)
        status = read_reg(Reg.STATUS_WORD)

        print(f"  Final position: {final_pos} ({final_pos/1000:.2f}mm)")
        print(f"  Final status: 0x{status:04X}")

        # Disable
        write_reg(Reg.CONTROL_WORD, 0x00)

        if status & 0x1000:
            print("\n" + "=" * 60)
            print("Blocking homing succeeded!")
            print(f"Home position: {final_pos}")
            print("=" * 60)
        else:
            print("\n" + "=" * 60)
            print("Blocking homing failed")
            print("=" * 60)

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
