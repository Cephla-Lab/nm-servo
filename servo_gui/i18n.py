"""
Translations (English / Chinese)

tr(key, **fields) returns the text in the current language. The language is
saved with QSettings; the main window rebuilds its views when it changes.
"""

import logging
from enum import Enum
from typing import Dict, Set, Tuple

from PyQt5.QtCore import QSettings

logger = logging.getLogger(__name__)


class Language(Enum):
    ENGLISH = "en"
    CHINESE = "zh"


_SETTINGS = ("Cephla", "nm-servo")
_KEY = "language"
_current = Language.ENGLISH

# Keys requested by tr() that have no entry (checked by the tests)
MISSING: Set[str] = set()


def load_language() -> Language:
    """Load the saved language (default English)"""
    global _current
    saved = QSettings(*_SETTINGS).value(_KEY, Language.ENGLISH.value)
    _current = Language.CHINESE if saved == Language.CHINESE.value else Language.ENGLISH
    return _current


def set_language(language: Language) -> None:
    global _current
    _current = language
    QSettings(*_SETTINGS).setValue(_KEY, language.value)


def get_language() -> Language:
    return _current


def is_chinese() -> bool:
    return _current == Language.CHINESE


def tr(key: str, **fields: object) -> str:
    entry = TRANSLATIONS.get(key)
    if entry is None:
        MISSING.add(key)
        return key
    text = entry[1] if _current == Language.CHINESE else entry[0]
    return text.format(**fields) if fields else text


# key: (English, Chinese)
TRANSLATIONS: Dict[str, Tuple[str, str]] = {
    # Application
    "app.title": ("NiMotion Servo Control", "NiMotion 伺服电机控制"),
    "app.about": (
        "NiMotion Servo Control {version}\n\n"
        "NiMotion integrated servo motors over Modbus RTU (CiA402).\n"
        "https://github.com/Cephla-Lab/nm-servo",
        "NiMotion 伺服电机控制 {version}\n\n"
        "通过 Modbus RTU (CiA402) 控制 NiMotion 一体化伺服电机。\n"
        "https://github.com/Cephla-Lab/nm-servo",
    ),
    "app.confirm": ("Confirm", "确认"),
    "app.error": ("Error", "错误"),
    "app.warning": ("Warning", "警告"),
    "app.connected_to": ("Connected · {axis} (slave {slave})", "已连接 · {axis} (从站 {slave})"),
    "app.quit_busy": (
        "A drive command is still running. Stop the motor and quit?",
        "驱动器命令仍在执行。停止电机并退出?",
    ),
    # Menus and tabs
    "menu.file": ("&File", "文件(&F)"),
    "menu.exit": ("E&xit", "退出(&X)"),
    "menu.control": ("&Control", "控制(&C)"),
    "menu.view": ("&View", "视图(&V)"),
    "menu.language": ("&Language", "语言(&L)"),
    "menu.help": ("&Help", "帮助(&H)"),
    "menu.about": ("&About", "关于(&A)"),
    "tab.motion": ("Motion", "运动控制"),
    "tab.registers": ("Registers", "寄存器"),
    "tab.console": ("Modbus Console", "Modbus 调试"),
    # Connection
    "conn.title": ("Connection", "连接"),
    "conn.port": ("Port", "串口"),
    "conn.baud": ("Baud rate", "波特率"),
    "conn.refresh": ("Refresh", "刷新"),
    "conn.connect": ("Connect", "连接"),
    "conn.disconnect": ("Disconnect", "断开"),
    "conn.connected": ("Connected", "已连接"),
    "conn.connecting": ("Connecting...", "连接中..."),
    "conn.disconnected": ("Not connected", "未连接"),
    # Simulation
    "sim.port": ("Simulated drives", "模拟驱动器"),
    "sim.title": ("Simulation", "模拟"),
    "menu.simulation": ("&Simulation", "模拟(&S)"),
    "sim.inject_fault": ("Inject a fault on the current axis", "在当前轴注入故障"),
    "sim.offline": ("Current axis stops responding", "当前轴停止响应"),
    "conn.select_port": ("Select or type a serial port.", "请选择或输入串口。"),
    "conn.axis": ("Axis", "轴"),
    "conn.axis_info": (
        "Slave {slave} · {model} · stroke {lo}-{hi} mm",
        "从站 {slave} · {model} · 行程 {lo}-{hi} mm",
    ),
    "conn.brake": ("brake", "抱闸"),
    # Status
    "status.title": ("Status", "状态"),
    "status.position": ("Position", "位置"),
    "status.velocity": ("Velocity", "速度"),
    "status.torque": ("Torque", "转矩"),
    "status.state": ("Drive state", "驱动器状态"),
    "status.mode": ("Mode", "运行模式"),
    "status.error": ("Error", "错误码"),
    "status.status_word": ("Status word", "状态字"),
    "status.enabled": ("Enabled", "使能"),
    "status.fault": ("Fault", "故障"),
    "status.homed": ("Homed", "已回零"),
    "status.target": ("Target reached", "到达目标"),
    "status.stroke": ("Stroke position", "行程位置"),
    "status.none": ("None", "无"),
    "status.no_response": ("No response", "无响应"),
    "status.clear_fault": ("Clear fault", "清除故障"),
    "status.clear_fault_tip": (
        "Fault reset (control word bit 7); only acts if the drive is in the Fault state",
        "故障复位 (控制字 bit7)；仅在驱动器处于故障状态时执行",
    ),
    # Motion
    "motion.enable": ("Enable", "使能"),
    "motion.disable": ("Disable", "禁用"),
    "motion.stop": ("Stop", "停止"),
    "motion.stop_tip": ("Halt the moving axis (Space)", "暂停运动中的轴 (空格)"),
    "motion.estop": ("E-STOP", "急停"),
    "motion.estop_tip": (
        "Quick stop the moving axis (Esc); the drive then switches off",
        "快速停止运动中的轴 (Esc)；随后驱动器断开使能",
    ),
    "motion.jog": ("Jog", "点动"),
    "motion.speed": ("Speed", "速度"),
    "motion.jog_negative": ("◀ Jog −", "◀ 点动 −"),
    "motion.jog_positive": ("Jog + ▶", "点动 + ▶"),
    "motion.jog_tip": (
        "Hold to move toward the end of the stroke; release to stop",
        "按住向行程端点运动；松开停止",
    ),
    "motion.step": ("Step", "步长"),
    "motion.move": ("Move", "位置移动"),
    "motion.target": ("Target / distance", "目标 / 距离"),
    "motion.move_to": ("Move to", "移动到"),
    "motion.move_by": ("Move by", "相对移动"),
    "motion.presets": ("Presets", "预设"),
    "motion.preset_min": ("Min", "最小"),
    "motion.preset_mid": ("Middle", "中间"),
    "motion.preset_max": ("Max", "最大"),
    "motion.homing": ("Homing", "回零"),
    "motion.home": ("Home", "回零"),
    "motion.home_method": ("Method {n}: {method}", "方式 {n}: {method}"),
    "motion.home_confirm": (
        "Home axis {axis}? It will move.",
        "确定对 {axis} 轴回零? 轴将会运动。",
    ),
    "motion.set_home": ("Current position as home", "当前位置设为原点"),
    "motion.set_home_confirm": (
        "Make the current position of axis {axis} the origin?",
        "将 {axis} 轴当前位置设为原点?",
    ),
    "motion.fault_reset": ("Fault reset", "故障复位"),
    "motion.profile": ("Motion profile", "运动参数"),
    "motion.velocity": ("Velocity", "速度"),
    "motion.acceleration": ("Acceleration", "加速度"),
    "motion.deceleration": ("Deceleration", "减速度"),
    "motion.apply": ("Apply", "应用"),
    "motion.read": ("Read", "读取"),
    "motion.defaults": ("Defaults", "默认值"),
    # Registers
    "regs.category": ("Category", "类别"),
    "regs.all": ("All", "全部"),
    "regs.cat.control": ("Control", "核心控制"),
    "regs.cat.position": ("Position", "位置控制"),
    "regs.cat.velocity": ("Velocity", "速度控制"),
    "regs.cat.homing": ("Homing", "回零控制"),
    "regs.cat.di_config": ("Digital inputs", "DI 配置"),
    "regs.cat.encoder": ("Encoder / gear", "编码器 / 传动比"),
    "regs.col.name": ("Name", "名称"),
    "regs.col.address": ("Address", "地址"),
    "regs.col.index": ("Index", "索引"),
    "regs.col.value": ("Value", "当前值"),
    "regs.col.expected": ("Expected", "期望值"),
    "regs.col.unit": ("Unit", "单位"),
    "regs.col.description": ("Description", "说明"),
    "regs.read": ("Read", "读取"),
    "regs.read_tip": ("Read the registers shown", "读取显示的寄存器"),
    "regs.verify": ("Verify", "校验"),
    "regs.verify_tip": (
        "Compare with what the axis configuration writes to the drive",
        "与轴配置写入驱动器的值比较",
    ),
    "regs.save": ("Save to flash", "保存到 Flash"),
    "regs.save_tip": (
        "Make the drive keep its current parameters after power-off (motor must be disabled)",
        "保存当前参数，断电后保持 (电机须先禁用)",
    ),
    "regs.save_confirm": (
        "Save the current parameters of axis {axis} to the drive's flash?\n"
        "They will be kept after power-off.",
        "确定将 {axis} 轴当前参数保存到驱动器 Flash?\n断电后仍会保持。",
    ),
    "regs.verify_ok": (
        "All registers match the axis configuration.",
        "所有寄存器与轴配置一致。",
    ),
    "regs.verify_bad": (
        "These registers differ from the axis configuration:",
        "以下寄存器与轴配置不一致:",
    ),
    "regs.mismatch": ("Differs from the axis configuration", "与轴配置不一致"),
    "regs.none_selected": ("No register selected", "未选择寄存器"),
    "regs.value_hint": ("value (decimal or 0x…)", "数值 (十进制或 0x…)"),
    "regs.write": ("Write", "写入"),
    "regs.read_one": ("Read", "读取"),
    "regs.free": ("Any register", "任意寄存器"),
    "regs.address": ("Address (hex)", "地址 (十六进制)"),
    "regs.bad_address": ("Enter a hex address, e.g. 0381.", "请输入十六进制地址，例如 0381。"),
    "regs.bad_value": (
        "Enter a number (decimal, or hex with 0x).",
        "请输入数字 (十进制，或 0x 开头的十六进制)。",
    ),
    "regs.out_of_range": ("Value out of range for this register.", "数值超出该寄存器范围。"),
    "regs.critical_confirm": (
        "{name} is critical: a wrong value can stop the axis from working.\nWrite {value}?",
        "{name} 为关键寄存器: 错误的值可能导致轴无法工作。\n确定写入 {value}?",
    ),
    "regs.readback_differs": (
        "Read back {value}: the drive did not take the value.",
        "回读值为 {value}: 驱动器未接受该值。",
    ),
    # Modbus console
    "console.request": ("Request", "请求"),
    "console.slave": ("Slave", "从站"),
    "console.function": ("Function", "功能码"),
    "console.fc03": ("03 Read holding registers", "03 读保持寄存器"),
    "console.fc04": ("04 Read input registers", "04 读输入寄存器"),
    "console.fc06": ("06 Write single register", "06 写单个寄存器"),
    "console.fc10": ("10 Write multiple registers", "10 写多个寄存器"),
    "console.address": ("Address (hex)", "地址 (十六进制)"),
    "console.count": ("Count", "数量"),
    "console.values": ("Values", "数据"),
    "console.values_hint": (
        "e.g. 6 7 15, or 0x000F (negative = INT16)",
        "例如 6 7 15，或 0x000F (负数 = INT16)",
    ),
    "console.frame": ("Frame", "报文"),
    "console.send": ("Send", "发送"),
    "console.quick": ("Quick read:", "快速读取:"),
    "console.one_value": ("FC 06 writes exactly one value", "功能码 06 只能写一个值"),
    "console.no_values": ("Enter the values to write", "请输入要写入的数据"),
    "console.write_ok": ("write acknowledged", "写入成功"),
    "console.clear": ("Clear log", "清空日志"),
    "console.save_log": ("Save log…", "保存日志…"),
    "console.reset_stats": ("Reset counters", "重置统计"),
    "console.stats": (
        "TX {tx} · RX {rx} · errors {err} · success {rate}",
        "发送 {tx} · 接收 {rx} · 错误 {err} · 成功率 {rate}",
    ),
    # Messages
    "msg.busy": ("A drive command is still running.", "驱动器命令正在执行。"),
    "msg.not_connected": ("Not connected", "未连接"),
    "msg.connect_failed": ("Connection failed", "连接失败"),
    "msg.disconnect_failed": ("Disconnect failed", "断开失败"),
    "msg.axis_failed": ("Axis switch failed", "切换轴失败"),
    "msg.axis_no_response": (
        "Axis {axis} (slave {slave}) does not respond.",
        "{axis} 轴 (从站 {slave}) 无响应。",
    ),
    "msg.enable_failed": ("Enable failed", "使能失败"),
    "msg.disable_failed": ("Disable failed", "禁用失败"),
    "msg.fault_reset_failed": ("Fault reset failed", "故障复位失败"),
    "msg.home_failed": ("Homing failed", "回零失败"),
    "msg.homed": ("Axis {axis} homed", "{axis} 轴已回零"),
    "msg.move_failed": ("Move failed", "运动失败"),
    "msg.jog_failed": ("Jog failed", "点动失败"),
    "msg.stop_failed": ("Stop failed", "停止失败"),
    "msg.profile_failed": ("Motion profile", "运动参数"),
    "msg.profile_applied": ("Motion profile applied", "运动参数已应用"),
    "msg.save_failed": ("Saving parameters failed", "保存参数失败"),
    "msg.saved": ("Parameters saved to flash", "参数已保存到 Flash"),
    "msg.read_failed": ("Read failed", "读取失败"),
    "msg.write_failed": ("Write failed", "写入失败"),
}
