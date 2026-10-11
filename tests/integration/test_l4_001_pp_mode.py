#!/usr/bin/env python3
"""
TC-L4-001: PP mode position motion test

Test objective: verify position motion functionality in Profile Position (PP) mode

Based on the results of the previous test report (2026-01-09):
- The previous test used wrong register addresses (now corrected)
- Previous test result: 4/7 passed
- Problem: position feedback was always 0, motor ran away

Corrections this time:
- Use the correct Modbus addresses (verified against the NiMotion manual)
- Add safety protection measures

Usage:
=====
python3 test_l4_001_pp_mode.py [options]

Options:
  --auto        Skip confirmation prompt, run automatically
  --dry-run     Dry run mode, do not perform actual motion

Safety warning:
=========
1. Confirm no load on the motor shaft, or that the load is secured
2. Confirm no obstacles within the range of motion
3. Confirm the emergency stop button is available
4. Observe the motor state throughout the test
5. If anything abnormal occurs, immediately press Ctrl+C or cut power
"""

import sys
import time
import logging
import argparse
from typing import Optional, Tuple
from dataclasses import dataclass
from enum import IntEnum

# Add project path
sys.path.insert(0, "/home/hds/codes/ServoMotorCreate/CreateServoMotor")

from servo_service.modbus_rtu.client import ModbusClient
from servo_service.serial_comm import SerialPort

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


# ============================================================
# Test configuration - adjusted based on the previous test report
# ============================================================
@dataclass
class TestConfig:
    """
    Test configuration

    PP mode unit notes:
    ================
    - Position: user units (encoder pulses)
    - Velocity: user units/s (not RPM!)
    - Acceleration: user units/s²

    Unit conversion (assuming encoder 10000 pulses/rev):
    - Velocity: user units/s = RPM × 10000 / 60
    - Example: 100 RPM ≈ 16667 user units/s
    - Example: 500 RPM ≈ 83333 user units/s
    """

    # Serial port configuration (consistent with the previous test report)
    port: str = "/dev/ttyUSB0"
    baudrate: int = 115200
    slave_id: int = 0x03  # Z axis address (address used in the previous test report)

    # Motion parameters - PP mode uses user units
    target_position: int = 10000     # Target position (user units, 10000 = 1 rev)
    profile_velocity: int = 50000    # Profile velocity (user units/s, ≈300 RPM)
    profile_acceleration: int = 100000  # Profile acceleration (user units/s²)
    profile_deceleration: int = 100000  # Profile deceleration (user units/s²)

    # Safety limits
    max_velocity_rpm: int = 1000     # Maximum allowed velocity (rpm, for safety monitoring)
    max_position: int = 100000       # Maximum allowed position (user units)
    motion_timeout: float = 10.0     # Motion timeout (seconds)

    # Test options
    require_confirmation: bool = True  # Requires user confirmation
    dry_run: bool = False              # Dry run mode


# ============================================================
# Register address definitions - corrected (per the NiMotion manual)
# ============================================================
class Reg:
    """
    Register addresses - verified against the NiMotion manual

    Comparison with the wrong addresses used in the previous test report:
    | Register       | Wrong addr | Correct addr |
    |------------|----------|----------|
    | Actual position   | 0x03A7   | 0x03C8   |
    | Target position   | 0x03BD   | 0x03E7   |
    | Profile velocity  | 0x03C4   | 0x03F8   |
    | Actual velocity   | 0x03AF   | 0x03D5   |
    | Actual torque     | 0x03BA   | 0x03E3   |
    """

    # Control registers
    CONTROL_WORD = 0x0380           # Control word
    STATUS_WORD = 0x0381            # Status word
    ERROR_CODE = 0x0382             # Error code
    MODES_OF_OPERATION = 0x03C2     # Operation mode setting
    MODES_OF_OPERATION_DISPLAY = 0x03C3  # Operation mode display

    # Position registers (corrected)
    TARGET_POSITION = 0x03E7        # Target position (32-bit) - old: 0x03BD
    POSITION_ACTUAL = 0x03C8        # Actual position (32-bit) - old: 0x03A7
    FOLLOWING_ERROR = 0x0440        # Following error (32-bit)

    # Velocity registers (corrected)
    PROFILE_VELOCITY = 0x03F8       # Profile velocity (32-bit) - old: 0x03C4
    VELOCITY_ACTUAL = 0x03D5        # Actual velocity (32-bit) - old: 0x03AF

    # Acceleration/deceleration registers (corrected)
    PROFILE_ACCELERATION = 0x03FC   # Profile acceleration (32-bit)
    PROFILE_DECELERATION = 0x03FE   # Profile deceleration (32-bit)
    QUICK_STOP_DECEL = 0x0400       # Quick stop deceleration (32-bit)

    # Torque registers (corrected)
    TORQUE_ACTUAL = 0x03E3          # Actual torque - old: 0x03BA

    # Encoder parameters
    ENCODER_INCREMENT = 0x0408      # Encoder increment (608Fh:01)
    MOTOR_REVOLUTIONS = 0x040A      # Motor revolutions (608Fh:02)


class ControlWord:
    """Control word commands"""
    SHUTDOWN = 0x0006               # Shutdown
    SWITCH_ON = 0x0007              # Switch on
    ENABLE_OPERATION = 0x000F       # Enable operation
    DISABLE_VOLTAGE = 0x0000        # Disable voltage
    QUICK_STOP = 0x0002             # Quick stop
    FAULT_RESET = 0x0080            # Fault reset

    # PP mode start motion
    START_ABSOLUTE = 0x001F         # Start absolute position motion
    START_RELATIVE = 0x005F         # Start relative position motion


class StatusMask:
    """Status word masks"""
    STATE_MASK = 0x006F
    READY_TO_SWITCH_ON = 0x0021
    SWITCHED_ON = 0x0023
    OPERATION_ENABLED = 0x0027
    SWITCH_ON_DISABLED = 0x0040
    FAULT = 0x0008
    TARGET_REACHED = 0x0400
    SET_POINT_ACK = 0x1000
    FOLLOWING_ERROR = 0x2000


# ============================================================
# Test class
# ============================================================
class PPModeTest:
    """PP mode position motion test (corresponds to test report TC-L4-001)"""

    def __init__(self, config: TestConfig):
        self.config = config
        self.client: Optional[ModbusClient] = None
        self.initial_position: int = 0
        self.test_results = []

    def connect(self) -> bool:
        """Connect to the motor drive"""
        try:
            logger.info(f"Connecting to {self.config.port} @ {self.config.baudrate}")
            logger.info(f"Target slave: 0x{self.config.slave_id:02X}")

            serial_port = SerialPort(
                port=self.config.port,
                baudrate=self.config.baudrate,
                timeout=0.5
            )
            serial_port.open()

            self.client = ModbusClient(
                serial_port=serial_port,
                timeout=0.5,
                retries=3
            )

            # Test communication
            status = self._read_status()
            logger.info(f"Communication succeeded, status word: 0x{status:04X}")
            return True

        except Exception as e:
            logger.error(f"Connection failed: {e}")
            return False

    def disconnect(self):
        """Disconnect"""
        if self.client:
            try:
                self._write_control(ControlWord.DISABLE_VOLTAGE)
            except:
                pass
            self.client.disconnect()
            logger.info("Disconnected")

    # ============================================================
    # Register read/write methods
    # ============================================================

    def _read_register(self, address: int) -> int:
        """Read 16-bit register"""
        if not self.client:
            raise RuntimeError("Not connected")
        return self.client.read_register(self.config.slave_id, address)

    def _write_register(self, address: int, value: int):
        """Write 16-bit register"""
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
        self.client.write_multiple_registers(
            self.config.slave_id, address, [high, low]
        )

    def _read_status(self) -> int:
        return self._read_register(Reg.STATUS_WORD)

    def _write_control(self, value: int):
        self._write_register(Reg.CONTROL_WORD, value)

    def _read_position(self) -> int:
        return self._read_register_32bit(Reg.POSITION_ACTUAL)

    def _read_velocity(self) -> int:
        return self._read_register_32bit(Reg.VELOCITY_ACTUAL)

    def _get_state_name(self, status: int) -> str:
        """Get state name"""
        if status & StatusMask.FAULT:
            return "Fault"
        state = status & StatusMask.STATE_MASK
        states = {
            0x0000: "Not ready to switch on",
            0x0040: "Switch on disabled",
            0x0021: "Ready to switch on",
            0x0023: "Switched on",
            0x0027: "Operation enabled",
            0x0007: "Quick stop active",
        }
        return states.get(state, f"Unknown(0x{state:04X})")

    def confirm(self, message: str) -> bool:
        """Request user confirmation"""
        if not self.config.require_confirmation:
            return True
        print(f"\n[Confirm] {message}")
        response = input("Continue? (y/n): ").strip().lower()
        return response == 'y'

    def emergency_stop(self):
        """Emergency stop"""
        logger.warning("Executing emergency stop!")
        try:
            self._write_control(ControlWord.QUICK_STOP)
            time.sleep(0.1)
            self._write_control(ControlWord.DISABLE_VOLTAGE)
        except Exception as e:
            logger.error(f"Emergency stop failed: {e}")

    # ============================================================
    # Safety monitoring
    # ============================================================

    def _check_velocity_safety(self) -> bool:
        """Check whether velocity is safe (actual velocity register 606Ch returns rpm)"""
        try:
            velocity = abs(self._read_velocity())
            if velocity > self.config.max_velocity_rpm:
                logger.error(f"Abnormal velocity! {velocity} rpm > {self.config.max_velocity_rpm} rpm")
                self.emergency_stop()
                return False
            return True
        except:
            return True

    # ============================================================
    # Test steps (corresponding to the 7 tests in the test report)
    # ============================================================

    def test_01_check_initial_state(self) -> Tuple[bool, dict]:
        """Test 1: check initial state"""
        result = {}
        try:
            status = self._read_status()
            position = self._read_position()
            mode = self._read_register(Reg.MODES_OF_OPERATION_DISPLAY)

            result = {
                "status_word": f"0x{status:04X}",
                "drive_state": self._get_state_name(status),
                "current_position": f"{position} pulses",
                "current_mode": f"{mode} ({'PP' if mode == 1 else 'Other'})",
            }

            self.initial_position = position
            logger.info(f"Initial state: {result}")

            return True, result

        except Exception as e:
            return False, {"error": str(e)}

    def test_02_set_pp_mode(self) -> Tuple[bool, dict]:
        """Test 2: set PP mode"""
        result = {}
        try:
            # Write PP mode (1)
            self._write_register(Reg.MODES_OF_OPERATION, 1)
            time.sleep(0.1)

            # Read back and verify
            mode = self._read_register(Reg.MODES_OF_OPERATION_DISPLAY)

            result = {
                "written_value": "1 (PP mode)",
                "readback_value": f"{mode} ({'PP mode' if mode == 1 else 'other'})",
            }

            success = (mode == 1)
            return success, result

        except Exception as e:
            return False, {"error": str(e)}

    def test_03_set_motion_parameters(self) -> Tuple[bool, dict]:
        """Test 3: set motion parameters"""
        result = {}
        errors = []

        try:
            # Set profile velocity
            try:
                self._write_register_32bit(Reg.PROFILE_VELOCITY, self.config.profile_velocity)
                vel_read = self._read_register_32bit(Reg.PROFILE_VELOCITY, signed=False)
                result["profile_velocity"] = f"wrote {self.config.profile_velocity}, read back {vel_read}"
            except Exception as e:
                errors.append(f"Profile velocity write failed: {e}")
                result["profile_velocity"] = f"Failed: {e}"

            # Set acceleration
            try:
                self._write_register_32bit(Reg.PROFILE_ACCELERATION, self.config.profile_acceleration)
                acc_read = self._read_register_32bit(Reg.PROFILE_ACCELERATION, signed=False)
                result["profile_acceleration"] = f"wrote {self.config.profile_acceleration}, read back {acc_read}"
            except Exception as e:
                errors.append(f"Acceleration write failed: {e}")
                result["profile_acceleration"] = f"Failed: {e}"

            # Set deceleration
            try:
                self._write_register_32bit(Reg.PROFILE_DECELERATION, self.config.profile_deceleration)
                dec_read = self._read_register_32bit(Reg.PROFILE_DECELERATION, signed=False)
                result["profile_deceleration"] = f"wrote {self.config.profile_deceleration}, read back {dec_read}"
            except Exception as e:
                errors.append(f"Deceleration write failed: {e}")
                result["profile_deceleration"] = f"Failed: {e}"

            success = len(errors) == 0
            return success, result

        except Exception as e:
            return False, {"error": str(e)}

    def test_04_enable_operation(self) -> Tuple[bool, dict]:
        """Test 4: enable operation"""
        result = {}
        try:
            # Step 1: Shutdown
            self._write_control(ControlWord.SHUTDOWN)
            time.sleep(0.1)
            status = self._read_status()
            result["After Shutdown"] = f"{self._get_state_name(status)} (0x{status:04X})"

            # Step 2: Switch On
            self._write_control(ControlWord.SWITCH_ON)
            time.sleep(0.1)
            status = self._read_status()
            result["After Switch On"] = f"{self._get_state_name(status)} (0x{status:04X})"

            # Step 3: Enable Operation
            self._write_control(ControlWord.ENABLE_OPERATION)
            time.sleep(0.1)
            status = self._read_status()
            result["After Enable"] = f"{self._get_state_name(status)} (0x{status:04X})"

            # Check whether enabling succeeded
            state = status & StatusMask.STATE_MASK
            success = (state == StatusMask.OPERATION_ENABLED)

            return success, result

        except Exception as e:
            return False, {"error": str(e)}

    def test_05_execute_position_motion(self) -> Tuple[bool, dict]:
        """Test 5: execute position motion"""
        result = {}

        if self.config.dry_run:
            return True, {"note": "Dry run mode - skipping actual motion"}

        try:
            # Record start position
            start_pos = self._read_position()
            target_pos = start_pos + self.config.target_position

            result["start_position"] = f"{start_pos} pulses"
            result["target_position"] = f"{target_pos} pulses"

            # Set target position
            self._write_register_32bit(Reg.TARGET_POSITION, target_pos)

            # Trigger motion (using absolute position)
            self._write_control(ControlWord.ENABLE_OPERATION)
            time.sleep(0.05)
            self._write_control(ControlWord.START_ABSOLUTE)

            result["trigger_control_word"] = f"0x{ControlWord.START_ABSOLUTE:04X}"

            # Check SET_POINT_ACK
            time.sleep(0.1)
            status = self._read_status()
            set_point_ack = bool(status & StatusMask.SET_POINT_ACK)
            result["SET_POINT_ACK"] = str(set_point_ack)

            # Wait for motion to complete
            start_time = time.time()
            motion_detected = False

            while time.time() - start_time < self.config.motion_timeout:
                status = self._read_status()
                position = self._read_position()
                velocity = self._read_velocity()

                # Safety check: is the velocity abnormal (actual velocity register returns rpm)
                if abs(velocity) > self.config.max_velocity_rpm:
                    self.emergency_stop()
                    result["error"] = f"Abnormal velocity: {velocity} rpm > {self.config.max_velocity_rpm} rpm"
                    return False, result

                # Motion detected
                if abs(position - start_pos) > 10 or abs(velocity) > 10:
                    motion_detected = True

                # Check target reached
                if status & StatusMask.TARGET_REACHED:
                    final_pos = self._read_position()
                    result["TARGET_REACHED"] = "True"
                    result["final_position"] = f"{final_pos} pulses"
                    result["position_error"] = f"{final_pos - target_pos} pulses"
                    result["motion_detected"] = str(motion_detected)
                    return True, result

                # Check fault
                if status & StatusMask.FAULT:
                    error_code = self._read_register(Reg.ERROR_CODE)
                    result["error"] = f"Fault 0x{error_code:04X}"
                    self.emergency_stop()
                    return False, result

                time.sleep(0.1)

            # Timeout
            final_pos = self._read_position()
            result["TARGET_REACHED"] = "False (timeout)"
            result["final_position"] = f"{final_pos} pulses"
            result["motion_detected"] = str(motion_detected)

            self.emergency_stop()
            return False, result

        except Exception as e:
            self.emergency_stop()
            return False, {"error": str(e)}

    def test_06_return_to_origin(self) -> Tuple[bool, dict]:
        """Test 6: return to origin"""
        result = {}

        if self.config.dry_run:
            return True, {"note": "Dry run mode - skipped"}

        try:
            # Set target to the initial position
            self._write_register_32bit(Reg.TARGET_POSITION, self.initial_position)

            # Re-trigger motion
            self._write_control(ControlWord.ENABLE_OPERATION)
            time.sleep(0.05)
            self._write_control(ControlWord.START_ABSOLUTE)

            # Wait for completion
            start_time = time.time()
            while time.time() - start_time < self.config.motion_timeout:
                status = self._read_status()
                position = self._read_position()

                if status & StatusMask.TARGET_REACHED:
                    result["final_position"] = f"{position} pulses"
                    result["initial_position"] = f"{self.initial_position} pulses"
                    return True, result

                if status & StatusMask.FAULT:
                    break

                time.sleep(0.1)

            position = self._read_position()
            result["final_position"] = f"{position} pulses"
            result["status"] = "Timeout or fault"
            return False, result

        except Exception as e:
            return False, {"error": str(e)}

    def test_07_disable_operation(self) -> Tuple[bool, dict]:
        """Test 7: disable operation"""
        result = {}
        try:
            self._write_control(ControlWord.DISABLE_VOLTAGE)
            time.sleep(0.1)

            status = self._read_status()
            result["final_state"] = f"{self._get_state_name(status)} (0x{status:04X})"

            return True, result

        except Exception as e:
            return False, {"error": str(e)}

    # ============================================================
    # Run all tests
    # ============================================================

    def run_all_tests(self):
        """Run all tests"""
        tests = [
            ("Check initial state", self.test_01_check_initial_state),
            ("Set PP mode", self.test_02_set_pp_mode),
            ("Set motion parameters", self.test_03_set_motion_parameters),
            ("Enable operation", self.test_04_enable_operation),
            ("Execute position motion", self.test_05_execute_position_motion),
            ("Return to origin", self.test_06_return_to_origin),
            ("Disable operation", self.test_07_disable_operation),
        ]

        print("\n" + "=" * 60)
        print("TC-L4-001: PP mode position motion test")
        print("=" * 60)
        print(f"Test device: {self.config.port}")
        print(f"Target slave: 0x{self.config.slave_id:02X} (Z axis)")
        print(f"Target position: +{self.config.target_position} user units")
        print(f"Profile velocity: {self.config.profile_velocity} user units/s")
        print(f"Dry run mode: {self.config.dry_run}")
        print("=" * 60)

        if not self.confirm("Start test?"):
            print("Test cancelled")
            return

        self.test_results = []
        passed = 0
        failed = 0

        for i, (name, test_func) in enumerate(tests, 1):
            print(f"\n--- Test {i}: {name} ---")

            # Critical tests require confirmation
            if name in ["Enable operation", "Execute position motion"] and not self.config.dry_run:
                if not self.confirm(f"About to execute: {name}"):
                    self.test_results.append((name, False, {"note": "User skipped"}))
                    failed += 1
                    continue

            try:
                success, result = test_func()
                self.test_results.append((name, success, result))

                status = "PASS" if success else "FAIL"
                print(f"[{status}] {name}")
                for key, value in result.items():
                    print(f"  {key}: {value}")

                if success:
                    passed += 1
                else:
                    failed += 1

                # Stop if a critical test fails
                if not success and name in ["Enable operation", "Execute position motion"]:
                    print("\nCritical test failed, stopping remaining tests")
                    break

            except Exception as e:
                self.test_results.append((name, False, {"error": str(e)}))
                print(f"[Error] {name}: {e}")
                failed += 1
                break

        # Summary
        print("\n" + "=" * 60)
        print("Test results summary")
        print("=" * 60)

        for name, success, result in self.test_results:
            status = "PASS" if success else "FAIL"
            print(f"  [{status}] {name}")

        total = passed + failed
        print(f"\nTotal: {passed}/{total} passed, {failed}/{total} failed")
        print("=" * 60)


# ============================================================
# Main program
# ============================================================
def main():
    """Main program"""

    # Parse command line arguments
    parser = argparse.ArgumentParser(description="TC-L4-001: PP mode position motion test")
    parser.add_argument("--auto", action="store_true", help="Skip confirmation prompt, run automatically")
    parser.add_argument("--dry-run", action="store_true", help="Dry run mode, do not perform actual motion")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=0x03, help="Slave address (default: 3)")
    args = parser.parse_args()

    # Encoder resolution (used for display conversion)
    encoder_resolution = 10000  # pulses/rev

    config = TestConfig(
        port=args.port,
        baudrate=115200,
        slave_id=args.slave_id,

        # Motion parameters - PP mode uses user units
        target_position=10000,       # 10000 user units = 1 rev
        profile_velocity=50000,      # 50000 user units/s ≈ 300 RPM
        profile_acceleration=100000, # user units/s²
        profile_deceleration=100000, # user units/s²

        # Safety limits
        max_velocity_rpm=1000,       # Maximum velocity (rpm)
        max_position=100000,         # Maximum position (user units)
        motion_timeout=10.0,

        # Options - set from command line arguments
        require_confirmation=not args.auto,
        dry_run=args.dry_run,
    )

    # Compute converted values
    velocity_rpm = config.profile_velocity * 60 / encoder_resolution
    position_rev = config.target_position / encoder_resolution

    # Safety warning
    print("""
============================================================
                      SAFETY WARNING
============================================================
  This test will make the motor perform position motion

  Before testing, please confirm:
  1. No load on the motor shaft, or the load is firmly secured
  2. No obstacles within the range of motion
  3. Emergency stop button available
  4. Power can be cut quickly

  If anything abnormal occurs, immediately press Ctrl+C or cut power!
============================================================
""")

    print("Test parameters (PP mode uses user units):")
    print(f"  Serial port: {config.port}")
    print(f"  Slave address: 0x{config.slave_id:02X}")
    print(f"  Target position: {config.target_position} user units ({position_rev:.2f} rev)")
    print(f"  Profile velocity: {config.profile_velocity} user units/s (≈{velocity_rpm:.0f} RPM)")
    print(f"  Profile acceleration: {config.profile_acceleration} user units/s²")
    print(f"  Profile deceleration: {config.profile_deceleration} user units/s²")
    print(f"  Max allowed velocity: {config.max_velocity_rpm} RPM")
    print(f"  Dry run mode: {config.dry_run}")
    print(f"  Auto mode: {args.auto}")
    print()

    if not args.auto:
        response = input("Confirm parameters and start test? (y/n): ").strip().lower()
        if response != 'y':
            print("Cancelled")
            return
    else:
        print("Auto mode: skipping confirmation, starting test...")

    test = PPModeTest(config)

    try:
        if not test.connect():
            print("Connection failed")
            return

        test.run_all_tests()

    except KeyboardInterrupt:
        print("\n\nUser interrupted!")
        test.emergency_stop()

    finally:
        test.disconnect()


if __name__ == "__main__":
    main()
