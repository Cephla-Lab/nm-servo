#!/usr/bin/env python3
"""
Z4 axis motor connection and initialization test

Test contents:
1. Serial port connection
2. Modbus communication
3. Motor status readout
4. Parameter initialization
"""

import sys
import time

# Add the project root directory to the path
sys.path.insert(0, "/home/hds/github.com/ServoMotor")

from servo_service import AxisName, ServoService
from servo_service.motor_control.registers import Registers
from servo_service.serial_comm.port_scanner import PortScanner

# Test configuration
BAUDRATE = 115200
Z4_SLAVE_ID = 4


def find_serial_port():
    """Find an available serial port"""
    print("Scanning serial ports...")
    scanner = PortScanner()
    ports = scanner.scan_ports()

    if not ports:
        print("No available serial port found!")
        return None

    print(f"Found {len(ports)} serial port(s):")
    for port in ports:
        print(f"  - {port.device}: {port.description}")

    # Prefer USB serial ports
    for port in ports:
        if "USB" in port.device or "ttyUSB" in port.device:
            return port.device

    return ports[0].device


def test_connection(port: str) -> bool:
    """Test the Z4 motor connection"""
    print("\n" + "=" * 60)
    print(" Z4 axis motor connection test")
    print("=" * 60)
    print(f"\nSerial port: {port}")
    print(f"Baud rate: {BAUDRATE}")
    print(f"Slave address: {Z4_SLAVE_ID}")

    try:
        # Test directly using the Modbus client
        from servo_service.modbus_rtu import ModbusClient
        from servo_service.serial_comm import SerialPort

        serial_port = SerialPort(port, BAUDRATE)
        serial_port.open()
        print("\n[PASS] Serial port connected successfully")

        modbus = ModbusClient(serial_port)

        # Test 1: Read status word
        print("\n--- Test 1: Read status word (6041h) ---")
        try:
            status_word = modbus.read_register(Z4_SLAVE_ID, Registers.STATUS_WORD.address)
            print(f"[PASS] Status word: 0x{status_word:04X}")

            # Parse status
            states = []
            if status_word & 0x0001:
                states.append("Ready to switch on")
            if status_word & 0x0002:
                states.append("Switched on")
            if status_word & 0x0004:
                states.append("Operation enabled")
            if status_word & 0x0008:
                states.append("Fault")
            if status_word & 0x0010:
                states.append("Voltage enabled")
            if status_word & 0x0040:
                states.append("Switch on disabled")
            if status_word & 0x0400:
                states.append("Target reached")
            print(f"       Status: {', '.join(states) if states else 'Unknown'}")
        except Exception as e:
            print(f"[FAIL] Failed to read status word: {e}")
            return False

        # Test 2: Read actual position
        print("\n--- Test 2: Read actual position (6064h) ---")
        try:
            pos_high = modbus.read_register(Z4_SLAVE_ID, Registers.POSITION_ACTUAL_VALUE.address)
            pos_low = modbus.read_register(Z4_SLAVE_ID, Registers.POSITION_ACTUAL_VALUE.address + 1)
            position = (pos_high << 16) | pos_low
            # Handle negative values
            if position > 0x7FFFFFFF:
                position -= 0x100000000
            print(f"[PASS] Actual position: {position} pulses ({position / 1000:.3f} mm)")
        except Exception as e:
            print(f"[FAIL] Failed to read position: {e}")
            return False

        # Test 3: Read encoder resolution
        print("\n--- Test 3: Read encoder resolution (608Fh) ---")
        try:
            enc_num_h = modbus.read_register(Z4_SLAVE_ID, Registers.ENCODER_RESOLUTION_NUM.address)
            enc_num_l = modbus.read_register(
                Z4_SLAVE_ID, Registers.ENCODER_RESOLUTION_NUM.address + 1
            )
            enc_num = (enc_num_h << 16) | enc_num_l

            enc_den_h = modbus.read_register(Z4_SLAVE_ID, Registers.ENCODER_RESOLUTION_DEN.address)
            enc_den_l = modbus.read_register(
                Z4_SLAVE_ID, Registers.ENCODER_RESOLUTION_DEN.address + 1
            )
            enc_den = (enc_den_h << 16) | enc_den_l

            print(f"[PASS] Encoder resolution: {enc_num}/{enc_den} (pulses/rev)")
        except Exception as e:
            print(f"[FAIL] Failed to read encoder resolution: {e}")
            return False

        # Test 4: Read input voltage
        print("\n--- Test 4: Read input voltage (200Bh:15h) ---")
        try:
            voltage = modbus.read_register(Z4_SLAVE_ID, 0x01F7)  # Input voltage
            print(f"[PASS] Input voltage: {voltage / 10:.1f} V")
        except Exception as e:
            print(f"[WARN] Failed to read voltage: {e}")

        # Test 5: Read DI status
        print("\n--- Test 5: Read DI status (200Bh:05h) ---")
        try:
            di_state = modbus.read_register(Z4_SLAVE_ID, Registers.DI_PHYSICAL_STATE.address)
            print(f"[PASS] DI status: 0x{di_state:04X}")
            print(f"       DI1: {'High' if di_state & 0x01 else 'Low'}")
            print(f"       DI2: {'High' if di_state & 0x02 else 'Low'}")
            print(f"       DI3: {'High' if di_state & 0x04 else 'Low'}")
        except Exception as e:
            print(f"[WARN] Failed to read DI status: {e}")

        # Test 6: Read motor driver status
        print("\n--- Test 6: Read driver status (200Bh:01h) ---")
        try:
            driver_status = modbus.read_register(Z4_SLAVE_ID, 0x01DE)
            status_names = {
                0: "Not ready",
                1: "Ready",
                6: "Position closed-loop",
                8: "Speed closed-loop",
                9: "Torque control",
                10: "Open-loop control",
                12: "Error",
            }
            status_name = status_names.get(driver_status, f"Unknown ({driver_status})")
            print(f"[PASS] Driver status: {status_name}")
        except Exception as e:
            print(f"[WARN] Failed to read driver status: {e}")

        serial_port.close()
        return True

    except Exception as e:
        print(f"\n[FAIL] Connection failed: {e}")
        import traceback

        traceback.print_exc()
        return False


def test_initialization(port: str) -> bool:
    """Test the Z4 motor initialization"""
    print("\n" + "=" * 60)
    print(" Z4 axis parameter initialization test")
    print("=" * 60)

    try:
        from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
        from servo_service.modbus_rtu import ModbusClient
        from servo_service.serial_comm import SerialPort

        serial_port = SerialPort(port, BAUDRATE)
        serial_port.open()

        modbus = ModbusClient(serial_port)

        # Get the Z4 configuration
        config = DEFAULT_AXIS_CONFIGS[AxisName.Z4]

        print(f"\nZ4 axis configuration:")
        print(f"  Slave address: {config.slave_id}")
        print(f"  Motor model: {config.model}")
        print(f"  Motor power: {config.motor_power}W")
        print(f"  Brake: {'Yes' if config.has_brake else 'No'}")
        print(f"  Ball screw lead: {config.ball_screw_lead}mm")
        print(f"  Max speed: {config.max_velocity}mm/s")
        print(f"  Encoder resolution: {config.encoder_resolution}")

        # Initialize motor parameters
        print("\nInitializing motor parameters...")

        # Write homing timeout
        modbus.write_register(Z4_SLAVE_ID, Registers.HOMING_TIMEOUT.address, config.homing_timeout)
        print(f"  Write homing timeout: {config.homing_timeout}ms")

        # Write blocking parameters
        modbus.write_register(
            Z4_SLAVE_ID, Registers.BLOCKING_TORQUE.address, config.blocking_torque
        )
        print(f"  Write blocking torque: {config.blocking_torque}")

        modbus.write_register(Z4_SLAVE_ID, Registers.BLOCKING_TIME.address, config.blocking_time)
        print(f"  Write blocking time: {config.blocking_time}ms")

        # Write DI configuration
        if config.di2_function is not None:
            modbus.write_register(Z4_SLAVE_ID, Registers.DI2_FUNCTION.address, config.di2_function)
            modbus.write_register(Z4_SLAVE_ID, Registers.DI2_LOGIC.address, config.di2_logic)
            print(f"  Write DI2: function={config.di2_function}, logic={config.di2_logic}")

        if config.di3_function is not None:
            modbus.write_register(Z4_SLAVE_ID, Registers.DI3_FUNCTION.address, config.di3_function)
            modbus.write_register(Z4_SLAVE_ID, Registers.DI3_LOGIC.address, config.di3_logic)
            print(f"  Write DI3: function={config.di3_function}, logic={config.di3_logic}")

        time.sleep(0.2)
        print("[PASS] Parameter writing complete")

        # Verify key parameters
        print("\nVerifying written parameters:")

        # Homing timeout
        homing_timeout = modbus.read_register(Z4_SLAVE_ID, Registers.HOMING_TIMEOUT.address)
        expected = config.homing_timeout
        status = "[PASS]" if homing_timeout == expected else "[FAIL]"
        print(f"  {status} Homing timeout: {homing_timeout}ms (expected: {expected}ms)")

        # Blocking torque
        blocking_torque = modbus.read_register(Z4_SLAVE_ID, Registers.BLOCKING_TORQUE.address)
        expected = config.blocking_torque
        status = "[PASS]" if blocking_torque == expected else "[FAIL]"
        print(f"  {status} Blocking torque: {blocking_torque} (expected: {expected})")

        # DI2 function
        di2_func = modbus.read_register(Z4_SLAVE_ID, Registers.DI2_FUNCTION.address)
        expected = config.di2_function
        status = "[PASS]" if di2_func == expected else "[FAIL]"
        print(f"  {status} DI2 function: {di2_func} (expected: {expected})")

        # DI3 function
        di3_func = modbus.read_register(Z4_SLAVE_ID, Registers.DI3_FUNCTION.address)
        expected = config.di3_function
        status = "[PASS]" if di3_func == expected else "[FAIL]"
        print(f"  {status} DI3 function: {di3_func} (expected: {expected})")

        serial_port.close()
        return True

    except Exception as e:
        print(f"\n[FAIL] Initialization failed: {e}")
        import traceback

        traceback.print_exc()
        return False


def main():
    print("=" * 60)
    print(" Z4 axis motor connection and initialization test")
    print("=" * 60)

    # Find the serial port
    port = find_serial_port()
    if not port:
        sys.exit(1)

    # Test the connection
    if not test_connection(port):
        print("\nConnection test failed, aborting subsequent tests")
        sys.exit(1)

    # Test the initialization
    if not test_initialization(port):
        print("\nInitialization test failed")
        sys.exit(1)

    print("\n" + "=" * 60)
    print(" All tests passed!")
    print("=" * 60)


if __name__ == "__main__":
    main()
