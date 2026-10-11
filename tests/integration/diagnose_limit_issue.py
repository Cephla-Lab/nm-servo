#!/usr/bin/env python3
"""
Diagnose limit switch issue

Investigate why the negative limit switch triggers immediately when commanding velocity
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

    # DI configuration
    DI1_FUNCTION = 0x00D5
    DI1_LOGIC = 0x00D6
    DI2_FUNCTION = 0x00D7
    DI2_LOGIC = 0x00D8
    DI3_FUNCTION = 0x00D9
    DI3_LOGIC = 0x00DA

    # Monitoring
    DI_MONITOR = 0x01E2  # Physical DI state
    DIGITAL_INPUTS = 0x0447  # 60FDh CiA402 logical state

    # Software limit switches
    SW_LIMIT_MIN = 0x03EF
    SW_LIMIT_MAX = 0x03F1

    # Profile parameters
    PROFILE_VELOCITY = 0x03F8
    PROFILE_ACCEL = 0x03FC
    PROFILE_DECEL = 0x03FE

    # Alarm
    ERROR_CODE = 0x0382


def main():
    parser = argparse.ArgumentParser(description="Diagnose limit switch issue")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=0x03, help="Slave address")
    args = parser.parse_args()

    print("=" * 60)
    print("Limit Switch Issue Diagnosis")
    print("=" * 60)

    # Connect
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
        # Big endian: high word first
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
        # 1. Read DI configuration
        print("\n" + "-" * 50)
        print("1. DI configuration")
        print("-" * 50)

        func_names = {
            0: "No function",
            14: "Positive limit",
            15: "Negative limit",
            31: "Home switch",
        }
        logic_names = {
            0: "Active Low",
            1: "Active High",
        }

        di_configs = [
            ("DI1", Reg.DI1_FUNCTION, Reg.DI1_LOGIC),
            ("DI2", Reg.DI2_FUNCTION, Reg.DI2_LOGIC),
            ("DI3", Reg.DI3_FUNCTION, Reg.DI3_LOGIC),
        ]

        for name, func_addr, logic_addr in di_configs:
            func = read_reg(func_addr)
            logic = read_reg(logic_addr)
            func_name = func_names.get(func, f"function {func}")
            logic_name = logic_names.get(logic, f"logic {logic}")
            print(f"  {name}: function={func_name}, logic={logic_name}")

        # 2. Read physical and logical states
        print("\n" + "-" * 50)
        print("2. DI state")
        print("-" * 50)

        di_phys = read_reg(Reg.DI_MONITOR)
        di_logic = read_reg32(Reg.DIGITAL_INPUTS)

        print(f"  Physical DI (0x01E2): 0x{di_phys:04X}")
        print(f"    DI1: {'HIGH' if di_phys & 0x01 else 'LOW'}")
        print(f"    DI2: {'HIGH' if di_phys & 0x02 else 'LOW'}")
        print(f"    DI3: {'HIGH' if di_phys & 0x04 else 'LOW'}")
        print()
        print(f"  Logical state (60FDh): 0x{di_logic:08X}")
        print(f"    Bit 0 (negative limit): {'triggered' if di_logic & 0x01 else 'not triggered'}")
        print(f"    Bit 1 (positive limit): {'triggered' if di_logic & 0x02 else 'not triggered'}")
        print(f"    Bit 2 (home):   {'triggered' if di_logic & 0x04 else 'not triggered'}")

        # 3. Read software limit switches
        print("\n" + "-" * 50)
        print("3. Software limit switches (607Dh)")
        print("-" * 50)

        sw_min = read_reg32_signed(Reg.SW_LIMIT_MIN)
        sw_max = read_reg32_signed(Reg.SW_LIMIT_MAX)
        actual_pos = read_reg32_signed(Reg.ACTUAL_POSITION)

        print(f"  Min limit: {sw_min} ({sw_min/1000:.2f}mm)")
        print(f"  Max limit: {sw_max} ({sw_max/1000:.2f}mm)")
        print(f"  Current position: {actual_pos} ({actual_pos/1000:.2f}mm)")

        if sw_min != 0 or sw_max != 0:
            if actual_pos <= sw_min:
                print("  >>> Warning: current position <= min software limit!")
            if actual_pos >= sw_max:
                print("  >>> Warning: current position >= max software limit!")

        # 4. Read current state
        print("\n" + "-" * 50)
        print("4. Drive state")
        print("-" * 50)

        status = read_reg(Reg.STATUS_WORD)
        mode = read_reg(Reg.OP_MODE_DISPLAY)
        error = read_reg(Reg.ERROR_CODE)

        print(f"  Status word: 0x{status:04X}")
        print(f"    Ready to switch on: {bool(status & 0x01)}")
        print(f"    Switched on:        {bool(status & 0x02)}")
        print(f"    Operation enabled:  {bool(status & 0x04)}")
        print(f"    Fault:              {bool(status & 0x08)}")
        print(f"    Quick stop:         {bool(status & 0x20)}")
        print(f"    Internal limit:     {bool(status & 0x800)}")
        print(f"  Operation mode: {mode}")
        print(f"  Error code: 0x{error:04X}")

        # 5. Test: monitor 60FDh while disabled
        print("\n" + "-" * 50)
        print("5. Test: monitor 60FDh while disabled")
        print("-" * 50)

        # Ensure disabled
        write_reg(Reg.CONTROL_WORD, 0x00)
        time.sleep(0.1)

        print("  Motor disabled, reading 60FDh continuously for 3 seconds...")
        for i in range(6):
            di_logic = read_reg32(Reg.DIGITAL_INPUTS)
            di_phys = read_reg(Reg.DI_MONITOR)
            neg = (di_logic >> 0) & 1
            pos = (di_logic >> 1) & 1
            print(
                f"    t={i*0.5:.1f}s: physical=0x{di_phys:04X}, 60FDh=0x{di_logic:08X}, negative limit={neg}, positive limit={pos}"
            )
            time.sleep(0.5)

        # 6. Test: move +1mm in PP mode
        print("\n" + "-" * 50)
        print("6. Test: move +1mm in positive direction in PP mode")
        print("-" * 50)

        # Set PP mode
        write_reg(Reg.OP_MODE, 1)
        time.sleep(0.1)

        # Set velocity and acceleration
        write_reg32(Reg.PROFILE_VELOCITY, 5000)  # 5mm/s
        write_reg32(Reg.PROFILE_ACCEL, 50000)
        write_reg32(Reg.PROFILE_DECEL, 50000)

        # Enable
        write_reg(Reg.CONTROL_WORD, 0x06)
        time.sleep(0.05)
        write_reg(Reg.CONTROL_WORD, 0x07)
        time.sleep(0.05)
        write_reg(Reg.CONTROL_WORD, 0x0F)
        time.sleep(0.1)

        status = read_reg(Reg.STATUS_WORD)
        if not (status & 0x04):
            print(f"  Enable failed! Status: 0x{status:04X}")
        else:
            print("  Enable succeeded")

            # Read start position
            start_pos = read_reg32_signed(Reg.ACTUAL_POSITION)
            target = start_pos + 1000  # +1mm

            print(f"  Start position: {start_pos}")
            print(f"  Target position: {target} (+1mm)")

            # Write target position and start
            write_reg32(Reg.TARGET_POSITION, target)
            time.sleep(0.05)
            write_reg(Reg.CONTROL_WORD, 0x1F)  # New setpoint

            # Monitor the motion
            print("  Moving, monitoring 60FDh...")
            for i in range(20):
                di_logic = read_reg32(Reg.DIGITAL_INPUTS)
                pos = read_reg32_signed(Reg.ACTUAL_POSITION)
                status = read_reg(Reg.STATUS_WORD)
                neg = (di_logic >> 0) & 1
                pos_lim = (di_logic >> 1) & 1
                moved = (pos - start_pos) / 1000
                print(
                    f"    t={i*0.1:.1f}s: position={pos}, moved={moved:+.2f}mm, negative limit={neg}, positive limit={pos_lim}, status=0x{status:04X}"
                )

                # Check if complete
                if status & 0x400:  # Target reached
                    print("  >>> Target reached!")
                    break

                if neg or pos_lim:
                    print(f"  >>> Limit switch triggered! neg={neg}, pos={pos_lim}")

                time.sleep(0.1)

            # Clear new setpoint
            write_reg(Reg.CONTROL_WORD, 0x0F)

        # 7. Test: move -1mm in PP mode
        print("\n" + "-" * 50)
        print("7. Test: move -1mm in negative direction in PP mode")
        print("-" * 50)

        # Read start position
        start_pos = read_reg32_signed(Reg.ACTUAL_POSITION)
        target = start_pos - 1000  # -1mm

        print(f"  Start position: {start_pos}")
        print(f"  Target position: {target} (-1mm)")

        # Write target position and start
        write_reg32(Reg.TARGET_POSITION, target)
        time.sleep(0.05)
        write_reg(Reg.CONTROL_WORD, 0x1F)  # New setpoint

        # Monitor the motion
        print("  Moving, monitoring 60FDh...")
        for i in range(20):
            di_logic = read_reg32(Reg.DIGITAL_INPUTS)
            pos = read_reg32_signed(Reg.ACTUAL_POSITION)
            status = read_reg(Reg.STATUS_WORD)
            neg = (di_logic >> 0) & 1
            pos_lim = (di_logic >> 1) & 1
            moved = (pos - start_pos) / 1000
            print(
                f"    t={i*0.1:.1f}s: position={pos}, moved={moved:+.2f}mm, negative limit={neg}, positive limit={pos_lim}, status=0x{status:04X}"
            )

            # Check if complete
            if status & 0x400:  # Target reached
                print("  >>> Target reached!")
                break

            if neg or pos_lim:
                print(f"  >>> Limit switch triggered! neg={neg}, pos={pos_lim}")

            time.sleep(0.1)

        # Clear new setpoint
        write_reg(Reg.CONTROL_WORD, 0x0F)

        # 8. Disable
        print("\n" + "-" * 50)
        print("8. Disable motor")
        print("-" * 50)

        write_reg(Reg.CONTROL_WORD, 0x00)
        time.sleep(0.1)

        final_pos = read_reg32_signed(Reg.ACTUAL_POSITION)
        status = read_reg(Reg.STATUS_WORD)
        print(f"  Final position: {final_pos} ({final_pos/1000:.2f}mm)")
        print(f"  Status: 0x{status:04X}")

        # 9. Conclusion
        print("\n" + "=" * 60)
        print("Diagnosis Summary")
        print("=" * 60)
        print(
            """
If PP mode motion works but limit switches never trigger:
  - The limit switches may be unwired or wired incorrectly
  - A physical inspection of the limit switches is needed

If a limit switch triggers immediately in one direction:
  - Check whether the physical limit switch in that direction is pressed
  - Check whether the DI configuration is correct

If 60FDh always shows a limit switch triggered (even when physical DI is HIGH):
  - The DI logic configuration may need to be reconfigured
  - The drive may need a power cycle for the configuration to take effect
"""
        )

    except Exception as e:
        print(f"Error: {e}")
        import traceback

        traceback.print_exc()
    finally:
        serial.close()


if __name__ == "__main__":
    main()
