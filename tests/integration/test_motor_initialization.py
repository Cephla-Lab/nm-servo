#!/usr/bin/env python3
"""
Motor parameter initialization test script

Tests the ServoService.initialize_motor_parameters() feature
Verifies that parameters are written correctly to the driver

Usage:
    python3 test_motor_initialization.py [--axis X|Y|Z] [--verify-only]
"""

import argparse
import sys
import time

# Add project root directory to path
sys.path.insert(0, "/home/hds/codes/ServoMotorCreate/CreateServoMotor")

from servo_service import ServoService, AxisName
from servo_service.motor_control.registers import Registers


# Test configuration
PORT = "/dev/ttyUSB0"
BAUDRATE = 115200

# DI function name mapping
DI_FUNCTION_NAMES = {
    0: "Undefined",
    1: "Motor enable",
    2: "Alarm reset",
    14: "Positive limit switch",
    15: "Negative limit switch",
    31: "Home switch",
}


def get_di_function_name(func: int) -> str:
    """Get the DI function name"""
    return DI_FUNCTION_NAMES.get(func, f"Function {func}")


def read_current_parameters(service: ServoService, axis: AxisName) -> dict:
    """Read the current motor parameters"""
    config = service.get_axis_config(axis)
    modbus = service.get_modbus_client()
    slave_id = config.slave_id

    params = {}

    # Read homing timeout
    params["homing_timeout"] = modbus.read_register(
        slave_id, Registers.HOMING_TIMEOUT.address
    )

    # Read blocking parameters
    params["blocking_torque"] = modbus.read_register(
        slave_id, Registers.BLOCKING_TORQUE.address
    )
    params["blocking_time"] = modbus.read_register(
        slave_id, Registers.BLOCKING_TIME.address
    )

    # Read DI configuration
    params["di1_function"] = modbus.read_register(
        slave_id, Registers.DI1_FUNCTION.address
    )
    params["di1_logic"] = modbus.read_register(slave_id, Registers.DI1_LOGIC.address)
    params["di2_function"] = modbus.read_register(
        slave_id, Registers.DI2_FUNCTION.address
    )
    params["di2_logic"] = modbus.read_register(slave_id, Registers.DI2_LOGIC.address)
    params["di3_function"] = modbus.read_register(
        slave_id, Registers.DI3_FUNCTION.address
    )
    params["di3_logic"] = modbus.read_register(slave_id, Registers.DI3_LOGIC.address)

    # Read DI physical state
    params["di_state"] = modbus.read_register(
        slave_id, Registers.DI_PHYSICAL_STATE.address
    )

    return params


def print_parameters(params: dict, title: str = "Current parameters"):
    """Print the parameters"""
    print(f"\n{'='*50}")
    print(f" {title}")
    print("=" * 50)

    print(f"\nHoming timeout: {params['homing_timeout']}ms")

    print(f"\nBlocking homing parameters:")
    print(f"  Torque threshold: {params['blocking_torque']} ({params['blocking_torque']/10}%)")
    print(f"  Detection time: {params['blocking_time']}ms")

    print(f"\nDI configuration:")
    print(
        f"  DI1: {get_di_function_name(params['di1_function'])} "
        f"(function={params['di1_function']}, logic={params['di1_logic']})"
    )
    print(
        f"  DI2: {get_di_function_name(params['di2_function'])} "
        f"(function={params['di2_function']}, logic={params['di2_logic']})"
    )
    print(
        f"  DI3: {get_di_function_name(params['di3_function'])} "
        f"(function={params['di3_function']}, logic={params['di3_logic']})"
    )

    di_state = params["di_state"]
    print(f"\nDI physical state: 0x{di_state:04X}")
    print(f"  DI1: {'High' if di_state & 0x01 else 'Low'}")
    print(f"  DI2: {'High' if di_state & 0x02 else 'Low'}")
    print(f"  DI3: {'High' if di_state & 0x04 else 'Low'}")


def verify_parameters(service: ServoService, axis: AxisName) -> bool:
    """Verify that the parameters match the configuration"""
    config = service.get_axis_config(axis)
    params = read_current_parameters(service, axis)

    print(f"\n{'='*50}")
    print(f" Verify {axis.value} axis parameters")
    print("=" * 50)

    all_pass = True

    # Verify homing timeout
    expected = config.homing_timeout
    actual = params["homing_timeout"]
    status = "PASS" if actual == expected else "FAIL"
    if status == "FAIL":
        all_pass = False
    print(f"\nHoming timeout: {status}")
    print(f"  Expected: {expected}ms, Actual: {actual}ms")

    # Verify blocking parameters
    expected = config.blocking_torque
    actual = params["blocking_torque"]
    status = "PASS" if actual == expected else "FAIL"
    if status == "FAIL":
        all_pass = False
    print(f"\nBlocking torque threshold: {status}")
    print(f"  Expected: {expected} ({expected/10}%), Actual: {actual} ({actual/10}%)")

    expected = config.blocking_time
    actual = params["blocking_time"]
    status = "PASS" if actual == expected else "FAIL"
    if status == "FAIL":
        all_pass = False
    print(f"\nBlocking detection time: {status}")
    print(f"  Expected: {expected}ms, Actual: {actual}ms")

    # Verify DI configuration
    di_configs = [
        ("DI1", config.di1_function, config.di1_logic, "di1_function", "di1_logic"),
        ("DI2", config.di2_function, config.di2_logic, "di2_function", "di2_logic"),
        ("DI3", config.di3_function, config.di3_logic, "di3_function", "di3_logic"),
    ]

    for di_name, exp_func, exp_logic, func_key, logic_key in di_configs:
        if exp_func is not None:
            actual_func = params[func_key]
            actual_logic = params[logic_key]
            func_pass = actual_func == exp_func
            logic_pass = actual_logic == exp_logic
            status = "PASS" if (func_pass and logic_pass) else "FAIL"
            if status == "FAIL":
                all_pass = False
            print(f"\n{di_name}: {status}")
            print(
                f"  Function: expected={exp_func} ({get_di_function_name(exp_func)}), "
                f"actual={actual_func} ({get_di_function_name(actual_func)})"
            )
            print(f"  Logic: expected={exp_logic}, actual={actual_logic}")

    return all_pass


def test_initialization(axis: AxisName, verify_only: bool = False):
    """Test motor parameter initialization"""
    print("=" * 60)
    print(f" Motor parameter initialization test - {axis.value} axis")
    print("=" * 60)

    service = ServoService(port=PORT, baudrate=BAUDRATE)
    service.current_axis = axis

    try:
        service.connect()
        print(f"\nConnected to {PORT}")

        # Read parameters before initialization
        print("\n" + "-" * 40)
        print(" Before initialization")
        print("-" * 40)
        params_before = read_current_parameters(service, axis)
        print_parameters(params_before, "Parameters before initialization")

        if not verify_only:
            # Run initialization
            print("\n" + "-" * 40)
            print(" Running initialization")
            print("-" * 40)
            service.initialize_motor_parameters(axis)

            time.sleep(0.2)  # Wait for the write to complete

            # Read parameters after initialization
            print("\n" + "-" * 40)
            print(" After initialization")
            print("-" * 40)
            params_after = read_current_parameters(service, axis)
            print_parameters(params_after, "Parameters after initialization")

        # Verify parameters
        print("\n" + "-" * 40)
        print(" Parameter verification")
        print("-" * 40)
        all_pass = verify_parameters(service, axis)

        print("\n" + "=" * 60)
        if all_pass:
            print(" Test result: PASS")
        else:
            print(" Test result: FAIL - some parameters do not match")
        print("=" * 60)

        return all_pass

    except Exception as e:
        print(f"\nError: {e}")
        return False

    finally:
        service.disconnect()
        print("\nDisconnected")


def main():
    parser = argparse.ArgumentParser(description="Motor parameter initialization test")
    parser.add_argument(
        "--axis",
        type=str,
        choices=["X", "Y", "Z"],
        default="Z",
        help="Axis to test (default: Z)",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Only verify parameters, do not run initialization",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Test all axes",
    )

    args = parser.parse_args()

    if args.all:
        # Test all axes
        results = {}
        for axis in [AxisName.Z3]:  # Currently only the Z axis has DI configured
            results[axis.value] = test_initialization(axis, args.verify_only)
            print("\n")

        print("\n" + "=" * 60)
        print(" Test summary")
        print("=" * 60)
        for axis_name, passed in results.items():
            status = "PASS" if passed else "FAIL"
            print(f"  {axis_name} axis: {status}")
    else:
        # Test the specified axis
        axis = AxisName[args.axis]
        success = test_initialization(axis, args.verify_only)
        sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
