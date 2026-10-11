#!/usr/bin/env python3
"""
Limit switch wiring detection script

Detects which port each limit switch is wired to by monitoring DI signal changes.

Usage:
1. Run the script
2. Manually trigger each limit switch as prompted
3. The script detects and reports the wiring
"""

import argparse
import logging
import sys
import time
from typing import Dict, List, Optional, Tuple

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

    # DI monitor register (200Bh:05h) - Note: it is 0x01E2, not 0x01E3!
    DI_MONITOR = 0x01E2

    # DI configuration
    DI1_FUNCTION = 0x00D5
    DI1_LOGIC = 0x00D6
    DI2_FUNCTION = 0x00D7
    DI2_LOGIC = 0x00D8
    DI3_FUNCTION = 0x00D9
    DI3_LOGIC = 0x00DA


class LimitSwitchDetector:
    """Limit switch detector"""

    def __init__(self, port: str, slave_id: int):
        self.port = port
        self.slave_id = slave_id
        self.client: Optional[ModbusClient] = None
        self.serial: Optional[SerialPort] = None
        self.detected_wiring: Dict[str, Optional[int]] = {
            "negative_limit": None,
            "positive_limit": None,
            "home_switch": None,
        }

    def connect(self) -> bool:
        """Connect to the drive"""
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

    def _read_di_state(self) -> int:
        """Read the raw DI state"""
        return self.client.read_register(self.slave_id, Reg.DI_MONITOR)

    def _parse_di_bits(self, state: int) -> Dict[str, bool]:
        """Parse the state of each DI bit"""
        return {
            "DI1": bool(state & 0x0001),
            "DI2": bool(state & 0x0002),
            "DI3": bool(state & 0x0004),
        }

    def monitor_for_change(self, timeout: float = 10.0) -> Optional[Tuple[str, bool]]:
        """Monitor DI changes; return the changed DI and its new state"""
        initial_state = self._read_di_state()
        initial_bits = self._parse_di_bits(initial_state)

        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                current_state = self._read_di_state()
                current_bits = self._parse_di_bits(current_state)

                # Detect change
                for di_name in ["DI1", "DI2", "DI3"]:
                    if current_bits[di_name] != initial_bits[di_name]:
                        return (di_name, current_bits[di_name])

                time.sleep(0.05)
            except Exception:
                time.sleep(0.1)

        return None

    def detect_switch(self, switch_name: str, description: str) -> Optional[int]:
        """Detect the wiring of a single switch"""
        print(f"\n{'='*50}")
        print(f"Detecting: {switch_name}")
        print(f"{'='*50}")
        print(f"Please {description}")
        print("Waiting for detection... (10 second timeout)")
        print()

        # Show current state
        initial_state = self._read_di_state()
        initial_bits = self._parse_di_bits(initial_state)
        print(
            f"Current DI state: DI1={'High' if initial_bits['DI1'] else 'Low'}, "
            f"DI2={'High' if initial_bits['DI2'] else 'Low'}, "
            f"DI3={'High' if initial_bits['DI3'] else 'Low'}"
        )
        print()

        result = self.monitor_for_change(timeout=10.0)

        if result:
            di_name, new_state = result
            di_num = int(di_name[2])  # Extract the number
            state_str = "High level" if new_state else "Low level"
            print(f"Detected {di_name} changed to {state_str}")
            print(f">>> {switch_name} is wired to {di_name}")
            return di_num
        else:
            print("No DI change detected")
            return None

    def run_detection(self):
        """Run the complete detection procedure"""
        print("\n" + "=" * 60)
        print("Limit switch wiring detection")
        print("=" * 60)
        print(f"Serial port: {self.port}")
        print(f"Slave address: 0x{self.slave_id:02X}")
        print()
        print(
            "This script will guide you through detecting the wiring location of the limit switches."
        )
        print("Follow the prompts and manually trigger the corresponding limit switch.")
        print()

        if not self.connect():
            return

        try:
            # Show current DI state
            state = self._read_di_state()
            bits = self._parse_di_bits(state)
            print(f"Current raw DI state: 0x{state:04X}")
            print(f"  DI1: {'High' if bits['DI1'] else 'Low'}")
            print(f"  DI2: {'High' if bits['DI2'] else 'Low'}")
            print(f"  DI3: {'High' if bits['DI3'] else 'Low'}")

            input("\nPress Enter to start detecting the negative limit switch...")

            # Detect negative limit
            neg_di = self.detect_switch(
                "Negative limit switch",
                "manually trigger the NEGATIVE limit switch (Z-axis downward limit)",
            )
            self.detected_wiring["negative_limit"] = neg_di

            if neg_di:
                input(
                    "\nAfter releasing the switch, press Enter to continue detecting the positive limit..."
                )
            else:
                input(
                    "\nPress Enter to continue detecting the positive limit (skip if there is no negative limit)..."
                )

            # Detect positive limit
            pos_di = self.detect_switch(
                "Positive limit switch",
                "manually trigger the POSITIVE limit switch (Z-axis upward limit)",
            )
            self.detected_wiring["positive_limit"] = pos_di

            if pos_di:
                input(
                    "\nAfter releasing the switch, press Enter to continue detecting the home switch..."
                )
            else:
                input(
                    "\nPress Enter to continue detecting the home switch (skip if there is no positive limit)..."
                )

            # Detect home switch
            home_di = self.detect_switch(
                "Home switch", "manually trigger the HOME switch (if present)"
            )
            self.detected_wiring["home_switch"] = home_di

            # Show results
            self.show_results()

        except KeyboardInterrupt:
            print("\n\nDetection cancelled")
        finally:
            self.disconnect()

    def show_results(self):
        """Show the detection results"""
        print("\n" + "=" * 60)
        print("Detection results summary")
        print("=" * 60)

        detected_any = False

        if self.detected_wiring["negative_limit"]:
            print(f"  Negative limit switch: DI{self.detected_wiring['negative_limit']}")
            detected_any = True
        else:
            print("  Negative limit switch: not detected")

        if self.detected_wiring["positive_limit"]:
            print(f"  Positive limit switch: DI{self.detected_wiring['positive_limit']}")
            detected_any = True
        else:
            print("  Positive limit switch: not detected")

        if self.detected_wiring["home_switch"]:
            print(f"  Home switch: DI{self.detected_wiring['home_switch']}")
            detected_any = True
        else:
            print("  Home switch: not detected")

        if detected_any:
            print("\n" + "-" * 60)
            print("Suggested DI configuration commands:")
            print("-" * 60)

            if self.detected_wiring["negative_limit"]:
                di = self.detected_wiring["negative_limit"]
                func_reg = [0x00D5, 0x00D7, 0x00D9][di - 1]
                print(f"  # Configure DI{di} as negative limit (function 15)")
                print(f"  write_register(0x03, 0x{func_reg:04X}, 15)")

            if self.detected_wiring["positive_limit"]:
                di = self.detected_wiring["positive_limit"]
                func_reg = [0x00D5, 0x00D7, 0x00D9][di - 1]
                print(f"  # Configure DI{di} as positive limit (function 14)")
                print(f"  write_register(0x03, 0x{func_reg:04X}, 14)")

            if self.detected_wiring["home_switch"]:
                di = self.detected_wiring["home_switch"]
                func_reg = [0x00D5, 0x00D7, 0x00D9][di - 1]
                print(f"  # Configure DI{di} as home switch (function 31)")
                print(f"  write_register(0x03, 0x{func_reg:04X}, 31)")

            # Generate automatic configuration script
            print("\n" + "-" * 60)
            print(
                "Do you want to apply these configurations automatically? (a configuration script will be created)"
            )
            print("-" * 60)
        else:
            print("\nNo limit switches were detected.")
            print("Possible causes:")
            print("  1. Limit switches are not wired")
            print("  2. Limit switches are wired incorrectly")
            print("  3. Limit switches are damaged")
            print("\nSuggestions:")
            print("  - Check the limit switch wiring")
            print("  - Test the limit switches with a multimeter")
            print("  - Consider using blocking homing (method 37/38)")


def main():
    parser = argparse.ArgumentParser(description="Limit switch wiring detection")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=0x03, help="Slave address")
    args = parser.parse_args()

    detector = LimitSwitchDetector(args.port, args.slave_id)
    detector.run_detection()


if __name__ == "__main__":
    main()
