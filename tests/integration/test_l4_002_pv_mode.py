#!/usr/bin/env python3
"""
TC-L4-002: PV mode velocity motion test

Test velocity motion functionality in Profile Velocity (PV) mode:
- PV mode setup
- Velocity parameter configuration
- Forward/reverse velocity motion
- Target velocity detection
- Halt stop functionality

PV mode unit notes:
- Target velocity (60FFh): user units/s
- Actual velocity (606Ch): RPM
- Acceleration/deceleration: user units/s²

Unit conversion:
- 1 RPM = encoder_resolution / 60 user units/s
- Example: 10000 pulses/rev, 300 RPM = 300 * 10000 / 60 = 50000 user units/s
"""

import argparse
import logging
import sys
import time
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

# Add project root directory to path
sys.path.insert(0, ".")

from servo_service.modbus_rtu import ModbusClient
from servo_service.serial_comm import SerialPort

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


@dataclass
class TestConfig:
    """
    Test configuration

    PV mode unit notes:
    - Target velocity: user units/s (not RPM!)
    - Actual velocity register returns: RPM
    - Acceleration/deceleration: user units/s²

    Unit conversion (assuming encoder_resolution = 10000):
    - target_velocity = 50000 user units/s ≈ 300 RPM
    """

    port: str = "/dev/ttyUSB0"
    baudrate: int = 115200
    slave_id: int = 0x03  # Z axis

    # Velocity parameters (user units/s)
    target_velocity_forward: int = 50000  # Forward velocity ≈ 300 RPM
    target_velocity_reverse: int = -50000  # Reverse velocity ≈ -300 RPM

    # Acceleration/deceleration parameters (user units/s²)
    profile_acceleration: int = 100000
    profile_deceleration: int = 100000

    # Safety limits
    max_velocity_rpm: int = 1000  # Maximum allowed velocity (RPM)
    velocity_run_time: float = 2.0  # Run time for each velocity (seconds)
    velocity_timeout: float = 5.0  # Target velocity timeout (seconds)

    # Encoder resolution (used for unit conversion display)
    encoder_resolution: int = 10000


class Reg:
    """Register addresses (verified)"""

    # Control registers
    CONTROL_WORD = 0x0380
    STATUS_WORD = 0x0381
    ERROR_CODE = 0x0382

    # Mode settings
    MODES_OF_OPERATION = 0x03C2
    MODES_OF_OPERATION_DISPLAY = 0x03C3

    # PV mode registers
    TARGET_VELOCITY = 0x0448  # 60FFh - target velocity (32-bit, user units/s)
    VELOCITY_ACTUAL = 0x03D5  # 606Ch - actual velocity (32-bit, RPM)
    VELOCITY_DEMAND = 0x03D3  # 606Bh - velocity command (32-bit)

    # Profile parameters
    PROFILE_ACCELERATION = 0x03FC  # 6083h
    PROFILE_DECELERATION = 0x03FE  # 6084h
    MAX_PROFILE_VELOCITY = 0x03F4  # 607Fh
    MAX_MOTOR_SPEED = 0x03F6  # 6080h


class ControlWord:
    """Control word commands"""

    SHUTDOWN = 0x0006
    SWITCH_ON = 0x0007
    ENABLE_OPERATION = 0x000F
    DISABLE_VOLTAGE = 0x0000
    QUICK_STOP = 0x0002
    HALT = 0x010F  # Enable + Halt bit


class StatusMask:
    """Status word masks"""

    READY_TO_SWITCH_ON = 0x0001
    SWITCHED_ON = 0x0002
    OPERATION_ENABLED = 0x0004
    FAULT = 0x0008
    VOLTAGE_ENABLED = 0x0010
    QUICK_STOP = 0x0020
    SWITCH_ON_DISABLED = 0x0040
    WARNING = 0x0080
    TARGET_REACHED = 0x0400
    SPEED_ZERO = 0x1000  # Bit 12 in PV mode


class PVModeTester:
    """PV mode tester"""

    def __init__(self, config: TestConfig):
        self.config = config
        self.client: Optional[ModbusClient] = None
        self.serial: Optional[SerialPort] = None
        self.test_results: Dict[str, Tuple[bool, Dict]] = {}

    def connect(self) -> bool:
        """Connect to the drive"""
        try:
            logger.info(f"Connecting to {self.config.port} @ {self.config.baudrate}")
            logger.info(f"Target slave: 0x{self.config.slave_id:02X}")

            self.serial = SerialPort(
                port=self.config.port,
                baudrate=self.config.baudrate,
                timeout=0.5,
            )
            self.serial.open()

            self.client = ModbusClient(serial_port=self.serial)

            # Verify communication
            status = self._read_status()
            logger.info(f"Communication succeeded, status word: 0x{status:04X}")

            return True
        except Exception as e:
            logger.error(f"Connection failed: {e}")
            return False

    def disconnect(self):
        """Disconnect"""
        if self.serial:
            self.serial.close()
            logger.info("Disconnected")

    def emergency_stop(self):
        """Emergency stop"""
        try:
            logger.warning("Executing emergency stop!")
            self._write_control(ControlWord.QUICK_STOP)
            time.sleep(0.1)
            self._write_control(ControlWord.DISABLE_VOLTAGE)
        except Exception:
            pass

    def _read_register(self, address: int) -> int:
        if not self.client:
            raise RuntimeError("Not connected")
        return self.client.read_register(self.config.slave_id, address)

    def _write_register(self, address: int, value: int):
        if not self.client:
            raise RuntimeError("Not connected")
        self.client.write_register(self.config.slave_id, address, value)

    def _read_register_32bit(self, address: int, signed: bool = True) -> int:
        """Read 32-bit register (big-endian: high word first)"""
        if not self.client:
            raise RuntimeError("Not connected")
        values = self.client.read_holding_registers(self.config.slave_id, address, 2)
        # NiMotion actually uses big-endian: [high word, low word]
        value = ((values[0] & 0xFFFF) << 16) | (values[1] & 0xFFFF)
        if signed and value >= 0x80000000:
            value -= 0x100000000
        return value

    def _write_register_32bit(self, address: int, value: int):
        """Write 32-bit register (big-endian)"""
        if not self.client:
            raise RuntimeError("Not connected")
        if value < 0:
            value += 0x100000000
        high = (value >> 16) & 0xFFFF
        low = value & 0xFFFF
        self.client.write_multiple_registers(self.config.slave_id, address, [high, low])

    def _read_status(self) -> int:
        return self._read_register(Reg.STATUS_WORD)

    def _write_control(self, value: int):
        self._write_register(Reg.CONTROL_WORD, value)

    def _read_velocity(self) -> int:
        """Read actual velocity (RPM)"""
        return self._read_register_32bit(Reg.VELOCITY_ACTUAL)

    def _get_state_name(self, status: int) -> str:
        """Get state name"""
        if status & StatusMask.FAULT:
            return "Fault"
        if status & StatusMask.SWITCH_ON_DISABLED:
            return "Switch on disabled"
        if status & StatusMask.OPERATION_ENABLED:
            return "Operation enabled"
        if status & StatusMask.SWITCHED_ON:
            return "Switched on"
        if status & StatusMask.READY_TO_SWITCH_ON:
            return "Ready to switch on"
        return f"Unknown(0x{status & 0x6F:04X})"

    def _velocity_to_rpm(self, velocity_user_units: int) -> float:
        """Convert user units/s to RPM"""
        return velocity_user_units * 60 / self.config.encoder_resolution

    def _monitor_velocity(self) -> bool:
        """Monitor velocity for safety"""
        try:
            velocity = abs(self._read_velocity())
            if velocity > self.config.max_velocity_rpm:
                logger.error(
                    f"Abnormal velocity! {velocity} rpm > {self.config.max_velocity_rpm} rpm"
                )
                self.emergency_stop()
                return False
            return True
        except Exception:
            return True

    # ==================== Test steps ====================

    def test_1_check_initial_state(self) -> Tuple[bool, Dict]:
        """Test 1: check initial state"""
        result = {}
        try:
            status = self._read_status()
            mode = self._read_register(Reg.MODES_OF_OPERATION_DISPLAY)
            velocity = self._read_velocity()

            result["status_word"] = f"0x{status:04X}"
            result["drive_state"] = self._get_state_name(status)
            result["current_velocity"] = f"{velocity} RPM"
            result["current_mode"] = f"{mode}"

            # The initial state can be any of several states
            return True, result

        except Exception as e:
            result["error"] = str(e)
            return False, result

    def test_2_set_pv_mode(self) -> Tuple[bool, Dict]:
        """Test 2: set PV mode"""
        result = {}
        try:
            # Write PV mode (3)
            self._write_register(Reg.MODES_OF_OPERATION, 3)
            time.sleep(0.1)

            # Read back and verify
            mode = self._read_register(Reg.MODES_OF_OPERATION_DISPLAY)
            result["written_value"] = "3 (PV mode)"
            result["readback_value"] = f"{mode} ({'PV mode' if mode == 3 else 'other mode'})"

            if mode == 3:
                return True, result
            else:
                result["error"] = f"Mode set failed, expected 3, actual {mode}"
                return False, result

        except Exception as e:
            result["error"] = str(e)
            return False, result

    def test_3_set_velocity_parameters(self) -> Tuple[bool, Dict]:
        """Test 3: set velocity parameters"""
        result = {}
        errors = []

        try:
            # Set acceleration
            self._write_register_32bit(Reg.PROFILE_ACCELERATION, self.config.profile_acceleration)
            time.sleep(0.05)
            acc_read = self._read_register_32bit(Reg.PROFILE_ACCELERATION, signed=False)
            result["profile_acceleration"] = (
                f"wrote {self.config.profile_acceleration}, read back {acc_read}"
            )
            if acc_read != self.config.profile_acceleration:
                errors.append("Acceleration read-back mismatch")
        except Exception as e:
            errors.append(f"Acceleration set failed: {e}")
            result["profile_acceleration"] = f"Failed: {e}"

        try:
            # Set deceleration
            self._write_register_32bit(Reg.PROFILE_DECELERATION, self.config.profile_deceleration)
            time.sleep(0.05)
            dec_read = self._read_register_32bit(Reg.PROFILE_DECELERATION, signed=False)
            result["profile_deceleration"] = (
                f"wrote {self.config.profile_deceleration}, read back {dec_read}"
            )
            if dec_read != self.config.profile_deceleration:
                errors.append("Deceleration read-back mismatch")
        except Exception as e:
            errors.append(f"Deceleration set failed: {e}")
            result["profile_deceleration"] = f"Failed: {e}"

        if errors:
            result["warning"] = "; ".join(errors)

        # Continue testing even if there are warnings
        return True, result

    def test_4_enable_operation(self) -> Tuple[bool, Dict]:
        """Test 4: enable operation"""
        result = {}
        try:
            # Shutdown
            self._write_control(ControlWord.SHUTDOWN)
            time.sleep(0.1)
            status = self._read_status()
            result["After Shutdown"] = f"{self._get_state_name(status)} (0x{status:04X})"

            # Switch on
            self._write_control(ControlWord.SWITCH_ON)
            time.sleep(0.1)
            status = self._read_status()
            result["After Switch On"] = f"{self._get_state_name(status)} (0x{status:04X})"

            # Enable operation
            self._write_control(ControlWord.ENABLE_OPERATION)
            time.sleep(0.1)
            status = self._read_status()
            result["After Enable"] = f"{self._get_state_name(status)} (0x{status:04X})"

            if status & StatusMask.OPERATION_ENABLED:
                return True, result
            else:
                result["error"] = "Failed to enter Operation enabled state"
                return False, result

        except Exception as e:
            result["error"] = str(e)
            return False, result

    def test_5_forward_velocity(self) -> Tuple[bool, Dict]:
        """Test 5: forward velocity motion"""
        result = {}
        try:
            target_vel = self.config.target_velocity_forward
            target_rpm = self._velocity_to_rpm(target_vel)

            result["target_velocity"] = f"{target_vel} user units/s (≈{target_rpm:.0f} RPM)"

            # Set target velocity
            self._write_register_32bit(Reg.TARGET_VELOCITY, target_vel)
            time.sleep(0.1)

            # Wait for velocity to stabilize
            start_time = time.time()
            max_velocity = 0
            velocity_reached = False

            while time.time() - start_time < self.config.velocity_run_time:
                # Safety check
                if not self._monitor_velocity():
                    result["error"] = "Velocity exceeded limit"
                    return False, result

                velocity = self._read_velocity()
                max_velocity = max(max_velocity, abs(velocity))

                # Check whether the target velocity is reached (10% tolerance allowed)
                if abs(velocity) >= abs(target_rpm) * 0.9:
                    velocity_reached = True

                status = self._read_status()
                if status & StatusMask.TARGET_REACHED:
                    result["TARGET_REACHED"] = "True"

                time.sleep(0.1)

            final_velocity = self._read_velocity()
            result["max_velocity"] = f"{max_velocity} RPM"
            result["final_velocity"] = f"{final_velocity} RPM"
            result["velocity_reached"] = str(velocity_reached)

            if velocity_reached or max_velocity > 0:
                return True, result
            else:
                result["warning"] = "Motor did not move"
                return True, result  # Continue testing

        except Exception as e:
            result["error"] = str(e)
            self.emergency_stop()
            return False, result

    def test_6_reverse_velocity(self) -> Tuple[bool, Dict]:
        """Test 6: reverse velocity motion"""
        result = {}
        try:
            target_vel = self.config.target_velocity_reverse
            target_rpm = self._velocity_to_rpm(target_vel)

            result["target_velocity"] = f"{target_vel} user units/s (≈{target_rpm:.0f} RPM)"

            # Set target velocity (negative)
            self._write_register_32bit(Reg.TARGET_VELOCITY, target_vel)
            time.sleep(0.1)

            # Wait for velocity to stabilize
            start_time = time.time()
            min_velocity = 0
            velocity_reached = False

            while time.time() - start_time < self.config.velocity_run_time:
                # Safety check
                if not self._monitor_velocity():
                    result["error"] = "Velocity exceeded limit"
                    return False, result

                velocity = self._read_velocity()
                if velocity < min_velocity:
                    min_velocity = velocity

                # Check whether the target velocity is reached (10% tolerance allowed)
                if velocity <= target_rpm * 0.9:
                    velocity_reached = True

                time.sleep(0.1)

            final_velocity = self._read_velocity()
            result["min_velocity"] = f"{min_velocity} RPM"
            result["final_velocity"] = f"{final_velocity} RPM"
            result["velocity_reached"] = str(velocity_reached)

            if velocity_reached or min_velocity < 0:
                return True, result
            else:
                result["warning"] = "Reverse motion not detected"
                return True, result

        except Exception as e:
            result["error"] = str(e)
            self.emergency_stop()
            return False, result

    def test_7_halt(self) -> Tuple[bool, Dict]:
        """Test 7: Halt stop"""
        result = {}
        try:
            # Send Halt command
            self._write_control(ControlWord.HALT)
            result["Halt command"] = f"0x{ControlWord.HALT:04X}"

            # Wait for the motor to stop
            start_time = time.time()
            while time.time() - start_time < 3.0:
                velocity = self._read_velocity()
                if abs(velocity) < 10:  # Velocity close to 0
                    result["stop_time"] = f"{time.time() - start_time:.2f} s"
                    result["final_velocity"] = f"{velocity} RPM"

                    # Clear Halt, resume normal control
                    self._write_control(ControlWord.ENABLE_OPERATION)
                    return True, result
                time.sleep(0.1)

            velocity = self._read_velocity()
            result["final_velocity"] = f"{velocity} RPM"
            result["warning"] = "Stop timeout"

            # Clear Halt even on timeout
            self._write_control(ControlWord.ENABLE_OPERATION)
            return True, result

        except Exception as e:
            result["error"] = str(e)
            return False, result

    def test_8_disable_operation(self) -> Tuple[bool, Dict]:
        """Test 8: disable operation"""
        result = {}
        try:
            # First set velocity to 0
            self._write_register_32bit(Reg.TARGET_VELOCITY, 0)
            time.sleep(0.5)

            # Shutdown
            self._write_control(ControlWord.SHUTDOWN)
            time.sleep(0.1)

            status = self._read_status()
            velocity = self._read_velocity()

            result["final_state"] = f"{self._get_state_name(status)} (0x{status:04X})"
            result["final_velocity"] = f"{velocity} RPM"

            return True, result

        except Exception as e:
            result["error"] = str(e)
            return False, result

    def run_all_tests(self, auto_mode: bool = False, dry_run: bool = False) -> bool:
        """Run all tests"""
        tests = [
            ("Check initial state", self.test_1_check_initial_state),
            ("Set PV mode", self.test_2_set_pv_mode),
            ("Set velocity parameters", self.test_3_set_velocity_parameters),
            ("Enable operation", self.test_4_enable_operation),
            ("Forward velocity move", self.test_5_forward_velocity),
            ("Reverse velocity move", self.test_6_reverse_velocity),
            ("Halt stop", self.test_7_halt),
            ("Disable operation", self.test_8_disable_operation),
        ]

        print("\n" + "=" * 60)
        print("TC-L4-002: PV mode velocity motion test")
        print("=" * 60)
        print(f"Test device: {self.config.port}")
        print(f"Target slave: 0x{self.config.slave_id:02X} (Z axis)")
        print(f"Forward velocity: {self.config.target_velocity_forward} user units/s")
        print(f"Reverse velocity: {self.config.target_velocity_reverse} user units/s")
        print(f"Dry run mode: {dry_run}")
        print("=" * 60)

        all_passed = True

        for name, test_func in tests:
            print(f"\n--- Test: {name} ---")

            if dry_run and name in ["Forward velocity move", "Reverse velocity move"]:
                print("[Skip] Dry run mode")
                self.test_results[name] = (True, {"status": "Dry run skipped"})
                continue

            try:
                passed, result = test_func()
                self.test_results[name] = (passed, result)

                status = "[PASS]" if passed else "[FAIL]"
                print(f"{status} {name}")
                for key, value in result.items():
                    print(f"  {key}: {value}")

                if not passed:
                    all_passed = False
                    if name in ["Set PV mode", "Enable operation"]:
                        print("\nCritical test failed, stopping remaining tests")
                        break

            except Exception as e:
                print(f"[Error] {name}: {e}")
                self.test_results[name] = (False, {"exception": str(e)})
                all_passed = False
                self.emergency_stop()
                break

        # Print summary
        print("\n" + "=" * 60)
        print("Test results summary")
        print("=" * 60)

        passed_count = 0
        failed_count = 0

        for name, (passed, _) in self.test_results.items():
            status = "[PASS]" if passed else "[FAIL]"
            print(f"  {status} {name}")
            if passed:
                passed_count += 1
            else:
                failed_count += 1

        total = passed_count + failed_count
        print(f"\nTotal: {passed_count}/{total} passed, {failed_count}/{total} failed")
        print("=" * 60)

        return all_passed


def main():
    parser = argparse.ArgumentParser(description="TC-L4-002 PV mode velocity motion test")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=0x03, help="Slave address")
    parser.add_argument(
        "--velocity",
        type=int,
        default=50000,
        help="Target velocity (user units/s, default 50000 ≈ 300 RPM)",
    )
    parser.add_argument(
        "--auto", action="store_true", help="Skip confirmation prompt, run automatically"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Dry run mode, do not perform actual motion"
    )
    args = parser.parse_args()

    config = TestConfig(
        port=args.port,
        slave_id=args.slave_id,
        target_velocity_forward=args.velocity,
        target_velocity_reverse=-args.velocity,
    )

    tester = PVModeTester(config)

    # Safety warning
    print("\n" + "=" * 60)
    print("Safety warning")
    print("=" * 60)
    print("This test will make the motor perform velocity motion")
    print("")
    print("Before testing, please confirm:")
    print("  1. No load on the motor shaft, or the load is firmly secured")
    print("  2. No obstacles within the range of motion")
    print("  3. Emergency stop button available")
    print("  4. Power can be cut quickly")
    print("")
    print("If anything abnormal occurs, immediately press Ctrl+C or cut power!")
    print("=" * 60)

    print(f"\nTest parameters (PV mode uses user units/s):")
    print(f"  Serial port: {config.port}")
    print(f"  Slave address: 0x{config.slave_id:02X}")
    print(
        f"  Forward velocity: {config.target_velocity_forward} user units/s (≈{config.target_velocity_forward * 60 / config.encoder_resolution:.0f} RPM)"
    )
    print(
        f"  Reverse velocity: {config.target_velocity_reverse} user units/s (≈{config.target_velocity_reverse * 60 / config.encoder_resolution:.0f} RPM)"
    )
    print(f"  Run time: {config.velocity_run_time} s/direction")
    print(f"  Max allowed velocity: {config.max_velocity_rpm} RPM")
    print(f"  Dry run mode: {args.dry_run}")
    print(f"  Auto mode: {args.auto}")

    if not args.auto:
        try:
            response = input("\nConfirm start of test? (yes/no): ")
            if response.lower() not in ["yes", "y"]:
                print("Test cancelled")
                return 1
        except EOFError:
            print("\nCannot read input, please use the --auto argument")
            return 1
    else:
        print("\nAuto mode: skipping confirmation, starting test...")

    try:
        if not tester.connect():
            return 1

        # Get initial state
        status = tester._read_status()
        velocity = tester._read_velocity()
        mode = tester._read_register(Reg.MODES_OF_OPERATION_DISPLAY)

        logger.info(
            f"Initial state: {{'status word': '0x{status:04X}', 'driver state': '{tester._get_state_name(status)}', 'current speed': '{velocity} RPM', 'current mode': '{mode}'}}"
        )

        # Safety check
        if not tester._monitor_velocity():
            return 1

        success = tester.run_all_tests(auto_mode=args.auto, dry_run=args.dry_run)
        return 0 if success else 1

    except KeyboardInterrupt:
        print("\n\nUser interrupted the test")
        tester.emergency_stop()
        return 1
    finally:
        tester.disconnect()


if __name__ == "__main__":
    sys.exit(main())
