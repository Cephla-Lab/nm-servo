"""
Fault Code Descriptions

Error codes reported in 603Fh, with Chinese and English descriptions
(NiMotion Modbus manual B06, chapter 8).
"""

from typing import Dict, Tuple

# code -> (Chinese, English)
FAULT_CODES: Dict[int, Tuple[str, str]] = {
    # Current / overload
    0x2300: ("电机过流", "Motor overcurrent"),
    0x2311: ("电机过载", "Motor overload"),
    0x2312: ("电机堵转", "Motor stalling"),
    # Voltage
    0x3210: ("电源过压", "Power overvoltage"),
    0x3220: ("电源欠压", "Power undervoltage"),
    # Temperature
    0x4210: ("过温保护", "Over temperature"),
    0x4220: ("低温保护", "Low temperature"),
    # Parameters
    0x6320: ("参数设置错误", "Parameter setting error"),
    # Encoder
    0x7301: ("编码器电池电压过低", "Encoder battery low voltage"),
    0x7302: ("编码器电池警告", "Encoder battery warning"),
    0x7303: ("编码器通信失败", "Encoder communication failure"),
    0x7304: ("编码器多圈未校准", "Encoder multi-turn not calibrated"),
    0x7305: ("Z 脉冲故障", "Z pulse fault"),
    # Not cleared by a fault reset (seen on the Y2 and Z3 drives)
    0x7306: ("编码器故障（请断电重启驱动器）", "Encoder fault (power-cycle the drive)"),
    0x7307: ("编码器警告", "Encoder warning"),
    0x7309: ("编码器内部故障", "Encoder internal fault"),
    0x7310: ("超速", "Overspeed"),
    # Communication
    0x7501: ("通信看门狗超时", "Communication watchdog timeout"),
    # Motion
    0x8610: ("回零超时", "Homing timeout"),
    0x8611: ("跟随误差", "Following error"),
    0x8613: ("软件限位", "Software position limit"),
    0x8614: ("限位开关触发", "Limit switch triggered"),
    # STO
    0xFF05: ("STO_1 关断失败", "STO_1 failed to close"),
    0xFF06: ("STO_1 使能失败", "STO_1 failed to enable"),
    0xFF07: ("STO_2 关断失败", "STO_2 failed to close"),
    0xFF08: ("STO_2 使能失败", "STO_2 failed to enable"),
    0xFF09: ("STO 输入异常", "STO input abnormal"),
    0xFF0A: ("STO 使能状态", "STO enabled state"),
}


def describe_fault(code: int, chinese: bool = False) -> str:
    """Description of an error code ("" for 0)"""
    if code == 0:
        return ""
    # Some codes carry extra information in the high 16 bits
    entry = FAULT_CODES.get(code) or FAULT_CODES.get(code & 0xFFFF)
    if entry is None:
        return "未知故障" if chinese else "Unknown fault"
    return entry[0] if chinese else entry[1]
