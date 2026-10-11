#!/usr/bin/env python3
"""
Encoder resolution verification script

Purpose: Verify that the encoder resolution setting is correct
Test: Command a 10mm move and physically measure the actual distance moved

Z axis parameters:
- Ball screw lead: 10mm/rev
- Encoder resolution: 10000 pulses/rev
- In theory: 10mm = 10000 pulses = 1 revolution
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

    CONTROL_WORD = 0x0380
    STATUS_WORD = 0x0381
    OP_MODE = 0x03C2
    OP_MODE_DISPLAY = 0x03C3

    # Position
    POSITION_ACTUAL = 0x03C8
    TARGET_POSITION = 0x03E7

    # Velocity
    PROFILE_VELOCITY = 0x03F8
    PROFILE_ACCEL = 0x03FC
    PROFILE_DECEL = 0x03FE

    # Encoder / gear ratio
    ENCODER_INCREMENT = 0x0408  # 608Fh:01h
    MOTOR_REVOLUTIONS = 0x040A  # 608Fh:02h
    GEAR_RATIO_NUM = 0x040C  # 6091h:01h (should be 040Eh)
    GEAR_RATIO_DEN = 0x040E  # 6091h:02h (should be 0410h)

    # DI / limit switch status
    DI_MONITOR = 0x01E2
    DIGITAL_INPUTS = 0x0447  # 60FDh

    # DI configuration
    DI1_FUNCTION = 0x00D5
    DI2_FUNCTION = 0x00D7
    DI3_FUNCTION = 0x00D9

    # Alarm
    ERROR_CODE = 0x037F


class EncoderVerifier:
    """Encoder resolution verifier"""

    def __init__(self, port: str, slave_id: int):
        self.port = port
        self.slave_id = slave_id
        self.client = None
        self.serial = None

    def connect(self) -> bool:
        """Connect"""
        try:
            self.serial = SerialPort(port=self.port, baudrate=115200, timeout=0.5)
            self.serial.open()
            self.client = ModbusClient(serial_port=self.serial)
            logger.info("Connected successfully")
            return True
        except Exception as e:
            logger.error(f"Connection failed: {e}")
            return False

    def disconnect(self):
        """Disconnect"""
        if self.serial:
            self.serial.close()

    def read_reg(self, addr: int) -> int:
        """Read a 16-bit register"""
        return self.client.read_holding_registers(self.slave_id, addr, 1)[0]

    def read_reg32(self, addr: int) -> int:
        """Read a 32-bit register (big endian: high word first)"""
        values = self.client.read_holding_registers(self.slave_id, addr, 2)
        # Big endian: values[0] = high word, values[1] = low word
        value = ((values[0] & 0xFFFF) << 16) | (values[1] & 0xFFFF)
        if value >= 0x80000000:
            value -= 0x100000000
        return value

    def write_reg(self, addr: int, value: int):
        """Write a 16-bit register"""
        self.client.write_single_register(self.slave_id, addr, value & 0xFFFF)

    def write_reg32(self, addr: int, value: int):
        """Write a 32-bit register (big endian)"""
        if value < 0:
            value += 0x100000000
        high = (value >> 16) & 0xFFFF
        low = value & 0xFFFF
        self.client.write_multiple_registers(self.slave_id, addr, [high, low])

    def check_status(self) -> dict:
        """Check status"""
        status = self.read_reg(Reg.STATUS_WORD)
        di_phys = self.read_reg(Reg.DI_MONITOR)
        di_logic = self.read_reg32(Reg.DIGITAL_INPUTS)

        result = {
            "status_word": status,
            "di_physical": di_phys,
            "di_logical": di_logic,
            "ready": (status & 0x0001) != 0,
            "switched_on": (status & 0x0002) != 0,
            "op_enabled": (status & 0x0004) != 0,
            "fault": (status & 0x0008) != 0,
            "quick_stop": (status & 0x0020) == 0,  # 0 = quick stop active
            "warning": (status & 0x0080) != 0,
            "neg_limit": (di_logic & 0x0001) != 0,
            "pos_limit": (di_logic & 0x0002) != 0,
        }
        return result

    def print_status(self):
        """Print status"""
        s = self.check_status()
        print(f"\nStatus word: 0x{s['status_word']:04X}")
        print(
            f"  Ready: {s['ready']}, Switched On: {s['switched_on']}, Op Enabled: {s['op_enabled']}"
        )
        print(f"  Fault: {s['fault']}, Warning: {s['warning']}, Quick Stop: {s['quick_stop']}")
        print(f"DI physical state: 0x{s['di_physical']:04X}")
        print(f"60FDh logical state: 0x{s['di_logical']:08X}")
        print(f"  Negative limit (Bit0): {s['neg_limit']}, Positive limit (Bit1): {s['pos_limit']}")

        if s["neg_limit"] or s["pos_limit"]:
            print("\n*** Warning: 60FDh shows a limit switch triggered! ***")
            print("If you are not actually at a limit position, try:")
            print("  1. Power cycle the drive")
            print("  2. Check the DI function configuration")
        return s

    def read_encoder_settings(self):
        """Read encoder settings"""
        print("\n" + "=" * 50)
        print("Encoder / gear ratio settings")
        print("=" * 50)

        enc_inc = self.read_reg32(Reg.ENCODER_INCREMENT)
        motor_rev = self.read_reg32(Reg.MOTOR_REVOLUTIONS)

        # Note: per CLAUDE.md, the gear ratio register addresses may differ
        # 6091h:01h = 040Eh, 6091h:02h = 0410h
        try:
            gear_num = self.read_reg32(0x040E)  # try the correct address
            gear_den = self.read_reg32(0x0410)
        except:
            gear_num = 1
            gear_den = 1

        print(f"Encoder resolution (608Fh):")
        print(f"  Increment (01h): {enc_inc}")
        print(f"  Motor Rev (02h): {motor_rev}")
        print(
            f"  Resolution = {enc_inc}/{motor_rev} = {enc_inc/motor_rev if motor_rev else 'N/A'} pulses/rev"
        )

        print(f"\nGear ratio (6091h):")
        print(f"  Numerator (01h): {gear_num}")
        print(f"  Denominator (02h): {gear_den}")
        print(f"  Gear ratio = {gear_num}/{gear_den} = {gear_num/gear_den if gear_den else 'N/A'}")

        print(f"\nZ axis ball screw lead: 10mm/rev")
        print(f"Theoretical calculation:")
        print(f"  1mm = {enc_inc/motor_rev/10 if motor_rev else 'N/A':.1f} pulses")
        print(f"  10mm = {enc_inc/motor_rev if motor_rev else 'N/A':.1f} pulses")

        return enc_inc, motor_rev, gear_num, gear_den

    def disable_limit_functions(self):
        """Disable limit switch functions"""
        print("\nDisabling DI limit switch functions...")
        # Set DI2, DI3 function to 0 (no function)
        self.write_reg(Reg.DI2_FUNCTION, 0)
        self.write_reg(Reg.DI3_FUNCTION, 0)
        time.sleep(0.1)

        # Verify
        di2_func = self.read_reg(Reg.DI2_FUNCTION)
        di3_func = self.read_reg(Reg.DI3_FUNCTION)
        print(f"  DI2 function: {di2_func}")
        print(f"  DI3 function: {di3_func}")

    def fault_reset(self):
        """Fault reset"""
        print("\nPerforming fault reset...")
        self.write_reg(Reg.CONTROL_WORD, 0x0080)
        time.sleep(0.1)
        self.write_reg(Reg.CONTROL_WORD, 0x0000)
        time.sleep(0.1)

    def enable_motor(self) -> bool:
        """Enable the motor"""
        print("\nEnabling motor...")

        # State machine transitions
        steps = [
            (0x0006, "Shutdown"),
            (0x0007, "Switch On"),
            (0x000F, "Enable Operation"),
        ]

        for cmd, name in steps:
            self.write_reg(Reg.CONTROL_WORD, cmd)
            time.sleep(0.1)
            status = self.read_reg(Reg.STATUS_WORD)
            print(f"  {name}: 0x{status:04X}")

            # Check whether it has entered the warning state
            if status & 0x0080:  # Warning bit
                print(f"  *** Warning bit set! ***")
                return False

        # Final check
        status = self.read_reg(Reg.STATUS_WORD)
        if (status & 0x0007) == 0x0007:  # Operation enabled
            print("  Motor enabled")
            return True
        else:
            print(f"  Enable failed, status: 0x{status:04X}")
            return False

    def disable_motor(self):
        """Disable the motor"""
        self.write_reg(Reg.CONTROL_WORD, 0x0006)
        time.sleep(0.1)

    def move_relative(self, distance_mm: float, velocity_mm_s: float = 10.0) -> bool:
        """
        Relative move

        Args:
            distance_mm: distance to move (mm)
            velocity_mm_s: speed (mm/s)
        """
        # Calculate pulse count (assume 1000 pulses/mm)
        pulses_per_mm = 1000  # 10000 pulses/rev, 10mm/rev
        pulses = int(distance_mm * pulses_per_mm)
        velocity = int(velocity_mm_s * pulses_per_mm)

        print(f"\nMove {distance_mm}mm ({pulses} pulses)")
        print(f"Speed: {velocity_mm_s}mm/s ({velocity} pulses/s)")

        # Read current position
        start_pos = self.read_reg32(Reg.POSITION_ACTUAL)
        target_pos = start_pos + pulses
        print(f"Start position: {start_pos}")
        print(f"Target position: {target_pos}")

        # Set PP mode
        self.write_reg(Reg.OP_MODE, 1)  # PP mode
        time.sleep(0.1)

        mode = self.read_reg(Reg.OP_MODE_DISPLAY)
        print(f"Current mode: {mode}")

        # Set motion parameters
        self.write_reg32(Reg.PROFILE_VELOCITY, velocity)
        self.write_reg32(Reg.PROFILE_ACCEL, velocity * 2)  # acceleration
        self.write_reg32(Reg.PROFILE_DECEL, velocity * 2)  # deceleration

        # Set target position
        self.write_reg32(Reg.TARGET_POSITION, target_pos)

        # Enable
        if not self.enable_motor():
            print("Enable failed!")
            return False

        # Check status
        status = self.check_status()
        if status["warning"] or status["neg_limit"] or status["pos_limit"]:
            print("Abnormal status, cannot move!")
            self.print_status()
            return False

        # Trigger new position command (Bit 4 rising edge)
        print("\nTriggering move...")
        self.write_reg(Reg.CONTROL_WORD, 0x000F)  # Clear new setpoint
        time.sleep(0.05)
        self.write_reg(Reg.CONTROL_WORD, 0x001F)  # Set new setpoint (absolute)

        # Monitor the move
        print("\nMonitoring move...")
        start_time = time.time()
        last_pos = start_pos

        while time.time() - start_time < 10:  # 10 second timeout
            try:
                pos = self.read_reg32(Reg.POSITION_ACTUAL)
                status = self.read_reg(Reg.STATUS_WORD)
                delta = pos - last_pos

                moved = pos - start_pos
                moved_mm = moved / pulses_per_mm

                print(
                    f"  Position: {pos:10d} | Moved: {moved:+8d} ({moved_mm:+.3f}mm) | Status: 0x{status:04X}"
                )

                # Check target reached
                if status & 0x0400:  # Target reached
                    print("\nTarget reached!")
                    break

                # Check warning
                if status & 0x0080:
                    print("\nWarning!")
                    break

                last_pos = pos
                time.sleep(0.2)

            except Exception as e:
                print(f"Read error: {e}")
                time.sleep(0.1)

        # Final result
        end_pos = self.read_reg32(Reg.POSITION_ACTUAL)
        total_moved = end_pos - start_pos
        total_mm = total_moved / pulses_per_mm

        print("\n" + "=" * 50)
        print("Move result")
        print("=" * 50)
        print(f"Start position: {start_pos}")
        print(f"End position: {end_pos}")
        print(f"Pulses moved: {total_moved}")
        print(f"Distance moved: {total_mm:.3f} mm")
        print(f"Expected distance: {distance_mm:.3f} mm")

        error = abs(total_mm - distance_mm)
        error_pct = (error / abs(distance_mm)) * 100 if distance_mm else 0
        print(f"Error: {error:.3f} mm ({error_pct:.1f}%)")

        if error_pct > 10:
            print(
                "\n*** Error too large! Please check the encoder resolution or gear ratio settings ***"
            )

        return True

    def run_test(self, distance_mm: float = 10.0):
        """Run the test"""
        print("\n" + "=" * 60)
        print("Encoder resolution verification test")
        print("=" * 60)
        print(f"Test distance: {distance_mm} mm")
        print("=" * 60)

        if not self.connect():
            return

        try:
            # 1. Read settings
            self.read_encoder_settings()

            # 2. Check status
            print("\n" + "-" * 50)
            print("Checking initial status")
            print("-" * 50)
            status = self.print_status()

            # 3. If there is a limit switch issue, try to disable it
            if status["neg_limit"] or status["pos_limit"]:
                print("\nLimit switch state detected, trying to disable limit switch functions...")
                self.disable_limit_functions()
                self.fault_reset()
                time.sleep(0.5)

                print("\nRe-checking status...")
                status = self.print_status()

                if status["neg_limit"] or status["pos_limit"]:
                    print("\n" + "!" * 50)
                    print("Limit switch state still present!")
                    print("Please power cycle the drive and run this script again.")
                    print("!" * 50)
                    return

            # 4. Run the move test
            print("\n" + "-" * 50)
            print(f"Running {distance_mm}mm move test")
            print("-" * 50)

            input(
                f"\nAbout to move {distance_mm}mm. Confirm it is safe, then press Enter to continue..."
            )

            self.move_relative(distance_mm)

            # 5. Disable
            self.disable_motor()

            print("\n" + "-" * 50)
            print(
                "Please measure the actual distance moved with a ruler and compare with the expected 10mm."
            )
            print("-" * 50)

        except KeyboardInterrupt:
            print("\nTest interrupted")
            self.disable_motor()
        except Exception as e:
            print(f"\nError: {e}")
            import traceback

            traceback.print_exc()
        finally:
            self.disconnect()


def main():
    parser = argparse.ArgumentParser(description="Encoder resolution verification")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=0x03, help="Slave address")
    parser.add_argument("--distance", type=float, default=10.0, help="Test distance (mm)")
    args = parser.parse_args()

    verifier = EncoderVerifier(args.port, args.slave_id)
    verifier.run_test(args.distance)


if __name__ == "__main__":
    main()
