#!/usr/bin/env python3
"""
Limit switch and homing configuration diagnostic script

Before running the TC-L4-003 homing test, use this script to check:
1. Digital input (DI) configuration status
2. Current limit switch states
3. Homing parameter configuration
4. Real-time monitoring of limit switch changes

Usage:
    python3 diagnose_limit_switches.py [--port PORT] [--slave-id ID] [--monitor]
"""

import argparse
import logging
import sys
import time
from typing import Dict, List, Optional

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

    # Status registers
    STATUS_WORD = 0x0381
    ERROR_CODE = 0x0382

    # DI configuration (2003h group)
    DI1_FUNCTION = 0x00D5
    DI1_LOGIC = 0x00D6
    DI2_FUNCTION = 0x00D7
    DI2_LOGIC = 0x00D8
    DI3_FUNCTION = 0x00D9
    DI3_LOGIC = 0x00DA

    # Digital input state
    DIGITAL_INPUTS = 0x0447  # 60FDh

    # Homing parameters
    HOMING_METHOD = 0x0416  # 6098h
    HOMING_SPEED_FAST = 0x0417  # 6099h:01
    HOMING_SPEED_SLOW = 0x0419  # 6099h:02
    HOMING_ACCELERATION = 0x041B  # 609Ah
    HOME_OFFSET = 0x03ED  # 607Ch

    # Blocking homing parameters
    BLOCKING_TORQUE = 0x0170  # 2007h:13h
    BLOCKING_TIME = 0x0172  # 2007h:15h

    # Position
    POSITION_ACTUAL = 0x03C8  # 6064h


# DI function number definitions
DI_FUNCTIONS = {
    0: "Undefined",
    1: "Motor enable (NiMotion)",
    2: "Alarm reset",
    6: "Multi-segment command switch 1",
    7: "Multi-segment command switch 2",
    8: "Multi-segment command switch 3",
    9: "Multi-segment command switch 4",
    12: "Pause",
    14: "Positive limit switch",
    15: "Negative limit switch",
    20: "Step enable",
    21: "Velocity direction",
    28: "Multi-segment position/velocity enable",
    31: "Home switch",
    33: "Set origin",
    36: "Analog input direction",
    38: "Clear fault history",
    40: "Quadrature pulse A (DI1)",
    41: "Quadrature pulse B (DI2)",
    42: "Pulse input (DI1)",
    43: "Pulse direction (DI2)",
    44: "Duty cycle input (DI1)",
    45: "Duty cycle direction (DI2)",
}

DI_LOGIC = {
    0: "Active low",
    1: "Active high",
    2: "Rising edge",
    3: "Falling edge",
    4: "Both edges",
}

HOMING_METHODS = {
    17: "Negative limit (reverse)",
    18: "Positive limit (forward)",
    19: "Home switch (forward, positive side)",
    20: "Home switch (forward, negative side)",
    21: "Home switch (reverse, negative side)",
    22: "Home switch (reverse, positive side)",
    23: "Home + positive limit (forward)",
    24: "Home + positive limit (forward)",
    25: "Home + positive limit (forward)",
    26: "Home + positive limit (forward)",
    27: "Home + negative limit (reverse)",
    28: "Home + negative limit (reverse)",
    29: "Home + negative limit (reverse)",
    30: "Home + negative limit (reverse)",
    37: "Blocking detection (forward)",
    38: "Blocking detection (reverse)",
}


class LimitSwitchDiagnostics:
    """Limit switch diagnostic tool"""

    def __init__(self, port: str, slave_id: int):
        self.port = port
        self.slave_id = slave_id
        self.client: Optional[ModbusClient] = None
        self.serial: Optional[SerialPort] = None

    def connect(self) -> bool:
        """Connect to the driver"""
        try:
            self.serial = SerialPort(port=self.port, baudrate=115200, timeout=0.5)
            self.serial.open()
            self.client = ModbusClient(serial_port=self.serial)

            # Verify communication
            status = self.client.read_register(self.slave_id, Reg.STATUS_WORD)
            logger.info(f"Connected successfully, status word: 0x{status:04X}")
            return True
        except Exception as e:
            logger.error(f"Connection failed: {e}")
            return False

    def disconnect(self):
        """Disconnect"""
        if self.serial:
            self.serial.close()

    def _read_register(self, address: int) -> int:
        return self.client.read_register(self.slave_id, address)

    def _read_register_32bit(self, address: int, signed: bool = False) -> int:
        """Read a 32-bit register (big-endian)"""
        values = self.client.read_holding_registers(self.slave_id, address, 2)
        value = (values[0] << 16) | values[1]
        if signed and value >= 0x80000000:
            value -= 0x100000000
        return value

    def diagnose_di_config(self) -> Dict:
        """Diagnose DI configuration"""
        print("\n" + "=" * 60)
        print("Digital input (DI) configuration")
        print("=" * 60)

        di_configs = []
        limit_switches = {"positive": None, "negative": None, "home": None}

        for i, (func_reg, logic_reg) in enumerate(
            [
                (Reg.DI1_FUNCTION, Reg.DI1_LOGIC),
                (Reg.DI2_FUNCTION, Reg.DI2_LOGIC),
                (Reg.DI3_FUNCTION, Reg.DI3_LOGIC),
            ],
            start=1,
        ):
            try:
                func = self._read_register(func_reg)
                logic = self._read_register(logic_reg)

                func_name = DI_FUNCTIONS.get(func, f"Unknown({func})")
                logic_name = DI_LOGIC.get(logic, f"Unknown({logic})")

                di_configs.append(
                    {
                        "di": f"DI{i}",
                        "function": func,
                        "function_name": func_name,
                        "logic": logic,
                        "logic_name": logic_name,
                    }
                )

                print(f"  DI{i}: function={func} ({func_name}), logic={logic} ({logic_name})")

                # Check limit switch configuration
                if func == 14:
                    limit_switches["positive"] = f"DI{i}"
                elif func == 15:
                    limit_switches["negative"] = f"DI{i}"
                elif func == 31:
                    limit_switches["home"] = f"DI{i}"

            except Exception as e:
                print(f"  DI{i}: read failed - {e}")

        print()
        print("Limit switch configuration status:")
        print(f"  Positive limit (function 14): {limit_switches['positive'] or 'Not configured'}")
        print(f"  Negative limit (function 15): {limit_switches['negative'] or 'Not configured'}")
        print(f"  Home switch (function 31): {limit_switches['home'] or 'Not configured'}")

        return {"di_configs": di_configs, "limit_switches": limit_switches}

    def diagnose_di_state(self) -> Dict:
        """Diagnose current DI state"""
        print("\n" + "=" * 60)
        print("Current digital input state")
        print("=" * 60)

        try:
            di_state = self._read_register_32bit(Reg.DIGITAL_INPUTS)
            print(f"  Digital input register (60FDh): 0x{di_state:08X}")
            print()

            # Parse individual bits
            # Per the CiA402 standard, the bit definitions of 60FDh:
            # Bit 0: negative limit
            # Bit 1: positive limit
            # Bit 2: home switch
            signals = {
                "Negative limit (Bit 0)": bool(di_state & 0x0001),
                "Positive limit (Bit 1)": bool(di_state & 0x0002),
                "Home switch (Bit 2)": bool(di_state & 0x0004),
            }

            print("  Signal state (per CiA402 60FDh definition):")
            for name, active in signals.items():
                status = "Triggered" if active else "Not triggered"
                print(f"    {name}: {status}")

            return {"raw": di_state, "signals": signals}

        except Exception as e:
            print(f"  Read failed: {e}")
            return {"error": str(e)}

    def diagnose_homing_config(self) -> Dict:
        """Diagnose homing configuration"""
        print("\n" + "=" * 60)
        print("Homing configuration parameters")
        print("=" * 60)

        config = {}

        try:
            # Homing method
            method = self._read_register(Reg.HOMING_METHOD)
            method_name = HOMING_METHODS.get(method, f"Unknown method({method})")
            config["method"] = method
            config["method_name"] = method_name
            print(f"  Homing method (6098h): {method} - {method_name}")

            # Homing speeds
            speed_fast = self._read_register_32bit(Reg.HOMING_SPEED_FAST)
            speed_slow = self._read_register_32bit(Reg.HOMING_SPEED_SLOW)
            config["speed_fast"] = speed_fast
            config["speed_slow"] = speed_slow
            print(f"  Homing high speed (6099h:01): {speed_fast} user units/s")
            print(f"  Homing low speed (6099h:02): {speed_slow} user units/s")

            # Homing acceleration
            accel = self._read_register_32bit(Reg.HOMING_ACCELERATION)
            config["acceleration"] = accel
            print(f"  Homing acceleration (609Ah): {accel} user units/s²")

            # Home offset
            offset = self._read_register_32bit(Reg.HOME_OFFSET, signed=True)
            config["offset"] = offset
            print(f"  Home offset (607Ch): {offset} user units")

            # Blocking homing parameters
            if method in [37, 38]:
                print()
                print("  Blocking homing parameters:")
                try:
                    torque = self._read_register(Reg.BLOCKING_TORQUE)
                    blocking_time = self._read_register(Reg.BLOCKING_TIME)
                    config["blocking_torque"] = torque
                    config["blocking_time"] = blocking_time
                    print(f"    Blocking torque (2007h:13h): {torque} (0.1%)")
                    print(f"    Blocking time (2007h:15h): {blocking_time} ms")
                except Exception as e:
                    print(f"    Read failed: {e}")

        except Exception as e:
            print(f"  Read failed: {e}")
            config["error"] = str(e)

        return config

    def diagnose_position(self) -> Dict:
        """Diagnose current position"""
        print("\n" + "=" * 60)
        print("Current position")
        print("=" * 60)

        try:
            position = self._read_register_32bit(Reg.POSITION_ACTUAL, signed=True)
            print(f"  Actual position (6064h): {position} user units")
            print(
                f"  Approximately: {position / 10000:.2f} revolutions (assuming 10000 pulses/rev)"
            )
            return {"position": position}
        except Exception as e:
            print(f"  Read failed: {e}")
            return {"error": str(e)}

    def check_safety(self, di_config: Dict, homing_config: Dict) -> List[str]:
        """Check for safety hazards"""
        print("\n" + "=" * 60)
        print("Safety check")
        print("=" * 60)

        warnings = []

        limit_switches = di_config.get("limit_switches", {})
        method = homing_config.get("method", 0)

        # Check limit switch configuration
        if method in [17, 27, 28, 29, 30]:  # requires negative limit
            if not limit_switches.get("negative"):
                warnings.append(
                    "Homing method requires a negative limit switch, but none is configured!"
                )

        if method in [18, 23, 24, 25, 26]:  # requires positive limit
            if not limit_switches.get("positive"):
                warnings.append(
                    "Homing method requires a positive limit switch, but none is configured!"
                )

        if method in [19, 20, 21, 22]:  # requires home switch
            if not limit_switches.get("home"):
                warnings.append("Homing method requires a home switch, but none is configured!")

        if method in [23, 24, 25, 26, 27, 28, 29, 30]:  # requires home + limit
            if not limit_switches.get("home"):
                warnings.append("Homing method requires a home switch, but none is configured!")

        # Check speed
        speed_fast = homing_config.get("speed_fast", 0)
        if speed_fast > 100000:  # > 600 RPM
            warnings.append(
                f"Homing high speed too fast ({speed_fast} user units/s), consider reducing it"
            )

        # Blocking homing check
        if method in [37, 38]:
            if not homing_config.get("blocking_torque"):
                warnings.append(
                    "Using blocking homing, but the blocking torque parameter was not read"
                )
            warnings.append(
                "Note: blocking homing may cause motor overheating or mechanical damage"
            )

        # Print results
        if warnings:
            print("  The following safety hazards were found:")
            for i, w in enumerate(warnings, 1):
                print(f"    {i}. {w}")
        else:
            print("  No obvious safety hazards found")

        return warnings

    def monitor_di_state(self, duration: float = 30.0):
        """Monitor DI state changes in real time"""
        print("\n" + "=" * 60)
        print(f"Real-time monitoring of digital input state (for {duration} seconds)")
        print("Please manually trigger the limit switches to test...")
        print("Press Ctrl+C to stop monitoring")
        print("=" * 60)

        last_state = None
        start_time = time.time()

        try:
            while time.time() - start_time < duration:
                try:
                    di_state = self._read_register_32bit(Reg.DIGITAL_INPUTS)

                    if di_state != last_state:
                        elapsed = time.time() - start_time
                        neg_limit = "Triggered" if di_state & 0x0001 else "---"
                        pos_limit = "Triggered" if di_state & 0x0002 else "---"
                        home_sw = "Triggered" if di_state & 0x0004 else "---"

                        print(
                            f"  [{elapsed:6.2f}s] 0x{di_state:08X} | Neg limit:{neg_limit} | Pos limit:{pos_limit} | Home:{home_sw}"
                        )
                        last_state = di_state

                    time.sleep(0.05)

                except Exception as e:
                    print(f"  Read error: {e}")
                    time.sleep(0.5)

        except KeyboardInterrupt:
            print("\n  Monitoring stopped")

    def run_full_diagnosis(self, monitor: bool = False):
        """Run full diagnosis"""
        print("\n" + "=" * 60)
        print("Limit switch and homing configuration diagnosis")
        print("=" * 60)
        print(f"Serial port: {self.port}")
        print(f"Slave address: 0x{self.slave_id:02X}")

        if not self.connect():
            return

        try:
            di_config = self.diagnose_di_config()
            di_state = self.diagnose_di_state()
            homing_config = self.diagnose_homing_config()
            position = self.diagnose_position()

            warnings = self.check_safety(di_config, homing_config)

            # Recommendations
            print("\n" + "=" * 60)
            print("Recommendations")
            print("=" * 60)

            limit_switches = di_config.get("limit_switches", {})
            if not any(limit_switches.values()):
                print("  1. No limit switches are currently configured")
                print("     If using limit-switch homing, configure the DI functions first:")
                print("     - Positive limit: write 14 to the DI function register")
                print("     - Negative limit: write 15 to the DI function register")
                print("     - Home: write 31 to the DI function register")

            if warnings:
                print(
                    f"  2. Found {len(warnings)} safety hazards; please resolve them before running the homing test"
                )
            else:
                print("  2. Homing test can proceed, but please ensure:")
                print("     - Manually verify the limit switches trigger correctly")
                print("     - Have an emergency stop button ready")
                print("     - Use low speed for the first test")

            if monitor:
                self.monitor_di_state()

        finally:
            self.disconnect()


def main():
    parser = argparse.ArgumentParser(description="Limit switch and homing configuration diagnosis")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port device")
    parser.add_argument("--slave-id", type=int, default=0x03, help="Slave address")
    parser.add_argument("--monitor", action="store_true", help="Enable real-time monitoring mode")
    args = parser.parse_args()

    diag = LimitSwitchDiagnostics(args.port, args.slave_id)
    diag.run_full_diagnosis(monitor=args.monitor)


if __name__ == "__main__":
    main()
