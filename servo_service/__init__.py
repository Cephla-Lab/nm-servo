"""
NiMotion servo motor control service

Provides complete servo motor control functionality, including:
- Serial communication
- Modbus RTU protocol
- CiA402 state machine
- Multi-axis control

Usage example:
    from servo_service import ServoService, AxisName

    # Create the service and connect
    service = ServoService(port="/dev/ttyUSB0")
    service.connect()

    # Select an axis
    service.current_axis = AxisName.Z4

    # Enable the motor
    service.enable()

    # Move to a target position
    service.move_to(50.0)  # move to 50mm

    # Disconnect
    service.disconnect()
"""

from .errors import ConnectError, ServoError, ServoValueError
from .high_level_api import AxisConfig, AxisName, AxisStatus, ServoService, get_axis_config
from .modbus_rtu import ModbusClient, ModbusError
from .motor_control import (
    DriveState,
    HomingMethod,
    HomingState,
    MotionState,
    Motor,
    MotorError,
    MotorStatus,
    OperationMode,
)
from .serial_comm import PortInfo, PortScanner, SerialCommError, SerialPort
from .timing import Timing

# The one place the version is written: pyproject.toml and servo_gui read it
__version__ = "0.3.0"

__all__ = [
    # Version
    "__version__",
    # Errors: everything the library raises on purpose is a ServoError
    "ServoError",
    "ServoValueError",
    "ConnectError",
    # High-level API
    "ServoService",
    "AxisStatus",
    "AxisConfig",
    "AxisName",
    "Timing",
    "get_axis_config",
    # Motor control
    "Motor",
    "MotorStatus",
    "MotorError",
    "DriveState",
    "OperationMode",
    "HomingMethod",
    "MotionState",
    "HomingState",
    # Modbus
    "ModbusClient",
    "ModbusError",
    # Serial communication
    "SerialPort",
    "PortScanner",
    "PortInfo",
    "SerialCommError",
]
