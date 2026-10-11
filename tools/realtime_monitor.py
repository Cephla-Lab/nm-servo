#!/usr/bin/env python3
"""
Real-time motor status monitoring script

Used to monitor motor status in the background during comprehensive testing,
raising an alert when an anomaly is detected.
"""

import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from servo_service.modbus_rtu.client import ModbusClient
from servo_service.serial_comm.serial_port import SerialPort

# Register addresses
REG_CONTROL_WORD = 0x0380
REG_STATUS_WORD = 0x0381
REG_ERROR_CODE = 0x037F
REG_OPERATION_MODE = 0x03C3
REG_POSITION = 0x03C8
REG_VELOCITY = 0x03D5

# Z axis slave address
SLAVE_ID = 0x03

# Status word bit definitions
STATUS_READY_TO_SWITCH_ON = 0x0001
STATUS_SWITCHED_ON = 0x0002
STATUS_OPERATION_ENABLED = 0x0004
STATUS_FAULT = 0x0008
STATUS_VOLTAGE_ENABLED = 0x0010
STATUS_QUICK_STOP = 0x0020
STATUS_SWITCH_ON_DISABLED = 0x0040
STATUS_WARNING = 0x0080
STATUS_TARGET_REACHED = 0x0400
STATUS_INTERNAL_LIMIT = 0x0800

# Control word bit definitions
CTRL_HALT = 0x0100


def decode_status_word(sw):
    """Decode the status word"""
    states = []
    if sw & STATUS_FAULT:
        states.append("FAULT!")
    if sw & STATUS_WARNING:
        states.append("WARNING")
    if sw & STATUS_OPERATION_ENABLED:
        states.append("Enabled")
    elif sw & STATUS_SWITCHED_ON:
        states.append("SwitchedOn")
    elif sw & STATUS_READY_TO_SWITCH_ON:
        states.append("Ready")
    elif sw & STATUS_SWITCH_ON_DISABLED:
        states.append("Disabled")
    if sw & STATUS_TARGET_REACHED:
        states.append("TargetReached")
    if sw & STATUS_INTERNAL_LIMIT:
        states.append("LIMIT!")
    if sw & STATUS_QUICK_STOP:
        states.append("QuickStop")
    return ", ".join(states) if states else "Unknown"


def decode_control_word(cw):
    """Decode the control word"""
    flags = []
    if cw & CTRL_HALT:
        flags.append("HALT")
    if cw & 0x0010:
        flags.append("NewSetpoint")
    if cw & 0x0040:
        flags.append("Relative")
    if cw & 0x000F == 0x000F:
        flags.append("EnableOp")
    elif cw & 0x0007 == 0x0007:
        flags.append("SwitchOn")
    elif cw & 0x0006 == 0x0006:
        flags.append("Shutdown")
    return ", ".join(flags) if flags else f"0x{cw:04X}"


def decode_operation_mode(mode):
    """Decode the operation mode"""
    modes = {
        0: "No mode",
        1: "PP (Position)",
        2: "VM (Velocity)",
        3: "PV (Profile Velocity)",
        4: "PT (Torque)",
        6: "HM (Homing)",
        7: "IP (Interpolation)",
        8: "CSP",
        9: "CSV",
        10: "CST",
    }
    return modes.get(mode, f"Unknown({mode})")


def read_32bit(client, slave, addr):
    """Read a 32-bit register (big endian)"""
    values = client.read_holding_registers(slave, addr, 2)
    return (values[0] << 16) | values[1]


def read_32bit_signed(client, slave, addr):
    """Read a signed 32-bit register"""
    value = read_32bit(client, slave, addr)
    if value >= 0x80000000:
        value -= 0x100000000
    return value


def main():
    port = "/dev/ttyUSB0"
    baudrate = 115200

    print("=" * 70)
    print("Motor real-time status monitor")
    print("=" * 70)
    print(f"Port: {port}, baud rate: {baudrate}, slave: {SLAVE_ID}")
    print("Press Ctrl+C to stop monitoring")
    print("=" * 70)

    serial_port = SerialPort(port=port, baudrate=baudrate)
    serial_port.open()
    client = ModbusClient(serial_port)

    last_status = None
    last_control = None
    last_error = None
    last_mode = None
    error_count = 0

    try:
        while True:
            try:
                timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]

                # Read status
                status_word = client.read_register(SLAVE_ID, REG_STATUS_WORD)
                control_word = client.read_register(SLAVE_ID, REG_CONTROL_WORD)
                error_code = client.read_register(SLAVE_ID, REG_ERROR_CODE)
                op_mode = client.read_register(SLAVE_ID, REG_OPERATION_MODE)
                position = read_32bit_signed(client, SLAVE_ID, REG_POSITION)
                velocity = read_32bit_signed(client, SLAVE_ID, REG_VELOCITY)

                # Convert position and velocity to mm
                position_mm = position / 1000.0
                velocity_mm_s = velocity / 1000.0 * 60  # Convert to mm/s

                # Detect changes and anomalies
                alerts = []

                # Detect fault
                if status_word & STATUS_FAULT:
                    alerts.append(f"⚠️  FAULT detected! Error code: 0x{error_code:04X}")

                # Detect warning
                if status_word & STATUS_WARNING:
                    alerts.append(f"⚠️  WARNING!")

                # Detect limit
                if status_word & STATUS_INTERNAL_LIMIT:
                    alerts.append(f"⚠️  Internal LIMIT triggered!")

                # Detect Halt state
                if control_word & CTRL_HALT:
                    if last_control is not None and not (last_control & CTRL_HALT):
                        alerts.append(f"ℹ️  HALT bit set (motor stopped)")

                # Detect state changes
                status_changed = last_status != status_word
                control_changed = last_control != control_word
                mode_changed = last_mode != op_mode

                # Output status
                if (
                    status_changed
                    or control_changed
                    or mode_changed
                    or alerts
                    or abs(velocity) > 100
                ):
                    status_str = decode_status_word(status_word)
                    control_str = decode_control_word(control_word)
                    mode_str = decode_operation_mode(op_mode)

                    print(f"\n[{timestamp}]")
                    print(f"  Status: 0x{status_word:04X} ({status_str})")
                    print(f"  Control: 0x{control_word:04X} ({control_str})")
                    print(f"  Mode: {mode_str}")
                    print(f"  Position: {position_mm:.3f} mm ({position} pulses)")
                    print(f"  Velocity: {velocity_mm_s:.1f} mm/s ({velocity} pulses/s)")

                    if error_code != 0:
                        print(f"  Error: 0x{error_code:04X}")

                    for alert in alerts:
                        print(f"  {alert}")

                # Update the previous state
                last_status = status_word
                last_control = control_word
                last_error = error_code
                last_mode = op_mode
                error_count = 0

            except Exception as e:
                error_count += 1
                if error_count <= 3:
                    print(f"\n[{timestamp}] ❌ Communication error: {e}")
                elif error_count == 4:
                    print(f"\n[{timestamp}] ❌ Consecutive communication errors, pausing alerts...")

            time.sleep(0.2)  # 200ms polling interval

    except KeyboardInterrupt:
        print("\n\nMonitoring stopped")
    finally:
        serial_port.close()


if __name__ == "__main__":
    main()
