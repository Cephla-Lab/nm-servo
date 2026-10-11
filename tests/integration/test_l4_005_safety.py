#!/usr/bin/env python3
"""
TC-L4-005: Emergency stop and safety function test

Test contents:
1. Quick Stop - control word bit2
2. Halt function - control word bit8
3. Disable Operation
4. Fault response and reset
5. Limit switch response
6. Different stop mode options (605Ah, 605Dh)

Safety test notes:
- All tests use small distances and low speeds to ensure safety
- Stay attentive during the test and be ready to cut power manually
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
    ERROR_CODE = 0x037F  # 603Fh
    OPERATION_MODE = 0x03C2  # 6060h

    # Position registers
    TARGET_POSITION = 0x03E7  # 607Ah (32-bit)
    ACTUAL_POSITION = 0x03C8  # 6064h (32-bit)

    # Velocity registers
    TARGET_VELOCITY = 0x0448  # 60FFh (32-bit) PV mode
    PROFILE_VELOCITY = 0x03F8  # 6081h (32-bit)
    ACTUAL_VELOCITY = 0x03D5  # 606Ch (32-bit)

    # Acceleration/deceleration
    PROFILE_ACCEL = 0x03FC  # 6083h
    PROFILE_DECEL = 0x03FE  # 6084h
    QUICK_STOP_DECEL = 0x0400  # 6085h

    # Stop mode options
    QUICK_STOP_OPTION = 0x03BF  # 605Ah
    SHUTDOWN_OPTION = 0x03BD  # 605Bh
    DISABLE_OP_OPTION = 0x03BE  # 605Ch
    HALT_OPTION = 0x03C0  # 605Dh
    FAULT_OPTION = 0x03C1  # 605Eh

    # Limit switch status
    DIGITAL_INPUTS = 0x0447  # 60FDh (32-bit)
    DI_MONITOR = 0x01E2  # Physical DI status

    # Alarm history
    ALARM_COUNT = 0x0001  # 1003h:00
    ALARM_1 = 0x0002  # 1003h:01 latest alarm


# Control word bit definitions
CW_SWITCH_ON = 0x0001  # bit 0
CW_ENABLE_VOLTAGE = 0x0002  # bit 1
CW_QUICK_STOP = 0x0004  # bit 2 (0=quick stop, 1=normal)
CW_ENABLE_OPERATION = 0x0008  # bit 3
CW_NEW_SETPOINT = 0x0010  # bit 4 (PP mode)
CW_HALT = 0x0100  # bit 8
CW_FAULT_RESET = 0x0080  # bit 7


class SafetyTest:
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
        """Read 16-bit register"""
        return self.client.read_holding_registers(self.slave_id, addr, 1)[0]

    def read_reg32(self, addr: int) -> int:
        """Read 32-bit register (big-endian)"""
        values = self.client.read_holding_registers(self.slave_id, addr, 2)
        value = ((values[0] & 0xFFFF) << 16) | (values[1] & 0xFFFF)
        if value >= 0x80000000:
            value -= 0x100000000
        return value

    def write_reg(self, addr: int, value: int):
        """Write 16-bit register"""
        self.client.write_single_register(self.slave_id, addr, value & 0xFFFF)

    def write_reg32(self, addr: int, value: int):
        """Write 32-bit register (big-endian)"""
        if value < 0:
            value += 0x100000000
        high = (value >> 16) & 0xFFFF
        low = value & 0xFFFF
        self.client.write_multiple_registers(self.slave_id, addr, [high, low])

    def get_status_word(self) -> int:
        """Get status word"""
        return self.read_reg(Reg.STATUS_WORD)

    def get_status_state(self) -> str:
        """Get current state machine state"""
        status = self.get_status_word()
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
        if (status & 0x006F) == 0x0007:  # Quick stop active
            return "Quick stop active"
        return f"Unknown (0x{status:04X})"

    def clear_fault(self):
        """Clear fault"""
        self.write_reg(Reg.CONTROL_WORD, 0x0080)  # Fault reset
        time.sleep(0.1)
        self.write_reg(Reg.CONTROL_WORD, 0x0000)
        time.sleep(0.1)

    def enable_motor(self) -> bool:
        """Enable motor"""
        self.clear_fault()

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
        """Disable motor"""
        self.write_reg(Reg.CONTROL_WORD, 0x0006)
        time.sleep(0.1)

    def set_pp_mode(self):
        """Set to PP mode"""
        self.write_reg(Reg.OPERATION_MODE, 1)
        time.sleep(0.1)

    def set_pv_mode(self):
        """Set to PV mode"""
        self.write_reg(Reg.OPERATION_MODE, 3)
        time.sleep(0.1)

    def start_motion(self, target_position: int):
        """Start PP mode motion"""
        self.write_reg32(Reg.TARGET_POSITION, target_position)
        time.sleep(0.02)
        self.write_reg(Reg.CONTROL_WORD, 0x000F)
        time.sleep(0.02)
        self.write_reg(Reg.CONTROL_WORD, 0x001F)

    def start_velocity(self, velocity: int):
        """Start PV mode motion"""
        self.write_reg32(Reg.TARGET_VELOCITY, velocity)
        time.sleep(0.02)
        # Enable PV mode
        self.write_reg(Reg.CONTROL_WORD, 0x000F)

    def is_moving(self) -> bool:
        """Check whether the motor is moving"""
        vel = self.read_reg32(Reg.ACTUAL_VELOCITY)
        return abs(vel) > 5  # > 5 rpm

    def get_actual_velocity(self) -> int:
        """Get actual velocity (rpm)"""
        return self.read_reg32(Reg.ACTUAL_VELOCITY)

    def record_result(self, test_name: str, passed: bool, details: str = ""):
        """Record test result"""
        result = {"name": test_name, "passed": passed, "details": details}
        self.test_results.append(result)
        status = "PASS" if passed else "FAIL"
        logger.info(f"[{status}] {test_name}: {details}")

    # ==================== Test cases ====================

    def test_1_read_stop_options(self) -> bool:
        """Test 1: read stop mode options"""
        print("\n" + "=" * 60)
        print("Test 1: read stop mode options")
        print("=" * 60)

        try:
            qs_opt = self.read_reg(Reg.QUICK_STOP_OPTION)
            shutdown_opt = self.read_reg(Reg.SHUTDOWN_OPTION)
            disable_opt = self.read_reg(Reg.DISABLE_OP_OPTION)
            halt_opt = self.read_reg(Reg.HALT_OPTION)
            fault_opt = self.read_reg(Reg.FAULT_OPTION)

            print(f"\nStop mode options:")
            print(f"  Quick stop option (605Ah): {qs_opt}")
            print(f"    0=coast to stop, 1=decelerate using 6084h, 2=decelerate using 6085h")
            print(f"  Shutdown option (605Bh): {shutdown_opt}")
            print(f"  Disable operation option (605Ch): {disable_opt}")
            print(f"  Halt option (605Dh): {halt_opt}")
            print(f"    1=decelerate using 6084h, 2=decelerate using 6085h")
            print(f"  Fault response option (605Eh): {fault_opt}")

            # Read deceleration parameters
            profile_decel = self.read_reg32(Reg.PROFILE_DECEL)
            quick_stop_decel = self.read_reg32(Reg.QUICK_STOP_DECEL)

            print(f"\nDeceleration parameters:")
            print(f"  Profile deceleration (6084h): {profile_decel} user units/s²")
            print(f"  Quick stop deceleration (6085h): {quick_stop_decel} user units/s²")

            self.record_result("Read stop mode options", True, "Successfully read all options")
            return True

        except Exception as e:
            self.record_result("Read stop mode options", False, str(e))
            return False

    def test_2_halt_function(self) -> bool:
        """Test 2: Halt function"""
        print("\n" + "=" * 60)
        print("Test 2: Halt function")
        print("=" * 60)

        try:
            self.set_pv_mode()
            if not self.enable_motor():
                self.record_result("Halt function", False, "Motor enable failed")
                return False

            # Set motion parameters
            self.write_reg32(Reg.PROFILE_ACCEL, 50000)
            self.write_reg32(Reg.PROFILE_DECEL, 50000)

            # Start velocity motion
            test_velocity = 10000  # user units/s ≈ 60 rpm
            print(f"\nStarting velocity motion: {test_velocity} user units/s")
            self.start_velocity(test_velocity)

            # Wait for acceleration
            time.sleep(1.0)

            actual_vel = self.get_actual_velocity()
            print(f"Actual velocity while moving: {actual_vel} rpm")

            if not self.is_moving():
                self.record_result("Halt function", False, "Motor failed to start moving")
                return False

            # Trigger Halt
            print("\nSending Halt command (control word bit8=1)...")
            halt_start = time.time()
            self.write_reg(Reg.CONTROL_WORD, 0x010F)  # Enable + Halt

            # Monitor deceleration process
            max_wait = 3.0
            while time.time() - halt_start < max_wait:
                vel = self.get_actual_velocity()
                print(f"  Speed: {vel} rpm")
                if abs(vel) < 5:
                    break
                time.sleep(0.1)

            halt_time = time.time() - halt_start
            final_vel = self.get_actual_velocity()
            print(f"\nHalt complete, took: {halt_time:.2f}s, final speed: {final_vel} rpm")

            # Check status
            status = self.get_status_word()
            target_reached = bool(status & 0x0400)
            print(f"Status word: 0x{status:04X}, target reached: {target_reached}")

            # Release Halt
            print("\nReleasing Halt...")
            self.write_reg(Reg.CONTROL_WORD, 0x000F)
            time.sleep(0.5)

            # Stop motion
            self.write_reg32(Reg.TARGET_VELOCITY, 0)
            time.sleep(0.5)

            self.disable_motor()

            passed = halt_time < 2.0 and abs(final_vel) < 10
            self.record_result(
                "Halt function", passed, f"Halt took={halt_time:.2f}s, final speed={final_vel}rpm"
            )
            return passed

        except Exception as e:
            self.disable_motor()
            self.record_result("Halt function", False, str(e))
            return False

    def test_3_quick_stop(self) -> bool:
        """Test 3: Quick Stop"""
        print("\n" + "=" * 60)
        print("Test 3: Quick Stop")
        print("=" * 60)

        try:
            self.set_pv_mode()
            if not self.enable_motor():
                self.record_result("Quick Stop", False, "Motor enable failed")
                return False

            # Set a larger quick stop deceleration
            self.write_reg32(Reg.QUICK_STOP_DECEL, 200000)
            self.write_reg32(Reg.PROFILE_ACCEL, 50000)

            # Start velocity motion
            test_velocity = 15000  # user units/s
            print(f"\nStarting velocity motion: {test_velocity} user units/s")
            self.start_velocity(test_velocity)

            # Wait for acceleration
            time.sleep(1.0)

            actual_vel = self.get_actual_velocity()
            print(f"Actual velocity while moving: {actual_vel} rpm")

            if not self.is_moving():
                self.record_result("Quick Stop", False, "Motor failed to start moving")
                return False

            # Trigger Quick Stop (bit2 = 0)
            print("\nSending Quick Stop command (control word bit2=0)...")
            qs_start = time.time()
            # Quick stop: keep bit0,1,3 but clear bit2
            self.write_reg(Reg.CONTROL_WORD, 0x000B)  # 0x0F & ~0x04 = 0x0B

            # Monitor deceleration
            max_wait = 3.0
            while time.time() - qs_start < max_wait:
                vel = self.get_actual_velocity()
                state = self.get_status_state()
                print(f"  Speed: {vel} rpm, state: {state}")
                if abs(vel) < 5:
                    break
                time.sleep(0.1)

            qs_time = time.time() - qs_start
            final_vel = self.get_actual_velocity()
            final_state = self.get_status_state()
            print(f"\nQuick Stop complete, took: {qs_time:.2f}s")
            print(f"Final speed: {final_vel} rpm, state: {final_state}")

            # Restore normal operation
            print("\nRestoring normal operation...")
            self.enable_motor()
            time.sleep(0.2)
            self.disable_motor()

            passed = qs_time < 1.5 and abs(final_vel) < 10
            self.record_result(
                "Quick Stop", passed, f"Quick Stop took={qs_time:.2f}s, state={final_state}"
            )
            return passed

        except Exception as e:
            self.disable_motor()
            self.record_result("Quick Stop", False, str(e))
            return False

    def test_4_disable_operation(self) -> bool:
        """Test 4: disable operation"""
        print("\n" + "=" * 60)
        print("Test 4: Disable Operation")
        print("=" * 60)

        try:
            self.set_pv_mode()
            if not self.enable_motor():
                self.record_result("Disable operation", False, "Motor enable failed")
                return False

            # Start motion
            test_velocity = 10000
            print(f"\nStarting velocity motion: {test_velocity} user units/s")
            self.start_velocity(test_velocity)
            time.sleep(1.0)

            if not self.is_moving():
                self.record_result("Disable operation", False, "Motor failed to start moving")
                return False

            actual_vel = self.get_actual_velocity()
            print(f"Actual velocity while moving: {actual_vel} rpm")

            # Disable operation (0x07 = Switch on, not operation enabled)
            print("\nSending Disable Operation command...")
            disable_start = time.time()
            self.write_reg(Reg.CONTROL_WORD, 0x0007)

            # Monitor
            max_wait = 3.0
            while time.time() - disable_start < max_wait:
                vel = self.get_actual_velocity()
                state = self.get_status_state()
                print(f"  Speed: {vel} rpm, state: {state}")
                if state == "Switched on" and abs(vel) < 5:
                    break
                time.sleep(0.1)

            disable_time = time.time() - disable_start
            final_state = self.get_status_state()
            final_vel = self.get_actual_velocity()

            print(f"\nDisable Operation complete, took: {disable_time:.2f}s")
            print(f"Final state: {final_state}, speed: {final_vel} rpm")

            self.disable_motor()

            passed = final_state == "Switched on" and abs(final_vel) < 10
            self.record_result(
                "Disable operation", passed, f"took={disable_time:.2f}s, state={final_state}"
            )
            return passed

        except Exception as e:
            self.disable_motor()
            self.record_result("Disable operation", False, str(e))
            return False

    def test_5_fault_reset(self) -> bool:
        """Test 5: fault reset"""
        print("\n" + "=" * 60)
        print("Test 5: fault reset")
        print("=" * 60)

        try:
            # Read current alarm status
            alarm_count = self.read_reg(Reg.ALARM_COUNT)
            print(f"Alarm history count: {alarm_count}")

            if alarm_count > 0:
                alarm1 = self.read_reg32(Reg.ALARM_1)
                print(f"Latest alarm code: 0x{alarm1:08X}")

            # Check current state
            state = self.get_status_state()
            print(f"Current state: {state}")

            # Send fault reset
            print("\nSending Fault Reset command (control word bit7 rising edge)...")
            self.write_reg(Reg.CONTROL_WORD, 0x0000)
            time.sleep(0.05)
            self.write_reg(Reg.CONTROL_WORD, 0x0080)  # Rising edge
            time.sleep(0.2)
            self.write_reg(Reg.CONTROL_WORD, 0x0000)
            time.sleep(0.1)

            new_state = self.get_status_state()
            print(f"State after reset: {new_state}")

            # Try to enable
            print("\nTrying to enable motor...")
            enabled = self.enable_motor()
            final_state = self.get_status_state()

            self.disable_motor()

            passed = enabled and final_state == "Operation enabled"
            self.record_result("Fault reset", passed, f"enable after reset={enabled}")
            return passed

        except Exception as e:
            self.record_result("Fault reset", False, str(e))
            return False

    def test_6_limit_switch_status(self) -> bool:
        """Test 6: limit switch status check"""
        print("\n" + "=" * 60)
        print("Test 6: limit switch status")
        print("=" * 60)

        try:
            # Read physical DI status
            di_phys = self.read_reg(Reg.DI_MONITOR)
            # Read logical limit status (60FDh)
            di_logic = self.read_reg32(Reg.DIGITAL_INPUTS)

            print(f"\nDI physical status (0x01E2): 0x{di_phys:04X}")
            print(f"  DI1: {'HIGH' if di_phys & 0x01 else 'LOW'}")
            print(f"  DI2: {'HIGH' if di_phys & 0x02 else 'LOW'} (negative limit)")
            print(f"  DI3: {'HIGH' if di_phys & 0x04 else 'LOW'} (positive limit)")

            print(f"\nLogical status (60FDh): 0x{di_logic:08X}")
            neg_limit = bool(di_logic & 0x01)
            pos_limit = bool(di_logic & 0x02)
            home_sw = bool(di_logic & 0x04)

            print(f"  Negative limit (Bit0): {'triggered' if neg_limit else 'not triggered'}")
            print(f"  Positive limit (Bit1): {'triggered' if pos_limit else 'not triggered'}")
            print(f"  Home switch (Bit2): {'triggered' if home_sw else 'not triggered'}")

            # Check the status word's Internal limit active (bit11)
            status = self.get_status_word()
            internal_limit = bool(status & 0x0800)
            print(f"\nStatus word bit11 (internal limit active): {internal_limit}")

            # Determine whether normal
            if neg_limit or pos_limit:
                print("\nWarning: a limit switch is currently triggered!")

            self.record_result(
                "Limit switch status",
                True,
                f"negative limit={neg_limit}, positive limit={pos_limit}",
            )
            return True

        except Exception as e:
            self.record_result("Limit switch status", False, str(e))
            return False

    def test_7_stop_mode_options(self) -> bool:
        """Test 7: stop mode option configuration"""
        print("\n" + "=" * 60)
        print("Test 7: stop mode option configuration")
        print("=" * 60)

        try:
            # Save original values
            orig_qs = self.read_reg(Reg.QUICK_STOP_OPTION)
            orig_halt = self.read_reg(Reg.HALT_OPTION)

            print(f"Original quick stop option: {orig_qs}")
            print(f"Original halt option: {orig_halt}")

            # Test different quick stop options
            qs_options = [0, 1, 2]  # 0=coast, 1=decelerate using 6084h, 2=decelerate using 6085h
            for opt in qs_options:
                print(f"\nWriting quick stop option: {opt}")
                self.write_reg(Reg.QUICK_STOP_OPTION, opt)
                time.sleep(0.05)
                read_opt = self.read_reg(Reg.QUICK_STOP_OPTION)
                print(f"Read-back value: {read_opt}")
                if read_opt != opt:
                    self.record_result(
                        "Stop mode options",
                        False,
                        f"Quick stop option write failed: wrote {opt}, read back {read_opt}",
                    )
                    return False

            # Test halt options
            halt_options = [1, 2]  # 1=6084h, 2=6085h
            for opt in halt_options:
                print(f"\nWriting halt option: {opt}")
                self.write_reg(Reg.HALT_OPTION, opt)
                time.sleep(0.05)
                read_opt = self.read_reg(Reg.HALT_OPTION)
                print(f"Read-back value: {read_opt}")
                if read_opt != opt:
                    self.record_result(
                        "Stop mode options",
                        False,
                        f"Halt option write failed: wrote {opt}, read back {read_opt}",
                    )
                    return False

            # Restore original values
            self.write_reg(Reg.QUICK_STOP_OPTION, orig_qs)
            self.write_reg(Reg.HALT_OPTION, orig_halt)

            self.record_result(
                "Stop mode options", True, "All options passed read/write verification"
            )
            return True

        except Exception as e:
            self.record_result("Stop mode options", False, str(e))
            return False

    def run_all_tests(self, auto: bool = False):
        """Run all tests"""
        print("\n" + "=" * 70)
        print("TC-L4-005: Emergency stop and safety function test")
        print("=" * 70)
        print("\nWarning: this test involves emergency stop and safety functions")
        print("       Ensure the equipment is safe and be ready to cut power manually at any time")

        self.connect()

        try:
            # Run tests
            self.test_1_read_stop_options()
            self.test_6_limit_switch_status()

            if auto:
                self.test_2_halt_function()
                self.test_3_quick_stop()
                self.test_4_disable_operation()
                self.test_5_fault_reset()
                self.test_7_stop_mode_options()
            else:
                tests = [
                    ("Halt function", self.test_2_halt_function),
                    ("Quick Stop", self.test_3_quick_stop),
                    ("Disable operation", self.test_4_disable_operation),
                    ("Fault reset", self.test_5_fault_reset),
                    ("Stop mode option configuration", self.test_7_stop_mode_options),
                ]

                for name, test_func in tests:
                    resp = input(f"\nExecute the '{name}' test? (y/n): ")
                    if resp.lower() == "y":
                        test_func()
                    else:
                        self.record_result(name, False, "Skipped")

        finally:
            self.disable_motor()
            self.disconnect()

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
            print("\nTC-L4-005 test passed!")
        else:
            print(f"\nTC-L4-005 test failed: {total - passed} tests did not pass")


def main():
    parser = argparse.ArgumentParser(
        description="TC-L4-005: Emergency stop and safety function test"
    )
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=0x03, help="Slave address")
    parser.add_argument("--auto", action="store_true", help="Run all tests automatically")
    args = parser.parse_args()

    test = SafetyTest(args.port, args.slave_id)
    test.run_all_tests(auto=args.auto)


if __name__ == "__main__":
    main()
