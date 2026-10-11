#!/usr/bin/env python3
"""
TC-L4-003: Homing operation test (V2)

Re-test the homing function after confirming the limit switch configuration is correct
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

    # Position
    ACTUAL_POSITION = 0x03C8
    TARGET_POSITION = 0x03E7

    # Velocity
    TARGET_VELOCITY = 0x0448
    ACTUAL_VELOCITY = 0x03D5

    # DI monitoring
    DI_MONITOR = 0x01E2
    DIGITAL_INPUTS = 0x044C

    # Homing parameters
    HOMING_METHOD = 0x0416
    HOMING_SPEED_HIGH = 0x0417
    HOMING_SPEED_LOW = 0x0419
    HOMING_ACCEL = 0x041B
    HOME_OFFSET = 0x03ED

    # Blocking (stall) parameters
    BLOCKING_TORQUE = 0x0170
    BLOCKING_TIME = 0x0172

    # Profile parameters
    PROFILE_VELOCITY = 0x03F8
    PROFILE_ACCEL = 0x03FC
    PROFILE_DECEL = 0x03FE

    # Alarm
    ERROR_CODE = 0x037F
    ERROR_REGISTER = 0x0000


# Homing methods
HM_NEG_LIMIT = 17  # Homing to negative limit switch
HM_POS_LIMIT = 18  # Homing to positive limit switch
HM_CURRENT_POS = 35  # Set current position as origin
HM_BLOCK_POS = 37  # Forward blocking (stall) homing
HM_BLOCK_NEG = 38  # Reverse blocking (stall) homing


def main():
    parser = argparse.ArgumentParser(description="TC-L4-003 Homing operation test V2")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=3, help="Slave address")
    parser.add_argument("--method", type=int, default=38, help="Homing method (17/18/35/37/38)")
    args = parser.parse_args()

    print("=" * 60)
    print("TC-L4-003: Homing operation test (V2)")
    print("=" * 60)
    print(f"Homing method: {args.method}")

    # Connect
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

    def get_state_name(status):
        """Parse the status word"""
        if status & 0x08:  # Fault
            return "FAULT"
        if not (status & 0x40):  # Switch on disabled
            if status & 0x01:
                return "READY_TO_SWITCH_ON"
            return "SWITCH_ON_DISABLED"
        if (status & 0x27) == 0x27:
            return "OPERATION_ENABLED"
        if (status & 0x23) == 0x23:
            return "SWITCHED_ON"
        if (status & 0x21) == 0x21:
            return "READY_TO_SWITCH_ON"
        return f"UNKNOWN (0x{status:04X})"

    def clear_fault():
        """Clear fault"""
        status = read_reg(Reg.STATUS_WORD)
        if status & 0x08:
            print("  Fault detected, attempting to clear...")
            write_reg(Reg.CONTROL_WORD, 0x80)
            time.sleep(0.1)
            write_reg(Reg.CONTROL_WORD, 0x00)
            time.sleep(0.1)
            status = read_reg(Reg.STATUS_WORD)
            if status & 0x08:
                print(f"  Fault could not be cleared! Status: 0x{status:04X}")
                return False
            print("  Fault cleared")
        return True

    def enable_motor():
        """Enable motor"""
        # Shutdown -> Ready to switch on
        write_reg(Reg.CONTROL_WORD, 0x06)
        time.sleep(0.05)

        # Switch on
        write_reg(Reg.CONTROL_WORD, 0x07)
        time.sleep(0.05)

        # Enable operation
        write_reg(Reg.CONTROL_WORD, 0x0F)
        time.sleep(0.1)

        status = read_reg(Reg.STATUS_WORD)
        if status & 0x04:
            print(f"  Enable successful, status: 0x{status:04X}")
            return True
        else:
            print(f"  Enable failed, status: 0x{status:04X} ({get_state_name(status)})")
            return False

    def disable_motor():
        """Disable motor"""
        write_reg(Reg.CONTROL_WORD, 0x00)
        time.sleep(0.1)

    try:
        # 1. Check initial state
        print("\n" + "-" * 50)
        print("1. Check initial state")
        print("-" * 50)

        status = read_reg(Reg.STATUS_WORD)
        mode = read_reg(Reg.OP_MODE_DISPLAY)
        pos = read_reg32_signed(Reg.ACTUAL_POSITION)
        di_logic = read_reg32(Reg.DIGITAL_INPUTS)

        print(f"  Status: 0x{status:04X} ({get_state_name(status)})")
        print(f"  Current mode: {mode}")
        print(f"  Current position: {pos} ({pos/1000:.2f}mm)")
        print(f"  60FDh: 0x{di_logic:08X}")
        print(f"    Negative limit: {'triggered' if di_logic & 0x01 else 'not triggered'}")
        print(f"    Positive limit: {'triggered' if di_logic & 0x02 else 'not triggered'}")

        # Clear any possible fault
        if not clear_fault():
            return

        # 2. Set HM mode
        print("\n" + "-" * 50)
        print("2. Set HM mode")
        print("-" * 50)

        write_reg(Reg.OP_MODE, 6)  # HM mode
        time.sleep(0.1)

        mode = read_reg(Reg.OP_MODE_DISPLAY)
        print(f"  Operation mode: {mode} (should be 6)")

        if mode != 6:
            print("  Warning: mode setting may not have taken effect")

        # 3. Configure homing parameters
        print("\n" + "-" * 50)
        print("3. Configure homing parameters")
        print("-" * 50)

        method = args.method
        write_reg(Reg.HOMING_METHOD, method)

        # Homing speed (unit: user units/s, 1000 = 1mm/s)
        write_reg32(Reg.HOMING_SPEED_HIGH, 10000)  # Fast: 10mm/s
        write_reg32(Reg.HOMING_SPEED_LOW, 2000)  # Slow: 2mm/s
        write_reg32(Reg.HOMING_ACCEL, 50000)  # Acceleration: 50mm/s²

        # Blocking (stall) parameters (used for methods 37/38)
        if method in [37, 38]:
            write_reg(Reg.BLOCKING_TORQUE, 300)  # 30% blocking torque
            write_reg(Reg.BLOCKING_TIME, 500)  # 500ms blocking time

        print(f"  Homing method: {method}")
        print(f"  Fast speed: 10000 (10mm/s)")
        print(f"  Slow speed: 2000 (2mm/s)")
        print(f"  Homing acceleration: 50000 (50mm/s²)")
        if method in [37, 38]:
            print(f"  Blocking torque: 30%")
            print(f"  Blocking time: 500ms")

        # 4. Enable and start homing
        print("\n" + "-" * 50)
        print("4. Enable and start homing")
        print("-" * 50)

        if not enable_motor():
            return

        start_pos = read_reg32_signed(Reg.ACTUAL_POSITION)
        print(f"  Start position: {start_pos} ({start_pos/1000:.2f}mm)")

        # Start homing: set control word bit4
        print("  Starting homing...")
        write_reg(Reg.CONTROL_WORD, 0x1F)  # Enable + Start homing
        time.sleep(0.1)

        # 5. Monitor the homing process
        print("\n" + "-" * 50)
        print("5. Monitor the homing process")
        print("-" * 50)

        start_time = time.time()
        last_print = 0
        homing_started = False

        while True:
            elapsed = time.time() - start_time

            status = read_reg(Reg.STATUS_WORD)
            pos = read_reg32_signed(Reg.ACTUAL_POSITION)
            di_logic = read_reg32(Reg.DIGITAL_INPUTS)
            error = read_reg(Reg.ERROR_CODE)

            moved_mm = (pos - start_pos) / 1000
            neg_limit = (di_logic >> 0) & 1
            pos_limit = (di_logic >> 1) & 1

            # Status bits
            target_reached = bool(status & 0x400)
            homing_attained = bool(status & 0x1000)
            homing_error = bool(status & 0x2000)
            fault = bool(status & 0x08)

            # Print status
            if elapsed - last_print >= 0.5:
                print(
                    f"  t={elapsed:5.1f}s | pos:{pos:10d} | moved:{moved_mm:+8.2f}mm | "
                    f"neg lim:{neg_limit} pos lim:{pos_limit} | status:0x{status:04X}"
                )
                last_print = elapsed

            # Check for completion
            if homing_attained:
                print(f"\n  >>> Homing complete! Moved {moved_mm:.2f}mm")
                break

            # Check for error
            if homing_error or fault:
                print(f"\n  >>> Homing failed!")
                print(f"      Status: 0x{status:04X}")
                print(f"      Error code: 0x{error:04X}")

                if error == 0x8610:
                    print("      Cause: homing timeout")
                elif error == 0x8611:
                    print("      Cause: following error")
                elif error == 0x8613:
                    print("      Cause: software limit")
                elif error == 0x8614:
                    print("      Cause: limit switch error")

                break

            # Timeout
            if elapsed > 60:
                print("\n  >>> Test timed out (60 seconds)")
                break

            time.sleep(0.1)

        # 6. Final state
        print("\n" + "-" * 50)
        print("6. Final state")
        print("-" * 50)

        final_pos = read_reg32_signed(Reg.ACTUAL_POSITION)
        status = read_reg(Reg.STATUS_WORD)
        di_logic = read_reg32(Reg.DIGITAL_INPUTS)

        print(f"  Final position: {final_pos} ({final_pos/1000:.2f}mm)")
        print(f"  Status: 0x{status:04X}")
        print(f"  60FDh: 0x{di_logic:08X}")

        # Disable
        disable_motor()

        # 7. Conclusion
        print("\n" + "=" * 60)
        if status & 0x1000:
            print("Result: homing successful!")
        else:
            print("Result: homing failed")
            print(
                """
Suggestions:
  1. If using limit switch homing (methods 17/18), make sure the limit switch wiring is correct
  2. If using blocking (stall) homing (methods 37/38), try adjusting the blocking torque and time
  3. You can try method 35 (set current position as origin) as a temporary workaround
"""
            )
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
