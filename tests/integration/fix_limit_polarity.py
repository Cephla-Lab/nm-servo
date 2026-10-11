#!/usr/bin/env python3
"""
Fix limit switch polarity configuration

Based on user feedback: "LED light is on when NOT triggered"
- When not triggered: LED on -> DI = HIGH
- When triggered: LED off -> DI = LOW

Therefore the DI logic must be set to Active Low (logic=0):
- When DI = LOW, the limit switch is triggered
- When DI = HIGH, the limit switch is not triggered
"""

import argparse
import logging
import sys
import time

sys.path.insert(0, ".")

from servo_service.modbus_rtu import ModbusClient
from servo_service.serial_comm import SerialPort

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


class Reg:
    """Register addresses"""
    # DI configuration
    DI1_FUNCTION = 0x00D5
    DI1_LOGIC = 0x00D6
    DI2_FUNCTION = 0x00D7
    DI2_LOGIC = 0x00D8
    DI3_FUNCTION = 0x00D9
    DI3_LOGIC = 0x00DA

    # Monitoring
    DI_MONITOR = 0x01E2      # Physical DI state
    DIGITAL_INPUTS = 0x0447  # 60FDh CiA402 logical state

    # Control
    CONTROL_WORD = 0x0380
    STATUS_WORD = 0x0381

    # Save parameters
    SAVE_PARAMS = 0x0026


# DI function definitions
DI_FUNC_NONE = 0
DI_FUNC_POSITIVE_LIMIT = 14
DI_FUNC_NEGATIVE_LIMIT = 15
DI_FUNC_HOME_SWITCH = 31

# DI logic definitions
DI_LOGIC_ACTIVE_LOW = 0   # Active low (function activated when signal is LOW)
DI_LOGIC_ACTIVE_HIGH = 1  # Active high (function activated when signal is HIGH)


def main():
    parser = argparse.ArgumentParser(description="Fix limit switch polarity")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=0x03, help="Slave address")
    args = parser.parse_args()

    print("=" * 60)
    print("Limit switch polarity fix script")
    print("=" * 60)
    print()
    print("Problem analysis:")
    print("  User feedback: LED is on when not triggered")
    print("  -> Not triggered: LED ON -> DI = HIGH")
    print("  -> Triggered:     LED OFF -> DI = LOW")
    print()
    print("Correct configuration:")
    print("  DI Logic = 0 (Active Low)")
    print("  -> When DI = LOW, the limit switch is triggered")
    print("  -> When DI = HIGH, the limit switch is not triggered")
    print("=" * 60)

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

    def write_reg(addr, value):
        client.write_single_register(slave, addr, value & 0xFFFF)

    try:
        # 1. Read the current configuration
        print("\n" + "-" * 50)
        print("Current DI configuration")
        print("-" * 50)

        di_configs = [
            ("DI1", Reg.DI1_FUNCTION, Reg.DI1_LOGIC),
            ("DI2", Reg.DI2_FUNCTION, Reg.DI2_LOGIC),
            ("DI3", Reg.DI3_FUNCTION, Reg.DI3_LOGIC),
        ]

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

        for name, func_addr, logic_addr in di_configs:
            func = read_reg(func_addr)
            logic = read_reg(logic_addr)
            func_name = func_names.get(func, f"function {func}")
            logic_name = logic_names.get(logic, f"logic {logic}")
            print(f"  {name}: function={func_name}, logic={logic_name}")

        # 2. Read physical and logical state
        di_phys = read_reg(Reg.DI_MONITOR)
        di_logic = read_reg32(Reg.DIGITAL_INPUTS)

        print(f"\nCurrent state:")
        print(f"  Physical DI (0x01E2): 0x{di_phys:04X}")
        print(f"    DI1: {'HIGH' if di_phys & 0x01 else 'LOW'}")
        print(f"    DI2: {'HIGH' if di_phys & 0x02 else 'LOW'}")
        print(f"    DI3: {'HIGH' if di_phys & 0x04 else 'LOW'}")
        print(f"  Logical state (60FDh): 0x{di_logic:08X}")
        print(f"    Negative limit (Bit0): {'triggered' if di_logic & 0x01 else 'not triggered'}")
        print(f"    Positive limit (Bit1): {'triggered' if di_logic & 0x02 else 'not triggered'}")

        # 3. Analyze the problem
        print("\n" + "-" * 50)
        print("Analysis")
        print("-" * 50)

        # If physical is HIGH but logic shows triggered, the polarity configuration is wrong
        needs_fix = False

        if (di_phys & 0x02) and (di_logic & 0x01):  # DI2 HIGH but neg limit triggered
            print("  DI2 physical HIGH but negative limit shows triggered -> polarity error!")
            needs_fix = True
        if (di_phys & 0x04) and (di_logic & 0x02):  # DI3 HIGH but pos limit triggered
            print("  DI3 physical HIGH but positive limit shows triggered -> polarity error!")
            needs_fix = True

        if not needs_fix and (di_logic & 0x03):
            print("  60FDh shows limit switch triggered, the logic configuration may need checking")
            needs_fix = True

        # 4. Fix the configuration
        print("\n" + "-" * 50)
        print("Fix configuration")
        print("-" * 50)

        # Set the correct configuration:
        # DI2 = positive limit (14), Active Low
        # DI3 = negative limit (15), Active Low
        print("Setting DI2 = positive limit (function 14), Active Low (logic 0)")
        write_reg(Reg.DI2_FUNCTION, DI_FUNC_POSITIVE_LIMIT)
        write_reg(Reg.DI2_LOGIC, DI_LOGIC_ACTIVE_LOW)

        print("Setting DI3 = negative limit (function 15), Active Low (logic 0)")
        write_reg(Reg.DI3_FUNCTION, DI_FUNC_NEGATIVE_LIMIT)
        write_reg(Reg.DI3_LOGIC, DI_LOGIC_ACTIVE_LOW)

        time.sleep(0.1)

        # 5. Verify the write
        print("\nVerifying write...")
        for name, func_addr, logic_addr in di_configs:
            func = read_reg(func_addr)
            logic = read_reg(logic_addr)
            func_name = func_names.get(func, f"function {func}")
            logic_name = logic_names.get(logic, f"logic {logic}")
            print(f"  {name}: function={func_name}, logic={logic_name}")

        # 6. Recheck the state
        print("\nRechecking state...")
        time.sleep(0.2)
        di_phys = read_reg(Reg.DI_MONITOR)
        di_logic = read_reg32(Reg.DIGITAL_INPUTS)

        print(f"  Physical DI: 0x{di_phys:04X}")
        print(f"  Logical 60FDh: 0x{di_logic:08X}")
        print(f"    Negative limit: {'triggered' if di_logic & 0x01 else 'not triggered'}")
        print(f"    Positive limit: {'triggered' if di_logic & 0x02 else 'not triggered'}")

        if di_logic & 0x03:
            print("\n" + "!" * 50)
            print("60FDh still shows limit switch triggered!")
            print("Possible causes:")
            print("  1. Configuration changes require save and restart to take effect")
            print("  2. The drive's internal state is latched")
            print("!" * 50)

        # 7. Save parameters
        print("\n" + "-" * 50)
        print("Saving parameters to EEPROM")
        print("-" * 50)

        # Write "save" (0x65766173) to the save register
        save_value = 0x65766173  # "save" in ASCII
        high = (save_value >> 16) & 0xFFFF
        low = save_value & 0xFFFF
        client.write_multiple_registers(slave, Reg.SAVE_PARAMS, [high, low])
        print("Parameters saved")

        time.sleep(0.5)

        # 8. Final recommendation
        print("\n" + "=" * 60)
        print("Done!")
        print("=" * 60)
        print()
        print("Changes applied:")
        print("  - DI2: positive limit (14), Active Low (0)")
        print("  - DI3: negative limit (15), Active Low (0)")
        print("  - Parameters saved to EEPROM")
        print()
        print("Important: Please power-cycle the drive for the configuration to fully take effect!")
        print()
        print("After restart, if the stage is not at a limit position:")
        print("  - 60FDh should show 0x0000 (no limit triggered)")
        print("  - The motor should be able to move normally")

    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        serial.close()


if __name__ == "__main__":
    main()
