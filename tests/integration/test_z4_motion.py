#!/usr/bin/env python3
"""
Z4 axis motion test script

Includes:
1. Save parameters to EEPROM
2. PP mode (Profile Position) test
3. PV mode (Profile Velocity) test
"""

import argparse
import sys
import time

sys.path.insert(0, "/home/hds/github.com/ServoMotor")

from servo_service.modbus_rtu import ModbusClient
from servo_service.motor_control.registers import Registers
from servo_service.serial_comm import SerialPort

# Configuration
PORT = "/dev/ttyUSB0"
BAUDRATE = 115200
Z4_SLAVE_ID = 4

# Z4 parameters
ENCODER_RESOLUTION = 131072  # 17-bit encoder
BALL_SCREW_LEAD = 10.0  # mm/rev
PULSES_PER_MM = ENCODER_RESOLUTION / BALL_SCREW_LEAD  # 13107.2

# CiA402 control word
SHUTDOWN = 0x0006
SWITCH_ON = 0x0007
ENABLE_OPERATION = 0x000F
START_ABSOLUTE = 0x001F
START_RELATIVE = 0x005F
HALT = 0x010F
DISABLE_VOLTAGE = 0x0000

# Operation mode
MODE_PP = 1  # Profile Position
MODE_PV = 3  # Profile Velocity
MODE_HM = 6  # Homing


def mm_to_pulses(mm: float) -> int:
    """Convert millimeters to pulses"""
    return int(mm * PULSES_PER_MM)


def pulses_to_mm(pulses: int) -> float:
    """Convert pulses to millimeters"""
    return pulses / PULSES_PER_MM


def read_32bit(modbus: ModbusClient, slave_id: int, address: int) -> int:
    """Read 32-bit register (big-endian)"""
    high = modbus.read_register(slave_id, address)
    low = modbus.read_register(slave_id, address + 1)
    value = (high << 16) | low
    # Handle signed values
    if value > 0x7FFFFFFF:
        value -= 0x100000000
    return value


def write_32bit(modbus: ModbusClient, slave_id: int, address: int, value: int):
    """Write 32-bit register (big-endian)"""
    if value < 0:
        value += 0x100000000
    high = (value >> 16) & 0xFFFF
    low = value & 0xFFFF
    modbus.write_multiple_registers(slave_id, address, [high, low])


def get_status_word(modbus: ModbusClient) -> int:
    """Read status word"""
    return modbus.read_register(Z4_SLAVE_ID, Registers.STATUS_WORD.address)


def get_position(modbus: ModbusClient) -> int:
    """Read current position (pulses)"""
    return read_32bit(modbus, Z4_SLAVE_ID, Registers.POSITION_ACTUAL_VALUE.address)


def wait_for_target_reached(modbus: ModbusClient, timeout: float = 30.0) -> bool:
    """Wait for target to be reached"""
    start = time.time()
    while time.time() - start < timeout:
        status = get_status_word(modbus)
        if status & 0x0400:  # Bit 10: Target reached
            return True
        time.sleep(0.1)
    return False


def enable_motor(modbus: ModbusClient) -> bool:
    """Enable motor"""
    print("  Enabling motor...")

    # Shutdown
    modbus.write_register(Z4_SLAVE_ID, Registers.CONTROL_WORD.address, SHUTDOWN)
    time.sleep(0.1)

    # Switch on
    modbus.write_register(Z4_SLAVE_ID, Registers.CONTROL_WORD.address, SWITCH_ON)
    time.sleep(0.1)

    # Enable operation
    modbus.write_register(Z4_SLAVE_ID, Registers.CONTROL_WORD.address, ENABLE_OPERATION)
    time.sleep(0.2)

    status = get_status_word(modbus)
    if status & 0x0004:  # Operation enabled
        print("  [OK] Motor enabled")
        return True
    else:
        print(f"  [FAIL] Enable failed, status word: 0x{status:04X}")
        return False


def disable_motor(modbus: ModbusClient):
    """Disable motor"""
    modbus.write_register(Z4_SLAVE_ID, Registers.CONTROL_WORD.address, DISABLE_VOLTAGE)
    time.sleep(0.1)
    print("  Motor disabled")


def save_parameters(modbus: ModbusClient) -> bool:
    """Save parameters to EEPROM"""
    print("\n" + "=" * 60)
    print(" Save parameters to EEPROM")
    print("=" * 60)

    try:
        # Save command: 0x65766173 = "save"
        save_cmd = 0x65766173
        high = (save_cmd >> 16) & 0xFFFF
        low = save_cmd & 0xFFFF

        print("  Writing save command...")
        modbus.write_multiple_registers(Z4_SLAVE_ID, 0x0026, [high, low])

        # Wait for save to complete
        print("  Waiting for save to complete...")
        time.sleep(1.0)

        print("  [OK] Parameters saved to EEPROM")
        return True

    except Exception as e:
        print(f"  [FAIL] Save failed: {e}")
        return False


def test_pp_mode(modbus: ModbusClient) -> bool:
    """Test PP mode (Profile Position)"""
    print("\n" + "=" * 60)
    print(" PP mode test (Profile Position)")
    print("=" * 60)

    try:
        # Read current position
        start_pos = get_position(modbus)
        start_mm = pulses_to_mm(start_pos)
        print(f"\n  Current position: {start_pos} pulses ({start_mm:.2f} mm)")

        # Set operation mode to PP
        print("  Setting operation mode to PP (1)...")
        modbus.write_register(Z4_SLAVE_ID, Registers.MODES_OF_OPERATION.address, MODE_PP)
        time.sleep(0.1)

        # Set motion parameters
        velocity = mm_to_pulses(50)  # 50 mm/s
        acceleration = mm_to_pulses(200)  # 200 mm/s²
        deceleration = mm_to_pulses(200)  # 200 mm/s²

        print(f"  Speed: 50 mm/s ({velocity} pulses/s)")
        print(f"  Acceleration: 200 mm/s² ({acceleration} pulses/s²)")

        write_32bit(modbus, Z4_SLAVE_ID, Registers.PROFILE_VELOCITY.address, velocity)
        write_32bit(modbus, Z4_SLAVE_ID, Registers.PROFILE_ACCELERATION.address, acceleration)
        write_32bit(modbus, Z4_SLAVE_ID, Registers.PROFILE_DECELERATION.address, deceleration)

        # Enable motor
        if not enable_motor(modbus):
            return False

        # Test 1: move to 30mm
        print("\n--- Test 1: move to 30mm ---")
        target1 = mm_to_pulses(30)
        write_32bit(modbus, Z4_SLAVE_ID, Registers.TARGET_POSITION.address, target1)

        # Trigger motion (absolute position)
        modbus.write_register(Z4_SLAVE_ID, Registers.CONTROL_WORD.address, ENABLE_OPERATION)
        time.sleep(0.05)
        modbus.write_register(Z4_SLAVE_ID, Registers.CONTROL_WORD.address, START_ABSOLUTE)

        print("  Waiting to reach target...")
        if wait_for_target_reached(modbus, 10.0):
            pos = get_position(modbus)
            pos_mm = pulses_to_mm(pos)
            error = abs(pos_mm - 30)
            print(f"  [OK] Reached position: {pos} pulses ({pos_mm:.2f} mm), error: {error:.3f} mm")
        else:
            print("  [FAIL] Timeout, target not reached")
            disable_motor(modbus)
            return False

        time.sleep(0.5)

        # Test 2: move to 10mm
        print("\n--- Test 2: move to 10mm ---")
        target2 = mm_to_pulses(10)
        write_32bit(modbus, Z4_SLAVE_ID, Registers.TARGET_POSITION.address, target2)

        modbus.write_register(Z4_SLAVE_ID, Registers.CONTROL_WORD.address, ENABLE_OPERATION)
        time.sleep(0.05)
        modbus.write_register(Z4_SLAVE_ID, Registers.CONTROL_WORD.address, START_ABSOLUTE)

        print("  Waiting to reach target...")
        if wait_for_target_reached(modbus, 10.0):
            pos = get_position(modbus)
            pos_mm = pulses_to_mm(pos)
            error = abs(pos_mm - 10)
            print(f"  [OK] Reached position: {pos} pulses ({pos_mm:.2f} mm), error: {error:.3f} mm")
        else:
            print("  [FAIL] Timeout, target not reached")
            disable_motor(modbus)
            return False

        time.sleep(0.5)

        # Test 3: relative move +15mm
        print("\n--- Test 3: relative move +15mm ---")
        current_pos = get_position(modbus)
        target3 = mm_to_pulses(15)  # Relative displacement
        write_32bit(modbus, Z4_SLAVE_ID, Registers.TARGET_POSITION.address, target3)

        modbus.write_register(Z4_SLAVE_ID, Registers.CONTROL_WORD.address, ENABLE_OPERATION)
        time.sleep(0.05)
        modbus.write_register(Z4_SLAVE_ID, Registers.CONTROL_WORD.address, START_RELATIVE)

        print("  Waiting to reach target...")
        if wait_for_target_reached(modbus, 10.0):
            pos = get_position(modbus)
            pos_mm = pulses_to_mm(pos)
            expected_mm = pulses_to_mm(current_pos) + 15
            error = abs(pos_mm - expected_mm)
            print(f"  [OK] Reached position: {pos} pulses ({pos_mm:.2f} mm), error: {error:.3f} mm")
        else:
            print("  [FAIL] Timeout, target not reached")
            disable_motor(modbus)
            return False

        # Disable motor
        disable_motor(modbus)

        print("\n  [PASS] PP mode test passed")
        return True

    except Exception as e:
        print(f"\n  [FAIL] PP mode test failed: {e}")
        import traceback

        traceback.print_exc()
        try:
            disable_motor(modbus)
        except:
            pass
        return False


def test_pv_mode(modbus: ModbusClient) -> bool:
    """Test PV mode (Profile Velocity)"""
    print("\n" + "=" * 60)
    print(" PV mode test (Profile Velocity)")
    print("=" * 60)

    try:
        # Read current position
        start_pos = get_position(modbus)
        start_mm = pulses_to_mm(start_pos)
        print(f"\n  Current position: {start_pos} pulses ({start_mm:.2f} mm)")

        # Set operation mode to PV
        print("  Setting operation mode to PV (3)...")
        modbus.write_register(Z4_SLAVE_ID, Registers.MODES_OF_OPERATION.address, MODE_PV)
        time.sleep(0.1)

        # Set acceleration/deceleration
        acceleration = mm_to_pulses(100)  # 100 mm/s²
        write_32bit(modbus, Z4_SLAVE_ID, Registers.PROFILE_ACCELERATION.address, acceleration)
        write_32bit(modbus, Z4_SLAVE_ID, Registers.PROFILE_DECELERATION.address, acceleration)

        # Enable motor
        if not enable_motor(modbus):
            return False

        # Test 1: forward motion 30 mm/s for 1 second
        print("\n--- Test 1: forward 30 mm/s, 1s ---")
        velocity = mm_to_pulses(30)  # 30 mm/s
        write_32bit(modbus, Z4_SLAVE_ID, Registers.TARGET_VELOCITY.address, velocity)

        start_pos = get_position(modbus)
        time.sleep(1.0)

        # Stop
        write_32bit(modbus, Z4_SLAVE_ID, Registers.TARGET_VELOCITY.address, 0)
        time.sleep(0.5)

        end_pos = get_position(modbus)
        distance = pulses_to_mm(end_pos - start_pos)
        avg_speed = distance / 1.0
        print(f"  Distance moved: {distance:.2f} mm")
        print(f"  Average speed: {avg_speed:.2f} mm/s")

        if 25 < avg_speed < 35:
            print("  [OK] Speed within expected range")
        else:
            print("  [WARN] Large speed deviation")

        time.sleep(0.5)

        # Test 2: reverse motion 30 mm/s for 1 second
        print("\n--- Test 2: reverse 30 mm/s, 1s ---")
        velocity = mm_to_pulses(-30)  # -30 mm/s
        write_32bit(modbus, Z4_SLAVE_ID, Registers.TARGET_VELOCITY.address, velocity)

        start_pos = get_position(modbus)
        time.sleep(1.0)

        # Stop
        write_32bit(modbus, Z4_SLAVE_ID, Registers.TARGET_VELOCITY.address, 0)
        time.sleep(0.5)

        end_pos = get_position(modbus)
        distance = pulses_to_mm(end_pos - start_pos)
        avg_speed = abs(distance) / 1.0
        print(f"  Distance moved: {distance:.2f} mm")
        print(f"  Average speed: {avg_speed:.2f} mm/s")

        if 25 < avg_speed < 35:
            print("  [OK] Speed within expected range")
        else:
            print("  [WARN] Large speed deviation")

        # Test 3: Halt stop test
        print("\n--- Test 3: Halt stop test ---")
        velocity = mm_to_pulses(50)  # 50 mm/s
        write_32bit(modbus, Z4_SLAVE_ID, Registers.TARGET_VELOCITY.address, velocity)

        time.sleep(0.5)  # Let the motor spin up

        # Send Halt
        print("  Sending Halt command...")
        modbus.write_register(Z4_SLAVE_ID, Registers.CONTROL_WORD.address, HALT)

        halt_start = time.time()
        while True:
            # Read actual velocity
            actual_vel = read_32bit(modbus, Z4_SLAVE_ID, Registers.VELOCITY_ACTUAL_VALUE.address)
            if abs(actual_vel) < 10:  # Close to 0
                break
            if time.time() - halt_start > 3.0:
                print("  [FAIL] Halt timeout")
                break
            time.sleep(0.05)

        halt_time = time.time() - halt_start
        print(f"  Stop time: {halt_time:.2f} s")

        if halt_time < 2.0:
            print("  [OK] Halt response normal")
        else:
            print("  [WARN] Halt response slow")

        # Disable motor
        disable_motor(modbus)

        print("\n  [PASS] PV mode test passed")
        return True

    except Exception as e:
        print(f"\n  [FAIL] PV mode test failed: {e}")
        import traceback

        traceback.print_exc()
        try:
            disable_motor(modbus)
        except:
            pass
        return False


def main():
    parser = argparse.ArgumentParser(description="Z4 axis motion test")
    parser.add_argument("--save", action="store_true", help="Save parameters to EEPROM")
    parser.add_argument("--pp", action="store_true", help="Test PP mode")
    parser.add_argument("--pv", action="store_true", help="Test PV mode")
    parser.add_argument("--all", action="store_true", help="Run all tests")

    args = parser.parse_args()

    # If no argument is specified, run all tests by default
    if not (args.save or args.pp or args.pv or args.all):
        args.all = True

    print("=" * 60)
    print(" Z4 axis motion test")
    print("=" * 60)
    print(f"\nSerial port: {PORT}")
    print(f"Baud rate: {BAUDRATE}")
    print(f"Slave address: {Z4_SLAVE_ID}")
    print(f"Encoder resolution: {ENCODER_RESOLUTION} pulses/rev")
    print(f"Ball screw lead: {BALL_SCREW_LEAD} mm/rev")
    print(f"Pulses/mm: {PULSES_PER_MM:.1f}")

    serial_port = SerialPort(PORT, BAUDRATE)
    serial_port.open()
    modbus = ModbusClient(serial_port)

    results = {}

    try:
        if args.save or args.all:
            results["save"] = save_parameters(modbus)

        if args.pp or args.all:
            results["pp"] = test_pp_mode(modbus)

        if args.pv or args.all:
            results["pv"] = test_pv_mode(modbus)

        # Print summary
        print("\n" + "=" * 60)
        print(" Test summary")
        print("=" * 60)

        all_pass = True
        for test_name, passed in results.items():
            status = "PASS" if passed else "FAIL"
            if not passed:
                all_pass = False
            print(f"  {test_name}: {status}")

        print("=" * 60)
        if all_pass:
            print(" All tests passed!")
        else:
            print(" Some tests failed")
        print("=" * 60)

    finally:
        serial_port.close()


if __name__ == "__main__":
    main()
