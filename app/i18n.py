"""
Internationalization (i18n) Module

Provides English UI text and language-setting persistence.
"""

import logging
from enum import Enum
from typing import Callable, Dict, List, Optional

from PyQt5.QtCore import QSettings

logger = logging.getLogger(__name__)


class Language(Enum):
    """Supported languages"""
    CHINESE = "zh"
    ENGLISH = "en"


# Application configuration
_APP_NAME = "NiMotionServoControl"
_ORG_NAME = "NiMotion"
_SETTINGS_KEY_LANGUAGE = "app/language"

# Current language
_current_language = Language.ENGLISH

# List of language change callbacks
_language_callbacks: List[Callable[[], None]] = []

# QSettings instance (lazily initialized)
_settings: Optional[QSettings] = None


def _get_settings() -> QSettings:
    """Get the QSettings instance"""
    global _settings
    if _settings is None:
        _settings = QSettings(_ORG_NAME, _APP_NAME)
    return _settings


def load_language() -> Language:
    """
    Load the saved language setting from the configuration file

    Returns:
        The saved language, or the default language (English) if none was saved
    """
    global _current_language
    settings = _get_settings()
    saved_lang = settings.value(_SETTINGS_KEY_LANGUAGE, Language.ENGLISH.value)

    # Convert the saved value to a Language enum
    for lang in Language:
        if lang.value == saved_lang:
            _current_language = lang
            logger.info(f"Language setting loaded: {lang.value}")
            return lang

    # Default to English
    _current_language = Language.ENGLISH
    return Language.ENGLISH


def _save_language(lang: Language) -> None:
    """
    Save the language setting to the configuration file

    Args:
        lang: The language to save
    """
    settings = _get_settings()
    settings.setValue(_SETTINGS_KEY_LANGUAGE, lang.value)
    settings.sync()
    logger.info(f"Language setting saved: {lang.value}")


# Translation dictionary
TRANSLATIONS: Dict[str, Dict[Language, str]] = {
    # ==================== Main Window ====================
    "app.title": {
        Language.CHINESE: "NiMotion Servo Motor Control System",
        Language.ENGLISH: "NiMotion Servo Motor Control System",
    },
    "app.version": {
        Language.CHINESE: "Version",
        Language.ENGLISH: "Version",
    },

    # Menus
    "menu.file": {
        Language.CHINESE: "&File",
        Language.ENGLISH: "&File",
    },
    "menu.exit": {
        Language.CHINESE: "E&xit",
        Language.ENGLISH: "E&xit",
    },
    "menu.view": {
        Language.CHINESE: "&View",
        Language.ENGLISH: "&View",
    },
    "menu.motor_control": {
        Language.CHINESE: "&Motor Control",
        Language.ENGLISH: "&Motor Control",
    },
    "menu.modbus_debug": {
        Language.CHINESE: "Modbus &Debug",
        Language.ENGLISH: "Modbus &Debug",
    },
    "menu.register_config": {
        Language.CHINESE: "&Register Config",
        Language.ENGLISH: "&Register Config",
    },
    "menu.connect": {
        Language.CHINESE: "&Connect",
        Language.ENGLISH: "&Connect",
    },
    "menu.connect_action": {
        Language.CHINESE: "&Connect",
        Language.ENGLISH: "&Connect",
    },
    "menu.disconnect": {
        Language.CHINESE: "&Disconnect",
        Language.ENGLISH: "&Disconnect",
    },
    "menu.control": {
        Language.CHINESE: "C&ontrol",
        Language.ENGLISH: "C&ontrol",
    },
    "menu.enable": {
        Language.CHINESE: "&Enable Motor",
        Language.ENGLISH: "&Enable Motor",
    },
    "menu.disable": {
        Language.CHINESE: "&Disable Motor",
        Language.ENGLISH: "&Disable Motor",
    },
    "menu.stop": {
        Language.CHINESE: "&Stop",
        Language.ENGLISH: "&Stop",
    },
    "menu.quick_stop": {
        Language.CHINESE: "&Quick Stop",
        Language.ENGLISH: "&Quick Stop",
    },
    "menu.home": {
        Language.CHINESE: "&Home",
        Language.ENGLISH: "&Home",
    },
    "menu.help": {
        Language.CHINESE: "&Help",
        Language.ENGLISH: "&Help",
    },
    "menu.about": {
        Language.CHINESE: "&About",
        Language.ENGLISH: "&About",
    },
    "menu.language": {
        Language.CHINESE: "&Language",
        Language.ENGLISH: "&Language",
    },
    "menu.chinese": {
        Language.CHINESE: "&Chinese",
        Language.ENGLISH: "&Chinese",
    },
    "menu.english": {
        Language.CHINESE: "&English",
        Language.ENGLISH: "&English",
    },

    # Status bar
    "status.ready": {
        Language.CHINESE: "Ready",
        Language.ENGLISH: "Ready",
    },
    "status.connected": {
        Language.CHINESE: "Connected",
        Language.ENGLISH: "Connected",
    },
    "status.disconnected": {
        Language.CHINESE: "Disconnected",
        Language.ENGLISH: "Disconnected",
    },
    "status.view_motor": {
        Language.CHINESE: "Motor Control View",
        Language.ENGLISH: "Motor Control View",
    },
    "status.view_modbus": {
        Language.CHINESE: "Modbus Debug View",
        Language.ENGLISH: "Modbus Debug View",
    },
    "status.view_register": {
        Language.CHINESE: "Register Config View",
        Language.ENGLISH: "Register Config View",
    },

    # About dialog
    "about.title": {
        Language.CHINESE: "About",
        Language.ENGLISH: "About",
    },
    "about.content": {
        Language.CHINESE: (
            "<h3>NiMotion Servo Motor Control System</h3>"
            "<p>Version: 0.1.0</p>"
            "<p>Based on PyQt5 and Modbus RTU Protocol</p>"
            "<p>Supports XYG321-A 3-Axis Platform</p>"
        ),
        Language.ENGLISH: (
            "<h3>NiMotion Servo Motor Control System</h3>"
            "<p>Version: 0.1.0</p>"
            "<p>Based on PyQt5 and Modbus RTU Protocol</p>"
            "<p>Supports XYG321-A 3-Axis Platform</p>"
        ),
    },

    # ==================== Connection Panel ====================
    "connection.title": {
        Language.CHINESE: "Connection Settings",
        Language.ENGLISH: "Connection Settings",
    },
    "connection.port": {
        Language.CHINESE: "Port:",
        Language.ENGLISH: "Port:",
    },
    "connection.baudrate": {
        Language.CHINESE: "Baud Rate:",
        Language.ENGLISH: "Baud Rate:",
    },
    "connection.status": {
        Language.CHINESE: "Status:",
        Language.ENGLISH: "Status:",
    },
    "connection.refresh": {
        Language.CHINESE: "Refresh",
        Language.ENGLISH: "Refresh",
    },
    "connection.connect": {
        Language.CHINESE: "Connect",
        Language.ENGLISH: "Connect",
    },
    "connection.disconnect": {
        Language.CHINESE: "Disconnect",
        Language.ENGLISH: "Disconnect",
    },
    "connection.connected": {
        Language.CHINESE: "Connected",
        Language.ENGLISH: "Connected",
    },
    "connection.not_connected": {
        Language.CHINESE: "Not Connected",
        Language.ENGLISH: "Not Connected",
    },
    "connection.no_port": {
        Language.CHINESE: "No Port Detected",
        Language.ENGLISH: "No Port Detected",
    },
    "connection.select_port": {
        Language.CHINESE: "Please select a valid port",
        Language.ENGLISH: "Please select a valid port",
    },
    "connection.failed": {
        Language.CHINESE: "Connection Failed",
        Language.ENGLISH: "Connection Failed",
    },
    "connection.failed_msg": {
        Language.CHINESE: "Failed to connect to port:",
        Language.ENGLISH: "Failed to connect to port:",
    },
    "connection.disconnect_failed": {
        Language.CHINESE: "Disconnect Failed",
        Language.ENGLISH: "Disconnect Failed",
    },
    "connection.disconnect_error": {
        Language.CHINESE: "Error disconnecting:",
        Language.ENGLISH: "Error disconnecting:",
    },

    # ==================== Axis Selection Panel ====================
    "axis.title": {
        Language.CHINESE: "Axis Selection",
        Language.ENGLISH: "Axis Selection",
    },
    "axis.z4": {
        Language.CHINESE: "Z4 Axis",
        Language.ENGLISH: "Z4 Axis",
    },
    "axis.y2": {
        Language.CHINESE: "Y2 Axis",
        Language.ENGLISH: "Y2 Axis",
    },
    "axis.z3": {
        Language.CHINESE: "Z3 Axis",
        Language.ENGLISH: "Z3 Axis",
    },
    "axis.model": {
        Language.CHINESE: "Model",
        Language.ENGLISH: "Model",
    },
    "axis.power": {
        Language.CHINESE: "Power",
        Language.ENGLISH: "Power",
    },
    "axis.stroke": {
        Language.CHINESE: "Stroke",
        Language.ENGLISH: "Stroke",
    },
    "axis.slave": {
        Language.CHINESE: "Slave",
        Language.ENGLISH: "Slave",
    },
    "axis.max_speed": {
        Language.CHINESE: "Max Speed",
        Language.ENGLISH: "Max Speed",
    },
    "axis.with_brake": {
        Language.CHINESE: "With Brake",
        Language.ENGLISH: "With Brake",
    },
    "axis.switch_failed_title": {
        Language.CHINESE: "Axis Switch Failed",
        Language.ENGLISH: "Axis Switch Failed",
    },
    "axis.switch_failed_message": {
        Language.CHINESE: "Cannot switch to axis {axis}: Motor not responding\nSlave ID: {slave_id}\n\nPlease check:\n• Motor power supply\n• Slave address configuration\n• RS-485 connection",
        Language.ENGLISH: "Cannot switch to axis {axis}: Motor not responding\nSlave ID: {slave_id}\n\nPlease check:\n• Motor power supply\n• Slave address configuration\n• RS-485 connection",
    },

    # ==================== Status Panel ====================
    "status_panel.title": {
        Language.CHINESE: "Status Monitor",
        Language.ENGLISH: "Status Monitor",
    },
    "status_panel.position": {
        Language.CHINESE: "Position:",
        Language.ENGLISH: "Position:",
    },
    "status_panel.velocity": {
        Language.CHINESE: "Velocity:",
        Language.ENGLISH: "Velocity:",
    },
    "status_panel.torque": {
        Language.CHINESE: "Torque:",
        Language.ENGLISH: "Torque:",
    },
    "status_panel.drive_state": {
        Language.CHINESE: "Drive State:",
        Language.ENGLISH: "Drive State:",
    },
    "status_panel.op_mode": {
        Language.CHINESE: "Op Mode:",
        Language.ENGLISH: "Op Mode:",
    },
    "status_panel.error_code": {
        Language.CHINESE: "Error Code:",
        Language.ENGLISH: "Error Code:",
    },
    "status_panel.status_word": {
        Language.CHINESE: "Status Word:",
        Language.ENGLISH: "Status Word:",
    },
    "status_panel.none": {
        Language.CHINESE: "None",
        Language.ENGLISH: "None",
    },
    "status_panel.unknown": {
        Language.CHINESE: "Unknown",
        Language.ENGLISH: "Unknown",
    },
    "status_panel.enabled": {
        Language.CHINESE: "Enabled",
        Language.ENGLISH: "Enabled",
    },
    "status_panel.fault": {
        Language.CHINESE: "Fault",
        Language.ENGLISH: "Fault",
    },
    "status_panel.homed": {
        Language.CHINESE: "Homed",
        Language.ENGLISH: "Homed",
    },
    "status_panel.target": {
        Language.CHINESE: "Target",
        Language.ENGLISH: "Target",
    },
    "status_panel.stroke_pos": {
        Language.CHINESE: "Stroke Position:",
        Language.ENGLISH: "Stroke Position:",
    },
    "status_panel.clear_fault": {
        Language.CHINESE: "Clear Fault",
        Language.ENGLISH: "Clear Fault",
    },
    "status_panel.clear_fault_tip": {
        Language.CHINESE: "Send fault reset command (control word bit7)",
        Language.ENGLISH: "Send fault reset command (control word bit7)",
    },
    "status_panel.clear_fault_failed": {
        Language.CHINESE: "Failed to clear fault",
        Language.ENGLISH: "Failed to clear fault",
    },
    "status_panel.not_connected": {
        Language.CHINESE: "Please connect to motor first",
        Language.ENGLISH: "Please connect to motor first",
    },

    # ==================== Motion Panel ====================
    "motion.title": {
        Language.CHINESE: "Motion Control",
        Language.ENGLISH: "Motion Control",
    },
    "motion.enable": {
        Language.CHINESE: "Enable",
        Language.ENGLISH: "Enable",
    },
    "motion.disable": {
        Language.CHINESE: "Disable",
        Language.ENGLISH: "Disable",
    },
    "motion.stop": {
        Language.CHINESE: "Stop",
        Language.ENGLISH: "Stop",
    },
    "motion.quick_stop": {
        Language.CHINESE: "E-Stop",
        Language.ENGLISH: "E-Stop",
    },
    "motion.jog": {
        Language.CHINESE: "Jog",
        Language.ENGLISH: "Jog",
    },
    "motion.position": {
        Language.CHINESE: "Position",
        Language.ENGLISH: "Position",
    },
    "motion.home": {
        Language.CHINESE: "Home",
        Language.ENGLISH: "Home",
    },
    "motion.jog_speed": {
        Language.CHINESE: "Jog Speed:",
        Language.ENGLISH: "Jog Speed:",
    },
    "motion.negative": {
        Language.CHINESE: "◀ Negative",
        Language.ENGLISH: "◀ Negative",
    },
    "motion.positive": {
        Language.CHINESE: "Positive ▶",
        Language.ENGLISH: "Positive ▶",
    },
    "motion.step": {
        Language.CHINESE: "Step:",
        Language.ENGLISH: "Step:",
    },
    "motion.target_pos": {
        Language.CHINESE: "Target Position:",
        Language.ENGLISH: "Target Position:",
    },
    "motion.move_speed": {
        Language.CHINESE: "Move Speed:",
        Language.ENGLISH: "Move Speed:",
    },
    "motion.move_abs": {
        Language.CHINESE: "Move Absolute",
        Language.ENGLISH: "Move Absolute",
    },
    "motion.move_rel": {
        Language.CHINESE: "Move Relative",
        Language.ENGLISH: "Move Relative",
    },
    "motion.quick_pos": {
        Language.CHINESE: "Quick Position:",
        Language.ENGLISH: "Quick Position:",
    },
    "motion.min": {
        Language.CHINESE: "Min",
        Language.ENGLISH: "Min",
    },
    "motion.mid": {
        Language.CHINESE: "Mid",
        Language.ENGLISH: "Mid",
    },
    "motion.max": {
        Language.CHINESE: "Max",
        Language.ENGLISH: "Max",
    },
    "motion.start_home": {
        Language.CHINESE: "Start Homing",
        Language.ENGLISH: "Start Homing",
    },
    "motion.set_home": {
        Language.CHINESE: "Set Current Position as Home",
        Language.ENGLISH: "Set Current Position as Home",
    },
    "motion.fault_reset": {
        Language.CHINESE: "Fault Reset",
        Language.ENGLISH: "Fault Reset",
    },
    "motion.confirm_home": {
        Language.CHINESE: "Are you sure you want to perform homing?",
        Language.ENGLISH: "Are you sure you want to perform homing?",
    },
    "motion.home_set": {
        Language.CHINESE: "Current position set as home",
        Language.ENGLISH: "Current position set as home",
    },
    "motion.fault_cleared": {
        Language.CHINESE: "Fault cleared",
        Language.ENGLISH: "Fault cleared",
    },
    "motion.busy": {
        Language.CHINESE: "Previous motion operation not completed",
        Language.ENGLISH: "Previous motion operation not completed",
    },
    "motion.failed": {
        Language.CHINESE: "Motion Failed",
        Language.ENGLISH: "Motion Failed",
    },
    "motion.step_failed": {
        Language.CHINESE: "Step move failed",
        Language.ENGLISH: "Step move failed",
    },
    "motion.home_confirm": {
        Language.CHINESE: "Are you sure you want to perform homing?",
        Language.ENGLISH: "Are you sure you want to perform homing?",
    },
    "motion.set_home_success": {
        Language.CHINESE: "Current position set as home",
        Language.ENGLISH: "Current position set as home",
    },
    "motion.set_home_failed": {
        Language.CHINESE: "Failed to set home position",
        Language.ENGLISH: "Failed to set home position",
    },
    "motion.fault_reset_success": {
        Language.CHINESE: "Fault has been reset",
        Language.ENGLISH: "Fault has been reset",
    },
    "motion.fault_reset_failed": {
        Language.CHINESE: "Fault reset failed",
        Language.ENGLISH: "Fault reset failed",
    },
    "motion.enable_failed": {
        Language.CHINESE: "Enable failed",
        Language.ENGLISH: "Enable failed",
    },
    "motion.disable_failed": {
        Language.CHINESE: "Disable failed",
        Language.ENGLISH: "Disable failed",
    },
    "motion.operation_in_progress": {
        Language.CHINESE: "Previous motion operation not completed",
        Language.ENGLISH: "Previous motion operation not completed",
    },
    "motion.motion_failed": {
        Language.CHINESE: "Motion Failed",
        Language.ENGLISH: "Motion Failed",
    },

    # ==================== Parameter Panel ====================
    "param.title": {
        Language.CHINESE: "Motion Parameters",
        Language.ENGLISH: "Motion Parameters",
    },
    "param.velocity": {
        Language.CHINESE: "Default Velocity:",
        Language.ENGLISH: "Default Velocity:",
    },
    "param.acceleration": {
        Language.CHINESE: "Acceleration:",
        Language.ENGLISH: "Acceleration:",
    },
    "param.deceleration": {
        Language.CHINESE: "Deceleration:",
        Language.ENGLISH: "Deceleration:",
    },
    "param.apply": {
        Language.CHINESE: "Apply Parameters",
        Language.ENGLISH: "Apply Parameters",
    },
    "param.read": {
        Language.CHINESE: "Read Current",
        Language.ENGLISH: "Read Current",
    },
    "param.load_default": {
        Language.CHINESE: "Load Defaults",
        Language.ENGLISH: "Load Defaults",
    },
    "param.connect_first": {
        Language.CHINESE: "Please connect to servo system first",
        Language.ENGLISH: "Please connect to servo system first",
    },
    "param.applied": {
        Language.CHINESE: "Parameters applied",
        Language.ENGLISH: "Parameters applied",
    },
    "param.apply_failed": {
        Language.CHINESE: "Failed to apply parameters",
        Language.ENGLISH: "Failed to apply parameters",
    },
    "param.read_success": {
        Language.CHINESE: "Current parameters read",
        Language.ENGLISH: "Current parameters read",
    },
    "param.read_failed": {
        Language.CHINESE: "Failed to read parameters",
        Language.ENGLISH: "Failed to read parameters",
    },
    "param.read_success_detail": {
        Language.CHINESE: "Current parameters read:\nVelocity: {vel:.1f} mm/s\nAcceleration: {accel:.1f} mm/s²\nDeceleration: {decel:.1f} mm/s²",
        Language.ENGLISH: "Current parameters read:\nVelocity: {vel:.1f} mm/s\nAcceleration: {accel:.1f} mm/s²\nDeceleration: {decel:.1f} mm/s²",
    },

    # ==================== Modbus Debug Panel ====================
    "modbus.title": {
        Language.CHINESE: "Modbus Debug",
        Language.ENGLISH: "Modbus Debug",
    },
    "modbus.quick_access": {
        Language.CHINESE: "Quick Access",
        Language.ENGLISH: "Quick Access",
    },
    "modbus.slave": {
        Language.CHINESE: "Slave:",
        Language.ENGLISH: "Slave:",
    },
    "modbus.address": {
        Language.CHINESE: "Address:",
        Language.ENGLISH: "Address:",
    },
    "modbus.count": {
        Language.CHINESE: "Count:",
        Language.ENGLISH: "Count:",
    },
    "modbus.read": {
        Language.CHINESE: "Read",
        Language.ENGLISH: "Read",
    },
    "modbus.manual_send": {
        Language.CHINESE: "Manual Send",
        Language.ENGLISH: "Manual Send",
    },
    "modbus.function_code": {
        Language.CHINESE: "Function Code:",
        Language.ENGLISH: "Function Code:",
    },
    "modbus.start_addr": {
        Language.CHINESE: "Start Address:",
        Language.ENGLISH: "Start Address:",
    },
    "modbus.data": {
        Language.CHINESE: "Data:",
        Language.ENGLISH: "Data:",
    },
    "modbus.frame_preview": {
        Language.CHINESE: "Frame Preview:",
        Language.ENGLISH: "Frame Preview:",
    },
    "modbus.send": {
        Language.CHINESE: "Send",
        Language.ENGLISH: "Send",
    },
    "modbus.comm_log": {
        Language.CHINESE: "Communication Log",
        Language.ENGLISH: "Communication Log",
    },
    "modbus.clear": {
        Language.CHINESE: "Clear",
        Language.ENGLISH: "Clear",
    },
    "modbus.export": {
        Language.CHINESE: "Export",
        Language.ENGLISH: "Export",
    },
    "modbus.export_title": {
        Language.CHINESE: "Export Log",
        Language.ENGLISH: "Export Log",
    },
    "modbus.exported": {
        Language.CHINESE: "Log exported to:",
        Language.ENGLISH: "Log exported to:",
    },
    "modbus.export_failed": {
        Language.CHINESE: "Export failed:",
        Language.ENGLISH: "Export failed:",
    },
    "modbus.reset_stats": {
        Language.CHINESE: "Reset Stats",
        Language.ENGLISH: "Reset Stats",
    },
    "modbus.stats": {
        Language.CHINESE: "TX: {tx}  RX: {rx}  Errors: {err}  Success: {rate}",
        Language.ENGLISH: "TX: {tx}  RX: {rx}  Errors: {err}  Success: {rate}",
    },
    "modbus.not_connected": {
        Language.CHINESE: "Not connected to device",
        Language.ENGLISH: "Not connected to device",
    },
    "modbus.read_holding": {
        Language.CHINESE: "Read Holding Registers",
        Language.ENGLISH: "Read Holding Registers",
    },
    "modbus.read_input": {
        Language.CHINESE: "Read Input Registers",
        Language.ENGLISH: "Read Input Registers",
    },
    "modbus.write_single": {
        Language.CHINESE: "Write Register",
        Language.ENGLISH: "Write Register",
    },
    "modbus.write_success": {
        Language.CHINESE: "Write successful",
        Language.ENGLISH: "Write successful",
    },
    "modbus.write_multi_success": {
        Language.CHINESE: "Written {count} registers successfully",
        Language.ENGLISH: "Written {count} registers successfully",
    },
    "modbus.read_failed": {
        Language.CHINESE: "Read failed:",
        Language.ENGLISH: "Read failed:",
    },
    "modbus.write_failed": {
        Language.CHINESE: "Write failed:",
        Language.ENGLISH: "Write failed:",
    },
    "modbus.send_failed": {
        Language.CHINESE: "Send failed:",
        Language.ENGLISH: "Send failed:",
    },
    "modbus.addr_empty": {
        Language.CHINESE: "Address cannot be empty",
        Language.ENGLISH: "Address cannot be empty",
    },
    "modbus.data_empty": {
        Language.CHINESE: "Data cannot be empty",
        Language.ENGLISH: "Data cannot be empty",
    },
    "modbus.success": {
        Language.CHINESE: "Success",
        Language.ENGLISH: "Success",
    },
    "modbus.rx_data": {
        Language.CHINESE: "Data:",
        Language.ENGLISH: "Data:",
    },
    "modbus.brake_control": {
        Language.CHINESE: "Brake:",
        Language.ENGLISH: "Brake:",
    },
    "modbus.brake_toggle": {
        Language.CHINESE: "Toggle Brake",
        Language.ENGLISH: "Toggle Brake",
    },

    # Register names
    "reg.status_word": {
        Language.CHINESE: "Status",
        Language.ENGLISH: "Status",
    },
    "reg.control_word": {
        Language.CHINESE: "Control",
        Language.ENGLISH: "Control",
    },
    "reg.position": {
        Language.CHINESE: "Position",
        Language.ENGLISH: "Position",
    },
    "reg.velocity": {
        Language.CHINESE: "Velocity",
        Language.ENGLISH: "Velocity",
    },
    "reg.error_code": {
        Language.CHINESE: "Error",
        Language.ENGLISH: "Error",
    },
    "reg.mode": {
        Language.CHINESE: "Mode",
        Language.ENGLISH: "Mode",
    },

    # Function codes
    "fc.read_holding": {
        Language.CHINESE: "0x03 Read Holding Registers",
        Language.ENGLISH: "0x03 Read Holding Registers",
    },
    "fc.read_input": {
        Language.CHINESE: "0x04 Read Input Registers",
        Language.ENGLISH: "0x04 Read Input Registers",
    },
    "fc.write_single": {
        Language.CHINESE: "0x06 Write Single Register",
        Language.ENGLISH: "0x06 Write Single Register",
    },
    "fc.write_multi": {
        Language.CHINESE: "0x10 Write Multiple Registers",
        Language.ENGLISH: "0x10 Write Multiple Registers",
    },

    # ==================== Common ====================
    "common.confirm": {
        Language.CHINESE: "Confirm",
        Language.ENGLISH: "Confirm",
    },
    "common.warning": {
        Language.CHINESE: "Warning",
        Language.ENGLISH: "Warning",
    },
    "common.error": {
        Language.CHINESE: "Error",
        Language.ENGLISH: "Error",
    },
    "common.success": {
        Language.CHINESE: "Success",
        Language.ENGLISH: "Success",
    },
    "common.yes": {
        Language.CHINESE: "Yes",
        Language.ENGLISH: "Yes",
    },
    "common.no": {
        Language.CHINESE: "No",
        Language.ENGLISH: "No",
    },
    "common.ok": {
        Language.CHINESE: "OK",
        Language.ENGLISH: "OK",
    },
    "common.cancel": {
        Language.CHINESE: "Cancel",
        Language.ENGLISH: "Cancel",
    },
    "common.switch_to": {
        Language.CHINESE: "Switch to",
        Language.ENGLISH: "Switch to",
    },

    # ==================== Register Configuration Panel ====================
    "regconfig.title": {
        Language.CHINESE: "Register Configuration",
        Language.ENGLISH: "Register Configuration",
    },
    "regconfig.read_all": {
        Language.CHINESE: "Read All",
        Language.ENGLISH: "Read All",
    },
    "regconfig.read_category": {
        Language.CHINESE: "Read Category",
        Language.ENGLISH: "Read Category",
    },
    "regconfig.verify": {
        Language.CHINESE: "Verify Config",
        Language.ENGLISH: "Verify Config",
    },
    "regconfig.save_eeprom": {
        Language.CHINESE: "Save to EEPROM",
        Language.ENGLISH: "Save to EEPROM",
    },

    # Category labels
    "regconfig.cat.control": {
        Language.CHINESE: "Core Control",
        Language.ENGLISH: "Core Control",
    },
    "regconfig.cat.position": {
        Language.CHINESE: "Position Control",
        Language.ENGLISH: "Position Control",
    },
    "regconfig.cat.velocity": {
        Language.CHINESE: "Velocity Control",
        Language.ENGLISH: "Velocity Control",
    },
    "regconfig.cat.homing": {
        Language.CHINESE: "Homing Control",
        Language.ENGLISH: "Homing Control",
    },
    "regconfig.cat.di_config": {
        Language.CHINESE: "DI Config",
        Language.ENGLISH: "DI Config",
    },
    "regconfig.cat.encoder": {
        Language.CHINESE: "Encoder Config",
        Language.ENGLISH: "Encoder Config",
    },

    # Table columns
    "regconfig.col.name": {
        Language.CHINESE: "Name",
        Language.ENGLISH: "Name",
    },
    "regconfig.col.address": {
        Language.CHINESE: "Address",
        Language.ENGLISH: "Address",
    },
    "regconfig.col.cia402": {
        Language.CHINESE: "CiA402",
        Language.ENGLISH: "CiA402",
    },
    "regconfig.col.value": {
        Language.CHINESE: "Value",
        Language.ENGLISH: "Value",
    },
    "regconfig.col.access": {
        Language.CHINESE: "Access",
        Language.ENGLISH: "Access",
    },
    "regconfig.col.unit": {
        Language.CHINESE: "Unit",
        Language.ENGLISH: "Unit",
    },
    "regconfig.col.critical": {
        Language.CHINESE: "Critical",
        Language.ENGLISH: "Critical",
    },

    # Detail panel
    "regconfig.detail": {
        Language.CHINESE: "Details",
        Language.ENGLISH: "Details",
    },
    "regconfig.modbus_addr": {
        Language.CHINESE: "Modbus Address:",
        Language.ENGLISH: "Modbus Address:",
    },
    "regconfig.cia402_idx": {
        Language.CHINESE: "CiA402 Index:",
        Language.ENGLISH: "CiA402 Index:",
    },
    "regconfig.data_type": {
        Language.CHINESE: "Data Type:",
        Language.ENGLISH: "Data Type:",
    },
    "regconfig.default": {
        Language.CHINESE: "Default:",
        Language.ENGLISH: "Default:",
    },

    # Edit panel
    "regconfig.edit": {
        Language.CHINESE: "Edit",
        Language.ENGLISH: "Edit",
    },
    "regconfig.current_value": {
        Language.CHINESE: "Current Value:",
        Language.ENGLISH: "Current Value:",
    },
    "regconfig.new_value": {
        Language.CHINESE: "New Value:",
        Language.ENGLISH: "New Value:",
    },
    "regconfig.enter_value": {
        Language.CHINESE: "Enter value (dec/hex 0x/bin 0b)",
        Language.ENGLISH: "Enter value (dec/hex 0x/bin 0b)",
    },
    "regconfig.read": {
        Language.CHINESE: "Read",
        Language.ENGLISH: "Read",
    },
    "regconfig.write": {
        Language.CHINESE: "Write",
        Language.ENGLISH: "Write",
    },
    "regconfig.format": {
        Language.CHINESE: "Display Format:",
        Language.ENGLISH: "Display Format:",
    },
    "regconfig.format.dec": {
        Language.CHINESE: "Decimal",
        Language.ENGLISH: "Decimal",
    },
    "regconfig.format.hex": {
        Language.CHINESE: "Hexadecimal",
        Language.ENGLISH: "Hexadecimal",
    },
    "regconfig.format.bin": {
        Language.CHINESE: "Binary",
        Language.ENGLISH: "Binary",
    },

    # Warnings and messages
    "regconfig.critical_warning": {
        Language.CHINESE: "⚠ Critical register! Modification may affect motor operation. External software may modify this value.",
        Language.ENGLISH: "⚠ Critical register! Modification may affect motor operation. External software may modify this value.",
    },
    "regconfig.connect_first": {
        Language.CHINESE: "Please connect to servo system first",
        Language.ENGLISH: "Please connect to servo system first",
    },
    "regconfig.read_all_success": {
        Language.CHINESE: "All registers read successfully",
        Language.ENGLISH: "All registers read successfully",
    },
    "regconfig.read_category_success": {
        Language.CHINESE: "Category registers read successfully",
        Language.ENGLISH: "Category registers read successfully",
    },
    "regconfig.read_failed": {
        Language.CHINESE: "Read failed",
        Language.ENGLISH: "Read failed",
    },
    "regconfig.write_success": {
        Language.CHINESE: "Write successful",
        Language.ENGLISH: "Write successful",
    },
    "regconfig.write_failed": {
        Language.CHINESE: "Write failed",
        Language.ENGLISH: "Write failed",
    },
    "regconfig.write_mismatch": {
        Language.CHINESE: "Write verification mismatch: expected {expected}, actual {actual}",
        Language.ENGLISH: "Write verification mismatch: expected {expected}, actual {actual}",
    },
    "regconfig.invalid_value": {
        Language.CHINESE: "Invalid value format",
        Language.ENGLISH: "Invalid value format",
    },
    "regconfig.confirm_write": {
        Language.CHINESE: "Are you sure you want to write {name} = {value}?",
        Language.ENGLISH: "Are you sure you want to write {name} = {value}?",
    },

    # Verification-related
    "regconfig.verify_issues": {
        Language.CHINESE: "Configuration issues found:",
        Language.ENGLISH: "Configuration issues found:",
    },
    "regconfig.verify_result": {
        Language.CHINESE: "Verification Result",
        Language.ENGLISH: "Verification Result",
    },
    "regconfig.verify_ok": {
        Language.CHINESE: "All critical registers are correctly configured",
        Language.ENGLISH: "All critical registers are correctly configured",
    },
    "regconfig.verify_failed": {
        Language.CHINESE: "Verification failed",
        Language.ENGLISH: "Verification failed",
    },
    "regconfig.expected": {
        Language.CHINESE: "expected",
        Language.ENGLISH: "expected",
    },
    "regconfig.actual": {
        Language.CHINESE: "actual",
        Language.ENGLISH: "actual",
    },

    # EEPROM-related
    "regconfig.confirm_save_eeprom": {
        Language.CHINESE: "Are you sure you want to save current parameters to driver EEPROM?\n\nSettings will persist after power cycle.",
        Language.ENGLISH: "Are you sure you want to save current parameters to driver EEPROM?\n\nSettings will persist after power cycle.",
    },
    "regconfig.save_eeprom_success": {
        Language.CHINESE: "Parameters saved to EEPROM",
        Language.ENGLISH: "Parameters saved to EEPROM",
    },
    "regconfig.save_eeprom_failed": {
        Language.CHINESE: "Failed to save to EEPROM",
        Language.ENGLISH: "Failed to save to EEPROM",
    },

    # Arbitrary register read/write
    "regconfig.arbitrary.title": {
        Language.CHINESE: "Arbitrary Register Access",
        Language.ENGLISH: "Arbitrary Register Access",
    },
    "regconfig.arbitrary.address": {
        Language.CHINESE: "Address:",
        Language.ENGLISH: "Address:",
    },
    "regconfig.arbitrary.type": {
        Language.CHINESE: "Type:",
        Language.ENGLISH: "Type:",
    },
    "regconfig.arbitrary.read": {
        Language.CHINESE: "Read",
        Language.ENGLISH: "Read",
    },
    "regconfig.arbitrary.value": {
        Language.CHINESE: "Value:",
        Language.ENGLISH: "Value:",
    },
    "regconfig.arbitrary.value_hint": {
        Language.CHINESE: "Decimal or 0x hex",
        Language.ENGLISH: "Decimal or 0x hex",
    },
    "regconfig.arbitrary.write": {
        Language.CHINESE: "Write",
        Language.ENGLISH: "Write",
    },
    "regconfig.arbitrary.enter_addr": {
        Language.CHINESE: "Please enter register address",
        Language.ENGLISH: "Please enter register address",
    },
    "regconfig.arbitrary.invalid_addr": {
        Language.CHINESE: "Invalid address format",
        Language.ENGLISH: "Invalid address format",
    },
    "regconfig.arbitrary.confirm_write": {
        Language.CHINESE: "Confirm write register {address} = {value}?",
        Language.ENGLISH: "Confirm write register {address} = {value}?",
    },
}


def get_language() -> Language:
    """Get the current language"""
    return _current_language


def set_language(lang: Language, save: bool = True) -> None:
    """
    Set the current language

    Args:
        lang: Target language
        save: Whether to save to the configuration file (default True)
    """
    global _current_language
    if _current_language != lang:
        _current_language = lang

        # Save to the configuration file
        if save:
            _save_language(lang)

        # Notify all registered callbacks
        for callback in _language_callbacks:
            try:
                callback()
            except Exception:
                pass


def register_language_callback(callback: Callable[[], None]) -> None:
    """
    Register a language change callback

    Args:
        callback: Function to call when the language changes
    """
    if callback not in _language_callbacks:
        _language_callbacks.append(callback)


def unregister_language_callback(callback: Callable[[], None]) -> None:
    """
    Unregister a language change callback

    Args:
        callback: The callback function to unregister
    """
    if callback in _language_callbacks:
        _language_callbacks.remove(callback)


def tr(key: str, **kwargs) -> str:
    """
    Translation function

    Args:
        key: Translation key
        **kwargs: Formatting parameters

    Returns:
        The translated text
    """
    if key in TRANSLATIONS:
        text = TRANSLATIONS[key].get(_current_language, key)
        if kwargs:
            try:
                text = text.format(**kwargs)
            except KeyError:
                pass
        return text
    return key


# Convenience functions
def is_chinese() -> bool:
    """Whether the language is Chinese"""
    return _current_language == Language.CHINESE


def is_english() -> bool:
    """Whether the language is English"""
    return _current_language == Language.ENGLISH
