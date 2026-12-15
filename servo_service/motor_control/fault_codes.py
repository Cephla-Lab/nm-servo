"""
Fault Code Descriptions

Error codes reported in 603Fh and their descriptions (NiMotion Modbus
manual B06, chapter 8, and the stepper manual B03, table 8-1).
"""

from typing import Dict

FAULT_CODES: Dict[int, str] = {
    # Current / overload
    0x2300: "Motor overcurrent",
    0x2310: "Power limit alarm",
    0x2311: "Motor overload",
    0x2312: "Motor stalling (axis paused and locked, not in Fault)",
    # Voltage
    0x3210: "Power overvoltage",
    0x3220: "Power undervoltage",
    0x3221: "Power stage supply missing",
    # Temperature
    0x4210: "Over temperature",
    0x4220: "Low temperature",
    # Drive, flash and hardware (stepper manual B03)
    0x5080: "Driver fault (restart the drive)",
    0x5540: "Flash operation fault",
    0x5541: "Flash initialization fault",
    0x5542: "Flash checksum warning",
    0x5543: "No parameters in the flash user area",
    0x5544: "Power-off position save failed",
    0x5545: "Power-off data not saved",
    0x6000: "Hardware initialization fault (restart the drive)",
    # Parameters
    0x6320: "Parameter setting error",
    0x6321: "Registration fault",
    # Encoder
    0x7301: "Encoder battery low voltage",
    0x7302: "Encoder battery warning",
    0x7303: "Encoder communication failure",
    0x7304: "Encoder multi-turn not calibrated",
    0x7305: "Z pulse fault",
    # Not cleared by a fault reset (seen on the Y2 and Z3 drives)
    0x7306: "Encoder fault (power-cycle the drive)",
    0x7307: "Encoder warning",
    0x7308: "Encoder calibration failed",
    0x7309: "Encoder internal fault",
    0x7310: "Overspeed",
    # Communication
    0x7501: "Communication watchdog timeout (axis paused and locked, not in Fault)",
    0x7502: "Modbus: illegal data address",
    0x7503: "Modbus: illegal data value",
    0x7505: "Modbus: acknowledge (drive still processing)",
    0x7506: "Modbus: drive busy",
    0x750C: "Modbus sync request: more data than mapped",
    0x750D: "Modbus sync request: data count differs from the mapping",
    0x750E: "Modbus sync unicast: wrong node address",
    # Motion
    0x8311: "Torque limit protection",
    0x8610: "Homing timeout",
    0x8611: "Following error",
    0x8613: "Software position limit (axis paused and locked, not in Fault)",
    0x8614: "Limit switch triggered (axis paused and locked, not in Fault)",
    0x8615: "Profile calculation error",
    0x8616: "Target position overflow",
    0x8617: "Profile parameters too small",
    # Motor identification and parameters
    0xFF01: "Motor parameter identification fault",
    0xFF02: "Parameter save fault",
    0xFF0C: "Encoder calibration timeout",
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
