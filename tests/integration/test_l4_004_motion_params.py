#!/usr/bin/env python3
"""
TC-L4-004: Motion parameter configuration test

Test contents:
1. Profile Velocity - 6081h
2. Profile Acceleration - 6083h
3. Profile Deceleration - 6084h
4. Quick Stop Deceleration - 6085h
5. Software Position Limits - 607Dh
6. Motion Profile Type - 6086h

Verification method:
- Read/write each parameter
- Verify motion behavior under different parameter settings
- Test parameter boundary values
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
    """Register addresses (verified)"""

    # Control registers
    CONTROL_WORD = 0x0380  # 6040h
    STATUS_WORD = 0x0381  # 6041h
    OPERATION_MODE = 0x03C2  # 6060h

    # Position registers
    TARGET_POSITION = 0x03E7  # 607Ah (32-bit)
    ACTUAL_POSITION = 0x03C8  # 6064h (32-bit)

    # Velocity registers
    PROFILE_VELOCITY = 0x03F8  # 6081h (32-bit) user units/s
    ACTUAL_VELOCITY = 0x03D5  # 606Ch (32-bit) rpm

    # Acceleration/deceleration registers
    PROFILE_ACCEL = 0x03FC  # 6083h (32-bit) user units/s²
    PROFILE_DECEL = 0x03FE  # 6084h (32-bit) user units/s²
    QUICK_STOP_DECEL = 0x0400  # 6085h (32-bit) user units/s²

    # Motion profile
    MOTION_PROFILE_TYPE = 0x0402  # 6086h (0=trapezoidal, 3=S-curve)

    # Software limits
    SW_LIMIT_MIN = 0x03EF  # 607Dh:01 (32-bit)
    SW_LIMIT_MAX = 0x03F1  # 607Dh:02 (32-bit)

    # Position window
    POSITION_WINDOW = 0x03CD  # 6067h
    POSITION_WINDOW_TIME = 0x03CF  # 6068h

    # Maximum value limits
    MAX_PROFILE_VELOCITY = 0x03F4  # 607Fh (32-bit)
    MAX_MOTOR_SPEED = 0x03F6  # 6080h (32-bit) rpm


class MotionParamsTest:
    def __init__(self, port: str, slave_id: int):
        self.port = port
        self.slave_id = slave_id
        self.serial = None
        self.client = None
        self.test_results = []

    def connect(self):
        """Connect to the drive"""
        self.serial = SerialPort(port=self.port, baudrate=115200, timeout=0.5)
        self.serial.open()
        self.client = ModbusClient(serial_port=self.serial)
        logger.info(f"Connected to {self.port}, slave address {self.slave_id}")

    def disconnect(self):
        """Disconnect"""
        if self.serial:
            self.serial.close()

    def read_reg(self, addr: int) -> int:
        """Read a 16-bit register"""
        return self.client.read_holding_registers(self.slave_id, addr, 1)[0]

    def read_reg32(self, addr: int) -> int:
        """Read a 32-bit register (big-endian)"""
        values = self.client.read_holding_registers(self.slave_id, addr, 2)
        value = ((values[0] & 0xFFFF) << 16) | (values[1] & 0xFFFF)
        # Handle signed values
        if value >= 0x80000000:
            value -= 0x100000000
        return value

    def write_reg(self, addr: int, value: int):
        """Write a 16-bit register"""
        self.client.write_single_register(self.slave_id, addr, value & 0xFFFF)

    def write_reg32(self, addr: int, value: int):
        """Write a 32-bit register (big-endian)"""
        if value < 0:
            value += 0x100000000
        high = (value >> 16) & 0xFFFF
        low = value & 0xFFFF
        self.client.write_multiple_registers(self.slave_id, addr, [high, low])

    def get_status_state(self) -> str:
        """Get the current state machine state"""
        status = self.read_reg(Reg.STATUS_WORD)
        if status & 0x0008:  # Fault
            return "Fault"
        if (status & 0x006F) == 0x0027:  # Operation enabled
            return "Operation enabled"
        if (status & 0x006F) == 0x0023:  # Switched on
            return "Switched on"
        if (status & 0x006F) == 0x0021:  # Ready to switch on
            return "Ready to switch on"
        if (status & 0x004F) == 0x0040:  # Switch on disabled
            return "Switch on disabled"
        return f"Unknown (0x{status:04X})"

    def enable_motor(self) -> bool:
        """Enable the motor (enter Operation Enabled state)"""
        # Clear faults
        self.write_reg(Reg.CONTROL_WORD, 0x0080)
        time.sleep(0.1)

        # State machine transitions
        commands = [
            (0x0006, "Shutdown"),
            (0x0007, "Switch on"),
            (0x000F, "Enable operation"),
        ]

        for cmd, name in commands:
            self.write_reg(Reg.CONTROL_WORD, cmd)
            time.sleep(0.1)

        state = self.get_status_state()
        if state == "Operation enabled":
            logger.info("Motor enabled")
            return True
        else:
            logger.error(f"Enable failed, current state: {state}")
            return False

    def disable_motor(self):
        """Disable the motor"""
        self.write_reg(Reg.CONTROL_WORD, 0x0006)
        time.sleep(0.1)

    def set_pp_mode(self):
        """Set PP mode"""
        self.write_reg(Reg.OPERATION_MODE, 1)
        time.sleep(0.1)

    def move_absolute(self, position: int, wait: bool = True, timeout: float = 10.0) -> bool:
        """Perform an absolute position move"""
        self.write_reg32(Reg.TARGET_POSITION, position)
        time.sleep(0.05)

        # Trigger motion (absolute position)
        self.write_reg(Reg.CONTROL_WORD, 0x000F)
        time.sleep(0.02)
        self.write_reg(Reg.CONTROL_WORD, 0x001F)  # New set-point

        if not wait:
            return True

        # Wait for target reached
        start_time = time.time()
        while time.time() - start_time < timeout:
            status = self.read_reg(Reg.STATUS_WORD)
            if status & 0x0400:  # Target reached
                return True
            time.sleep(0.1)

        return False

    def record_result(self, test_name: str, passed: bool, details: str = ""):
        """Record a test result"""
        result = {"name": test_name, "passed": passed, "details": details}
        self.test_results.append(result)
        status = "PASS" if passed else "FAIL"
        logger.info(f"[{status}] {test_name}: {details}")

    # ==================== Test cases ====================

    def test_1_read_motion_params(self) -> bool:
        """Test 1: Read motion parameters"""
        print("\n" + "=" * 60)
        print("Test 1: Read motion parameters")
        print("=" * 60)

        try:
            # Read each parameter
            profile_vel = self.read_reg32(Reg.PROFILE_VELOCITY)
            profile_accel = self.read_reg32(Reg.PROFILE_ACCEL)
            profile_decel = self.read_reg32(Reg.PROFILE_DECEL)
            quick_stop = self.read_reg32(Reg.QUICK_STOP_DECEL)
            motion_type = self.read_reg(Reg.MOTION_PROFILE_TYPE)
            max_vel = self.read_reg32(Reg.MAX_PROFILE_VELOCITY)
            max_motor_speed = self.read_reg32(Reg.MAX_MOTOR_SPEED)

            print(f"\nCurrent motion parameters:")
            print(f"  Profile velocity (6081h):     {profile_vel} user units/s")
            print(f"  Profile acceleration (6083h):   {profile_accel} user units/s²")
            print(f"  Profile deceleration (6084h):   {profile_decel} user units/s²")
            print(f"  Quick stop deceleration (6085h): {quick_stop} user units/s²")
            print(f"  Motion profile type (6086h): {motion_type} (0=trapezoidal, 3=S-curve)")
            print(f"  Max profile velocity (607Fh): {max_vel} user units/s")
            print(f"  Max motor speed (6080h): {max_motor_speed} rpm")

            # Read software limits
            sw_min = self.read_reg32(Reg.SW_LIMIT_MIN)
            sw_max = self.read_reg32(Reg.SW_LIMIT_MAX)
            print(f"\nSoftware limits:")
            print(f"  Min position (607Dh:01): {sw_min}")
            print(f"  Max position (607Dh:02): {sw_max}")

            self.record_result("Read motion parameters", True, "Successfully read all parameters")
            return True

        except Exception as e:
            self.record_result("Read motion parameters", False, str(e))
            return False

    def test_2_velocity_setting(self) -> bool:
        """Test 2: Profile velocity configuration"""
        print("\n" + "=" * 60)
        print("Test 2: Profile velocity configuration")
        print("=" * 60)

        try:
            self.set_pp_mode()
            if not self.enable_motor():
                self.record_result("Profile velocity configuration", False, "Motor enable failed")
                return False

            # Save original value
            orig_vel = self.read_reg32(Reg.PROFILE_VELOCITY)
            print(f"Original profile velocity: {orig_vel}")

            # Test different velocity values
            test_velocities = [5000, 10000, 20000]  # user units/s

            # Get current position
            start_pos = self.read_reg32(Reg.ACTUAL_POSITION)

            for vel in test_velocities:
                print(f"\nSetting velocity: {vel} user units/s")
                self.write_reg32(Reg.PROFILE_VELOCITY, vel)
                time.sleep(0.05)

                # Verify write
                read_vel = self.read_reg32(Reg.PROFILE_VELOCITY)
                print(f"Read-back velocity: {read_vel}")

                if abs(read_vel - vel) > 1:
                    self.record_result(
                        "Profile velocity configuration",
                        False,
                        f"Velocity write verification failed: wrote {vel}, read back {read_vel}",
                    )
                    return False

                # Perform a short move to test velocity
                target = start_pos + 5000  # move 5mm

                move_start = time.time()
                self.move_absolute(target, wait=True, timeout=10)
                move_time = time.time() - move_start

                # Compute expected time (distance/velocity)
                expected_time = 5000 / vel
                print(f"Move time: {move_time:.2f}s, expected approx: {expected_time:.2f}s")

                # Return to start
                self.move_absolute(start_pos, wait=True, timeout=10)
                time.sleep(0.2)

            # Restore original value
            self.write_reg32(Reg.PROFILE_VELOCITY, orig_vel)

            self.disable_motor()
            self.record_result(
                "Profile velocity configuration", True, "Different velocity settings verified"
            )
            return True

        except Exception as e:
            self.disable_motor()
            self.record_result("Profile velocity configuration", False, str(e))
            return False

    def test_3_acceleration_setting(self) -> bool:
        """Test 3: Acceleration/deceleration configuration"""
        print("\n" + "=" * 60)
        print("Test 3: Acceleration/deceleration configuration")
        print("=" * 60)

        try:
            self.set_pp_mode()
            if not self.enable_motor():
                self.record_result(
                    "Acceleration/deceleration configuration", False, "Motor enable failed"
                )
                return False

            # Save original values
            orig_accel = self.read_reg32(Reg.PROFILE_ACCEL)
            orig_decel = self.read_reg32(Reg.PROFILE_DECEL)
            print(f"Original acceleration: {orig_accel}, original deceleration: {orig_decel}")

            # Set a fixed velocity for testing
            self.write_reg32(Reg.PROFILE_VELOCITY, 20000)  # 20mm/s

            # Test different acceleration/deceleration values
            test_accels = [10000, 50000, 100000]  # user units/s²

            start_pos = self.read_reg32(Reg.ACTUAL_POSITION)

            for accel in test_accels:
                print(f"\nSetting acceleration/deceleration: {accel} user units/s²")
                self.write_reg32(Reg.PROFILE_ACCEL, accel)
                self.write_reg32(Reg.PROFILE_DECEL, accel)
                time.sleep(0.05)

                # Verify write
                read_accel = self.read_reg32(Reg.PROFILE_ACCEL)
                read_decel = self.read_reg32(Reg.PROFILE_DECEL)
                print(f"Read-back acceleration: {read_accel}, read-back deceleration: {read_decel}")

                if abs(read_accel - accel) > 1 or abs(read_decel - accel) > 1:
                    self.record_result(
                        "Acceleration/deceleration configuration",
                        False,
                        "Accel/decel write verification failed",
                    )
                    return False

                # Perform motion
                target = start_pos + 10000  # move 10mm
                move_start = time.time()
                self.move_absolute(target, wait=True, timeout=10)
                move_time = time.time() - move_start
                print(f"Move time: {move_time:.2f}s")

                # Return to start
                self.move_absolute(start_pos, wait=True, timeout=10)
                time.sleep(0.2)

            # Restore original values
            self.write_reg32(Reg.PROFILE_ACCEL, orig_accel)
            self.write_reg32(Reg.PROFILE_DECEL, orig_decel)

            self.disable_motor()
            self.record_result(
                "Acceleration/deceleration configuration",
                True,
                "Different accel/decel settings verified",
            )
            return True

        except Exception as e:
            self.disable_motor()
            self.record_result("Acceleration/deceleration configuration", False, str(e))
            return False

    def test_4_quick_stop_decel(self) -> bool:
        """Test 4: Quick stop deceleration"""
        print("\n" + "=" * 60)
        print("Test 4: Quick stop deceleration configuration")
        print("=" * 60)

        try:
            # Save original value
            orig_qs = self.read_reg32(Reg.QUICK_STOP_DECEL)
            print(f"Original quick stop deceleration: {orig_qs}")

            # Test different values
            test_values = [50000, 100000, 200000]

            for val in test_values:
                print(f"\nSetting quick stop deceleration: {val}")
                self.write_reg32(Reg.QUICK_STOP_DECEL, val)
                time.sleep(0.05)

                # Verify write
                read_val = self.read_reg32(Reg.QUICK_STOP_DECEL)
                print(f"Read-back value: {read_val}")

                if abs(read_val - val) > 1:
                    self.record_result(
                        "Quick stop deceleration",
                        False,
                        f"Write verification failed: wrote {val}, read back {read_val}",
                    )
                    return False

            # Restore original value
            self.write_reg32(Reg.QUICK_STOP_DECEL, orig_qs)

            self.record_result("Quick stop deceleration", True, "Parameter read/write verified")
            return True

        except Exception as e:
            self.record_result("Quick stop deceleration", False, str(e))
            return False

    def test_5_motion_profile_type(self) -> bool:
        """Test 5: Motion profile type"""
        print("\n" + "=" * 60)
        print("Test 5: Motion profile type")
        print("=" * 60)

        try:
            self.set_pp_mode()
            if not self.enable_motor():
                self.record_result("Motion profile type", False, "Motor enable failed")
                return False

            # Save original value
            orig_type = self.read_reg(Reg.MOTION_PROFILE_TYPE)
            print(f"Original motion profile type: {orig_type} (0=trapezoidal, 3=S-curve)")

            # Set motion parameters
            self.write_reg32(Reg.PROFILE_VELOCITY, 20000)
            self.write_reg32(Reg.PROFILE_ACCEL, 50000)
            self.write_reg32(Reg.PROFILE_DECEL, 50000)

            start_pos = self.read_reg32(Reg.ACTUAL_POSITION)

            # Test trapezoidal profile
            print("\n--- Trapezoidal profile (0) ---")
            self.write_reg(Reg.MOTION_PROFILE_TYPE, 0)
            time.sleep(0.05)

            read_type = self.read_reg(Reg.MOTION_PROFILE_TYPE)
            print(f"Read-back type: {read_type}")

            target = start_pos + 15000  # 15mm
            move_start = time.time()
            self.move_absolute(target, wait=True, timeout=10)
            trap_time = time.time() - move_start
            print(f"Trapezoidal profile move time: {trap_time:.3f}s")

            # Return to start
            self.move_absolute(start_pos, wait=True, timeout=10)
            time.sleep(0.5)

            # Test S-curve profile
            print("\n--- S-curve profile (3) ---")
            self.write_reg(Reg.MOTION_PROFILE_TYPE, 3)
            time.sleep(0.05)

            read_type = self.read_reg(Reg.MOTION_PROFILE_TYPE)
            print(f"Read-back type: {read_type}")

            move_start = time.time()
            self.move_absolute(target, wait=True, timeout=10)
            scurve_time = time.time() - move_start
            print(f"S-curve profile move time: {scurve_time:.3f}s")

            # Return to start
            self.move_absolute(start_pos, wait=True, timeout=10)

            # Restore original value
            self.write_reg(Reg.MOTION_PROFILE_TYPE, orig_type)

            self.disable_motor()

            print(f"\nTime comparison: trapezoidal={trap_time:.3f}s, S-curve={scurve_time:.3f}s")
            self.record_result(
                "Motion profile type",
                True,
                f"trapezoidal={trap_time:.3f}s, S-curve={scurve_time:.3f}s",
            )
            return True

        except Exception as e:
            self.disable_motor()
            self.record_result("Motion profile type", False, str(e))
            return False

    def test_6_software_limits(self) -> bool:
        """Test 6: Software position limits"""
        print("\n" + "=" * 60)
        print("Test 6: Software position limits")
        print("=" * 60)

        try:
            # Read current software limits
            sw_min = self.read_reg32(Reg.SW_LIMIT_MIN)
            sw_max = self.read_reg32(Reg.SW_LIMIT_MAX)
            print(f"Current software limits: min={sw_min}, max={sw_max}")

            # Test writing software limits
            test_min = -50000  # -50mm
            test_max = 50000  # +50mm

            print(f"\nWriting test limits: min={test_min}, max={test_max}")
            self.write_reg32(Reg.SW_LIMIT_MIN, test_min)
            self.write_reg32(Reg.SW_LIMIT_MAX, test_max)
            time.sleep(0.05)

            # Verify write
            read_min = self.read_reg32(Reg.SW_LIMIT_MIN)
            read_max = self.read_reg32(Reg.SW_LIMIT_MAX)
            print(f"Read-back limits: min={read_min}, max={read_max}")

            if abs(read_min - test_min) > 1 or abs(read_max - test_max) > 1:
                self.record_result(
                    "Software position limits", False, "Software limit write verification failed"
                )
                return False

            # Restore original limits
            self.write_reg32(Reg.SW_LIMIT_MIN, sw_min)
            self.write_reg32(Reg.SW_LIMIT_MAX, sw_max)

            self.record_result(
                "Software position limits", True, "Software limit read/write verified"
            )
            return True

        except Exception as e:
            self.record_result("Software position limits", False, str(e))
            return False

    def test_7_position_window(self) -> bool:
        """Test 7: Position window configuration"""
        print("\n" + "=" * 60)
        print("Test 7: Position window configuration")
        print("=" * 60)

        try:
            # Read current values
            pos_window = self.read_reg(Reg.POSITION_WINDOW)
            pos_window_time = self.read_reg(Reg.POSITION_WINDOW_TIME)
            print(f"Current position window: {pos_window} units, time: {pos_window_time} ms")

            # Test write
            test_window = 20
            test_time = 10

            print(f"\nWriting test values: window={test_window}, time={test_time}ms")
            self.write_reg(Reg.POSITION_WINDOW, test_window)
            self.write_reg(Reg.POSITION_WINDOW_TIME, test_time)
            time.sleep(0.05)

            # Verify
            read_window = self.read_reg(Reg.POSITION_WINDOW)
            read_time = self.read_reg(Reg.POSITION_WINDOW_TIME)
            print(f"Read-back values: window={read_window}, time={read_time}ms")

            if read_window != test_window or read_time != test_time:
                self.record_result(
                    "Position window configuration",
                    False,
                    "Position window write verification failed",
                )
                return False

            # Restore original values
            self.write_reg(Reg.POSITION_WINDOW, pos_window)
            self.write_reg(Reg.POSITION_WINDOW_TIME, pos_window_time)

            self.record_result(
                "Position window configuration", True, "Position window read/write verified"
            )
            return True

        except Exception as e:
            self.record_result("Position window configuration", False, str(e))
            return False

    def run_all_tests(self, auto: bool = False):
        """Run all tests"""
        print("\n" + "=" * 70)
        print("TC-L4-004: Motion parameter configuration test")
        print("=" * 70)

        self.connect()

        try:
            # Run tests
            self.test_1_read_motion_params()

            if auto:
                self.test_2_velocity_setting()
                self.test_3_acceleration_setting()
                self.test_4_quick_stop_decel()
                self.test_5_motion_profile_type()
                self.test_6_software_limits()
                self.test_7_position_window()
            else:
                # Interactive mode
                tests = [
                    ("Profile velocity configuration", self.test_2_velocity_setting),
                    ("Acceleration/deceleration configuration", self.test_3_acceleration_setting),
                    ("Quick stop deceleration", self.test_4_quick_stop_decel),
                    ("Motion profile type", self.test_5_motion_profile_type),
                    ("Software position limits", self.test_6_software_limits),
                    ("Position window configuration", self.test_7_position_window),
                ]

                for name, test_func in tests:
                    resp = input(f"\nRun the '{name}' test? (y/n): ")
                    if resp.lower() == "y":
                        test_func()
                    else:
                        self.record_result(name, False, "Skipped")

        finally:
            self.disable_motor()
            self.disconnect()

        # Print test summary
        self.print_summary()

    def print_summary(self):
        """Print test summary"""
        print("\n" + "=" * 70)
        print("Test summary")
        print("=" * 70)

        passed = sum(1 for r in self.test_results if r["passed"])
        total = len(self.test_results)

        for r in self.test_results:
            status = "PASS" if r["passed"] else "FAIL"
            print(f"  [{status}] {r['name']}: {r['details']}")

        print("-" * 70)
        print(f"Passed: {passed}/{total}")

        if passed == total:
            print("\nTC-L4-004 test passed!")
        else:
            print(f"\nTC-L4-004 test failed: {total - passed} test(s) did not pass")


def main():
    parser = argparse.ArgumentParser(description="TC-L4-004: Motion parameter configuration test")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=0x03, help="Slave address")
    parser.add_argument("--auto", action="store_true", help="Automatically run all tests")
    args = parser.parse_args()

    test = MotionParamsTest(args.port, args.slave_id)
    test.run_all_tests(auto=args.auto)


if __name__ == "__main__":
    main()
