"""
Fault Code Descriptions

Error codes reported in 603Fh and their descriptions (NiMotion Modbus
manual B06, chapter 8).
"""

from typing import Dict

FAULT_CODES: Dict[int, str] = {
    # Current / overload
    0x2300: "Motor overcurrent",
    0x2311: "Motor overload",
    0x2312: "Motor stalling",
    # Voltage
    0x3210: "Power overvoltage",
    0x3220: "Power undervoltage",
    # Temperature
    0x4210: "Over temperature",
    0x4220: "Low temperature",
    # Parameters
    0x6320: "Parameter setting error",
    # Encoder
    0x7301: "Encoder battery low voltage",
    0x7302: "Encoder battery warning",
    0x7303: "Encoder communication failure",
    0x7304: "Encoder multi-turn not calibrated",
    0x7305: "Z pulse fault",
    # Not cleared by a fault reset (seen on the Y2 and Z3 drives)
    0x7306: "Encoder fault (power-cycle the drive)",
    0x7307: "Encoder warning",
    0x7309: "Encoder internal fault",
    0x7310: "Overspeed",
    # Communication
    0x7501: "Communication watchdog timeout",
    # Motion
    0x8610: "Homing timeout",
    0x8611: "Following error",
    0x8613: "Software position limit",
    0x8614: "Limit switch triggered",
    # STO
    0xFF05: "STO_1 failed to close",
    0xFF06: "STO_1 failed to enable",
    0xFF07: "STO_2 failed to close",
    0xFF08: "STO_2 failed to enable",
    0xFF09: "STO input abnormal",
    0xFF0A: "STO enabled state",
}


def describe_fault(code: int) -> str:
    """Description of an error code ("" for 0)"""
    if code == 0:
        return ""
    # Some codes carry extra information in the high 16 bits
    return FAULT_CODES.get(code) or FAULT_CODES.get(code & 0xFFFF) or "Unknown fault"
