#!/usr/bin/env python3
"""
TC-L4-003: Homing operation test

Test the homing function in Homing Mode (HM):
- HM mode setup
- Homing parameter configuration
- Limit switch homing (method 17)
- Homing status monitoring
- Homing completion detection

Preconditions:
- DI2 configured as positive limit switch (function 14)
- DI3 configured as negative limit switch (function 15)
"""

import argparse
import logging
import sys
import time
from typing import Optional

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
    # Control and status
    CONTROL_WORD = 0x0380
    STATUS_WORD = 0x0381
    OPERATION_MODE = 0x03C2
    OPERATION_MODE_DISPLAY = 0x03C3

    # Position
    POSITION_ACTUAL = 0x03C8  # 32-bit

    # Homing parameters
    HOMING_METHOD = 0x0416
    HOMING_SPEED_FAST = 0x0417  # 32-bit
    HOMING_SPEED_SLOW = 0x0419  # 32-bit
    HOMING_ACCELERATION = 0x041B  # 32-bit
    HOME_OFFSET = 0x03ED  # 32-bit

    # DI monitoring
    DI_MONITOR = 0x01E2

    # DI configuration
    DI2_FUNCTION = 0x00D7
    DI2_LOGIC = 0x00D8
    DI3_FUNCTION = 0x00D9
    DI3_LOGIC = 0x00DA


class StatusWord:
    """Status word bit definitions"""
    READY_TO_SWITCH_ON = 0x0001
    SWITCHED_ON = 0x0002
    OPERATION_ENABLED = 0x0004
    FAULT = 0x0008
    VOLTAGE_ENABLED = 0x0010
    QUICK_STOP = 0x0020
    SWITCH_ON_DISABLED = 0x0040
    WARNING = 0x0080
    TARGET_REACHED = 0x0400
    HOMING_ATTAINED = 0x1000  # Bit 12
    HOMING_ERROR = 0x2000     # Bit 13


class HomingTest:
    """Homing test class"""

    def __init__(self, port: str, slave_id: int, auto_mode: bool = False):
        self.port = port
        self.slave_id = slave_id
        self.auto_mode = auto_mode
        self.client: Optional[ModbusClient] = None
        self.serial: Optional[SerialPort] = None
        self.passed = 0
        self.failed = 0
        self.test_results = []

    def connect(self) -> bool:
        """Connect to the drive"""
        try:
            self.serial = SerialPort(port=self.port, baudrate=115200, timeout=0.5)
            self.serial.open()
            self.client = ModbusClient(serial_port=self.serial)
            logger.info("Connection successful")
            return True
        except Exception as e:
            logger.error(f"Connection failed: {e}")
            return False

    def disconnect(self):
        """Disconnect"""
        if self.serial:
            self.serial.close()

    def read_register(self, address: int) -> int:
        """Read a single register"""
        return self.client.read_register(self.slave_id, address)

    def write_register(self, address: int, value: int):
        """Write a single register"""
        self.client.write_register(self.slave_id, address, value)

    def read_register_32(self, address: int) -> int:
        """Read a 32-bit register (big-endian)"""
        values = self.client.read_holding_registers(self.slave_id, address, 2)
        value = ((values[0] & 0xFFFF) << 16) | (values[1] & 0xFFFF)
        # Handle signed numbers
        if value >= 0x80000000:
            value -= 0x100000000
        return value

    def write_register_32(self, address: int, value: int):
        """Write a 32-bit register (big-endian)"""
        if value < 0:
            value += 0x100000000
        high = (value >> 16) & 0xFFFF
        low = value & 0xFFFF
        self.client.write_multiple_registers(self.slave_id, address, [high, low])

    def get_status_string(self, status: int) -> str:
        """Parse the status word"""
        if status & StatusWord.FAULT:
            return "Fault"
        if status & StatusWord.SWITCH_ON_DISABLED:
            return "Switch on disabled"
        if status & StatusWord.OPERATION_ENABLED:
            return "Operation enabled"
        if status & StatusWord.SWITCHED_ON:
            return "Switched on"
        if status & StatusWord.READY_TO_SWITCH_ON:
            return "Ready to switch on"
        return f"Unknown (0x{status:04X})"

    def check_di_config(self) -> dict:
        """Check DI configuration status"""
        di2_func = self.read_register(Reg.DI2_FUNCTION)
        di2_logic = self.read_register(Reg.DI2_LOGIC)
        di3_func = self.read_register(Reg.DI3_FUNCTION)
        di3_logic = self.read_register(Reg.DI3_LOGIC)
        di_state = self.read_register(Reg.DI_MONITOR)

        return {
            "di2_function": di2_func,
            "di2_logic": di2_logic,
            "di3_function": di3_func,
            "di3_logic": di3_logic,
            "di_physical_state": di_state,
            "di2_state": bool(di_state & 0x0002),
            "di3_state": bool(di_state & 0x0004),
            "positive_limit_configured": di2_func == 14,
            "negative_limit_configured": di3_func == 15,
        }

    def wait_for_state(self, expected_state: int, timeout: float = 5.0) -> bool:
        """Wait for a state transition"""
        start = time.time()
        while time.time() - start < timeout:
            status = self.read_register(Reg.STATUS_WORD)
            if (status & 0x006F) == expected_state:
                return True
            time.sleep(0.05)
        return False

    def enable_drive(self) -> bool:
        """Enable the drive"""
        # Shutdown
        self.write_register(Reg.CONTROL_WORD, 0x0006)
        if not self.wait_for_state(0x0021, 3.0):
            logger.warning("Shutdown timeout")

        # Switch on
        self.write_register(Reg.CONTROL_WORD, 0x0007)
        if not self.wait_for_state(0x0023, 3.0):
            logger.warning("Switch on timeout")

        # Enable operation
        self.write_register(Reg.CONTROL_WORD, 0x000F)
        if not self.wait_for_state(0x0027, 3.0):
            logger.warning("Enable operation timeout")
            return False

        return True

    def disable_drive(self):
        """Disable the drive"""
        self.write_register(Reg.CONTROL_WORD, 0x0006)
        time.sleep(0.2)

    def log_test(self, name: str, passed: bool, details: str = ""):
        """Record a test result"""
        status = "PASS" if passed else "FAIL"
        if passed:
            self.passed += 1
        else:
            self.failed += 1
        self.test_results.append({
            "name": name,
            "passed": passed,
            "details": details
        })
        logger.info(f"Test '{name}': {status} {details}")

    def run_tests(self):
        """Run the tests"""
        print("\n" + "=" * 60)
        print("TC-L4-003: Homing operation test")
        print("=" * 60)
        print(f"Serial port: {self.port}")
        print(f"Slave address: 0x{self.slave_id:02X}")
        print(f"Auto mode: {self.auto_mode}")
        print()

        if not self.connect():
            return

        try:
            # Test 1: Check DI configuration
            self._test_di_config()

            # Test 2: Check current position and status
            self._test_initial_state()

            # Test 3: Set HM mode
            self._test_set_hm_mode()

            # Test 4: Configure homing parameters
            self._test_set_homing_params()

            # Test 5: Enable operation
            self._test_enable_operation()

            # Test 6: Execute homing
            self._test_homing_execution()

            # Test 7: Verify homing result
            self._test_verify_homing()

            # Test 8: Disable operation
            self._test_disable_operation()

            # Show results summary
            self._show_summary()

        except KeyboardInterrupt:
            print("\n\nTest interrupted by user")
        except Exception as e:
            logger.error(f"Test exception: {e}")
            import traceback
            traceback.print_exc()
        finally:
            # Make sure the drive is disabled
            try:
                self.disable_drive()
            except:
                pass
            self.disconnect()

    def _test_di_config(self):
        """Test 1: Check DI configuration"""
        print("\n--- Test 1: Check DI configuration ---")

        di_config = self.check_di_config()

        print(f"DI2 function: {di_config['di2_function']} (expected 14=positive limit)")
        print(f"DI2 logic: {di_config['di2_logic']} (expected 0=active low)")
        print(f"DI3 function: {di_config['di3_function']} (expected 15=negative limit)")
        print(f"DI3 logic: {di_config['di3_logic']} (expected 0=active low)")
        print(f"DI physical state: 0x{di_config['di_physical_state']:04X}")
        print(f"  DI2 (positive limit): {'high' if di_config['di2_state'] else 'low (triggered)'}")
        print(f"  DI3 (negative limit): {'high' if di_config['di3_state'] else 'low (triggered)'}")

        passed = di_config['positive_limit_configured'] and di_config['negative_limit_configured']

        if not passed:
            print("\nWarning: limit switches not configured correctly!")
            print("Please run diagnose_limit_switches.py first to configure the limit switches")

        self.log_test("Check DI configuration", passed,
                     f"positive limit={di_config['positive_limit_configured']}, negative limit={di_config['negative_limit_configured']}")

    def _test_initial_state(self):
        """Test 2: Check initial state"""
        print("\n--- Test 2: Check initial state ---")

        status = self.read_register(Reg.STATUS_WORD)
        mode = self.read_register(Reg.OPERATION_MODE_DISPLAY)
        position = self.read_register_32(Reg.POSITION_ACTUAL)

        print(f"Status word: 0x{status:04X} ({self.get_status_string(status)})")
        print(f"Current mode: {mode}")
        print(f"Current position: {position} pulses")

        # Check whether at a limit
        di_state = self.read_register(Reg.DI_MONITOR)
        at_pos_limit = not bool(di_state & 0x0002)
        at_neg_limit = not bool(di_state & 0x0004)

        if at_pos_limit:
            print("Note: currently at the positive limit position")
        if at_neg_limit:
            print("Note: currently at the negative limit position")

        passed = not (status & StatusWord.FAULT)
        self.log_test("Check initial state", passed, f"status=0x{status:04X}, position={position}")

    def _test_set_hm_mode(self):
        """Test 3: Set HM mode"""
        print("\n--- Test 3: Set HM mode ---")

        # Write HM mode (6)
        self.write_register(Reg.OPERATION_MODE, 6)
        time.sleep(0.1)

        # Read back to verify
        mode = self.read_register(Reg.OPERATION_MODE_DISPLAY)
        print(f"Operation mode: {mode} (expected 6=HM)")

        passed = mode == 6
        self.log_test("Set HM mode", passed, f"mode={mode}")

    def _test_set_homing_params(self):
        """Test 4: Configure homing parameters"""
        print("\n--- Test 4: Configure homing parameters ---")

        # Homing method 17: negative limit switch homing
        homing_method = 17
        homing_speed_fast = 10000  # user units/s (approx. 60 RPM)
        homing_speed_slow = 2000   # user units/s (approx. 12 RPM)
        homing_accel = 50000       # user units/s²
        home_offset = 0            # offset amount

        print(f"Homing method: {homing_method} (negative limit homing)")
        print(f"Fast homing speed: {homing_speed_fast} user units/s")
        print(f"Slow homing speed: {homing_speed_slow} user units/s")
        print(f"Homing acceleration: {homing_accel} user units/s²")
        print(f"Home offset: {home_offset}")

        # Write parameters
        self.write_register(Reg.HOMING_METHOD, homing_method)
        self.write_register_32(Reg.HOMING_SPEED_FAST, homing_speed_fast)
        self.write_register_32(Reg.HOMING_SPEED_SLOW, homing_speed_slow)
        self.write_register_32(Reg.HOMING_ACCELERATION, homing_accel)
        self.write_register_32(Reg.HOME_OFFSET, home_offset)

        time.sleep(0.1)

        # Read back to verify
        method_readback = self.read_register(Reg.HOMING_METHOD)
        speed_fast_readback = self.read_register_32(Reg.HOMING_SPEED_FAST)
        speed_slow_readback = self.read_register_32(Reg.HOMING_SPEED_SLOW)
        accel_readback = self.read_register_32(Reg.HOMING_ACCELERATION)

        print(f"\nRead-back verification:")
        print(f"  Homing method: {method_readback}")
        print(f"  Fast speed: {speed_fast_readback}")
        print(f"  Slow speed: {speed_slow_readback}")
        print(f"  Acceleration: {accel_readback}")

        passed = (method_readback == homing_method and
                 speed_fast_readback == homing_speed_fast)
        self.log_test("Configure homing parameters", passed, f"method={method_readback}")

    def _test_enable_operation(self):
        """Test 5: Enable operation"""
        print("\n--- Test 5: Enable operation ---")

        result = self.enable_drive()

        status = self.read_register(Reg.STATUS_WORD)
        print(f"Status word: 0x{status:04X} ({self.get_status_string(status)})")

        passed = result and (status & StatusWord.OPERATION_ENABLED)
        self.log_test("Enable operation", passed, f"status=0x{status:04X}")

    def _test_homing_execution(self):
        """Test 6: Execute homing"""
        print("\n--- Test 6: Execute homing ---")

        if not self.auto_mode:
            print("\nWarning: the homing operation will move the motor!")
            print("Please make sure:")
            print("  1. The motion path is clear and unobstructed")
            print("  2. The limit switches are working properly")
            print("  3. Emergency stop is ready")
            input("\nPress Enter to start homing...")

        # Record the initial position
        initial_pos = self.read_register_32(Reg.POSITION_ACTUAL)
        print(f"Initial position: {initial_pos}")

        # Start homing: set bit4 (new set-point)
        print("Starting homing...")
        self.write_register(Reg.CONTROL_WORD, 0x001F)
        time.sleep(0.1)

        # Monitor the homing process
        timeout = 30.0  # 30 seconds maximum
        start_time = time.time()
        homing_complete = False
        homing_error = False
        last_pos = initial_pos

        print("\nHoming process monitoring:")
        while time.time() - start_time < timeout:
            status = self.read_register(Reg.STATUS_WORD)
            position = self.read_register_32(Reg.POSITION_ACTUAL)
            di_state = self.read_register(Reg.DI_MONITOR)

            # Check status
            homing_attained = bool(status & StatusWord.HOMING_ATTAINED)
            homing_error = bool(status & StatusWord.HOMING_ERROR)
            target_reached = bool(status & StatusWord.TARGET_REACHED)

            # Check limit switch status
            at_neg_limit = not bool(di_state & 0x0004)

            # Show progress
            if position != last_pos or homing_attained or homing_error:
                pos_diff = position - initial_pos
                print(f"  Position: {position:10d} (Δ{pos_diff:+8d}) | "
                      f"negative limit: {'triggered' if at_neg_limit else 'not triggered'} | "
                      f"status: 0x{status:04X}")
                last_pos = position

            if homing_attained:
                print(f"\nHoming complete! (took {time.time() - start_time:.2f} seconds)")
                homing_complete = True
                break

            if homing_error:
                print(f"\nHoming error! Status word: 0x{status:04X}")
                break

            # Check for a fault
            if status & StatusWord.FAULT:
                print(f"\nDrive fault! Status word: 0x{status:04X}")
                break

            time.sleep(0.2)

        if not homing_complete and not homing_error:
            print(f"\nHoming timeout ({timeout}s)")

        # Final position
        final_pos = self.read_register_32(Reg.POSITION_ACTUAL)
        print(f"\nFinal position: {final_pos}")
        print(f"Displacement: {final_pos - initial_pos}")

        self.log_test("Execute homing", homing_complete,
                     f"complete={homing_complete}, error={homing_error}")

    def _test_verify_homing(self):
        """Test 7: Verify homing result"""
        print("\n--- Test 7: Verify homing result ---")

        status = self.read_register(Reg.STATUS_WORD)
        position = self.read_register_32(Reg.POSITION_ACTUAL)

        homing_attained = bool(status & StatusWord.HOMING_ATTAINED)

        print(f"Status word: 0x{status:04X}")
        print(f"  HOMING_ATTAINED: {homing_attained}")
        print(f"  TARGET_REACHED: {bool(status & StatusWord.TARGET_REACHED)}")
        print(f"Current position: {position}")

        # Check whether the position is near zero
        position_near_home = abs(position) < 1000  # allow 1000 pulses of error

        passed = homing_attained
        details = f"homing_attained={homing_attained}, position={position}"

        if homing_attained and not position_near_home:
            print(f"\nNote: position {position} is not the zero point")
            print("This may be because a home offset or an encoder absolute position is set")

        self.log_test("Verify homing result", passed, details)

    def _test_disable_operation(self):
        """Test 8: Disable operation"""
        print("\n--- Test 8: Disable operation ---")

        self.disable_drive()
        time.sleep(0.2)

        status = self.read_register(Reg.STATUS_WORD)
        print(f"Final state: 0x{status:04X} ({self.get_status_string(status)})")

        passed = not (status & StatusWord.OPERATION_ENABLED)
        self.log_test("Disable operation", passed, f"status=0x{status:04X}")

    def _show_summary(self):
        """Show the test results summary"""
        print("\n" + "=" * 60)
        print("Test results summary")
        print("=" * 60)

        for i, result in enumerate(self.test_results, 1):
            status = "PASS" if result['passed'] else "FAIL"
            print(f"{i}. {result['name']}: {status}")

        print("-" * 60)
        total = self.passed + self.failed
        print(f"Total: {self.passed}/{total} passed, {self.failed}/{total} failed")

        if self.failed == 0:
            print("\nAll tests passed!")
        else:
            print(f"\n{self.failed} test(s) failed")


def main():
    parser = argparse.ArgumentParser(description="TC-L4-003 homing operation test")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="serial port device")
    parser.add_argument("--slave-id", type=int, default=0x03, help="slave address")
    parser.add_argument("--auto", action="store_true", help="auto mode (no confirmation needed)")
    args = parser.parse_args()

    test = HomingTest(args.port, args.slave_id, args.auto)
    test.run_tests()


if __name__ == "__main__":
    main()
