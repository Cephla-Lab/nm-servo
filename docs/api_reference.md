# API Reference

## Document Information

| Item | Content |
|------|------|
| Project Name | NiMotion Servo Motor Control System |
| Document Version | 1.0 |
| Creation Date | 2026-01-09 |

---

## Table of Contents

1. [Overview](#1-overview)
2. [ServoService Service Class](#2-servoservice-service-class)
3. [Motor Control Class](#3-motor-control-class)
4. [Axis Configuration](#4-axis-configuration)
5. [Data Types](#5-data-types)
6. [Exception Types](#6-exception-types)
7. [Modbus Low-Level API](#7-modbus-low-level-api)
8. [Usage Examples](#8-usage-examples)

---

## 1. Overview

### 1.1 Module Structure

```
servo_service/
├── __init__.py              # Exports the main classes
├── service.py               # ServoService class
├── serial_comm/             # Serial communication (Layer 1)
├── modbus_rtu/              # Modbus protocol (Layer 2)
├── motor_control/           # Motor control (Layer 3)
└── high_level_api/          # High-level API (Layer 4)
    ├── motor.py             # Motor class
    ├── axis_config.py       # Axis configuration
    └── types.py             # Data types
```

### 1.2 Quick Start

```python
from servo_service import ServoService, Axis

# Create service and connect
service = ServoService()
service.connect('/dev/ttyUSB0', baudrate=115200)

# Get the Z-axis motor (default)
motor = service.get_motor_by_axis(Axis.Z)

# Enable the motor
motor.enable()

# Position motion
motor.set_position_mode()
motor.move_absolute(position=50.0, velocity=100.0)
motor.wait_for_position_reached(timeout=10.0)

# Disconnect
motor.disable()
service.disconnect()
```

### 1.3 Imports

```python
# Main classes
from servo_service import ServoService, Motor

# Enum types
from servo_service import Axis, OperationMode, HomingMethod

# Data types
from servo_service import MotorStatus, AxisConfig, FaultInfo

# Exception types
from servo_service import (
    ServoMotorError,
    CommunicationError,
    ModbusTimeoutError,
    MotorFaultError
)

# Axis configuration
from servo_service import AXIS_CONFIGS
```

---

## 2. ServoService Service Class

### 2.1 Class Definition

```python
class ServoService:
    """
    Servo motor service class

    Provides a unified service interface that encapsulates the low-level
    communication and control functions.
    Supports multi-axis control (X/Y/Z); controls the Z axis by default.

    Attributes:
        is_connected (bool): Connection status

    Example:
        >>> service = ServoService()
        >>> service.connect('/dev/ttyUSB0')
        >>> motor = service.get_motor_by_axis(Axis.Z)
        >>> motor.enable()
        >>> service.disconnect()
    """
```

### 2.2 Connection Management

#### connect

```python
def connect(
    self,
    port: str,
    baudrate: int = 115200,
    timeout: float = 0.1
) -> bool:
    """
    Connect to the serial port device

    Args:
        port: Serial port name
            - Linux: '/dev/ttyUSB0', '/dev/ttyACM0'
            - Windows: 'COM3', 'COM4'
            - macOS: '/dev/tty.usbserial-xxx'
        baudrate: Baud rate, default 115200
            Supported: 9600, 19200, 38400, 57600, 115200, 256000, 500000, 1000000
        timeout: Communication timeout (seconds), default 0.1

    Returns:
        Returns True on successful connection

    Raises:
        SerialPortError: Failed to open the serial port
        ValueError: Invalid parameter

    Example:
        >>> service.connect('/dev/ttyUSB0', baudrate=115200)
        True
    """
```

#### disconnect

```python
def disconnect(self) -> None:
    """
    Disconnect

    Closes the serial port and releases resources. It is recommended to
    disable all motors before calling this.

    Example:
        >>> motor.disable()
        >>> service.disconnect()
    """
```

#### is_connected

```python
@property
def is_connected(self) -> bool:
    """
    Get the connection status

    Returns:
        Returns True if connected, otherwise False
    """
```

#### scan_ports

```python
@staticmethod
def scan_ports() -> List[PortInfo]:
    """
    Scan for available serial ports

    Returns:
        List of available serial port information

    Example:
        >>> ports = ServoService.scan_ports()
        >>> for port in ports:
        ...     print(f"{port.device}: {port.description}")
        /dev/ttyUSB0: USB Serial Port
    """
```

### 2.3 Motor Retrieval

#### get_motor_by_axis

```python
def get_motor_by_axis(self, axis: Axis = Axis.Z) -> Motor:
    """
    Get a motor instance by axis

    Args:
        axis: Axis type, default Z axis
            - Axis.X: X axis (slave 1, 200W, 1000mm/s)
            - Axis.Y: Y axis (slave 2, 100W, 500mm/s)
            - Axis.Z: Z axis (slave 3, 100W + brake, 500mm/s)

    Returns:
        Motor instance

    Raises:
        ConnectionError: Not connected

    Example:
        >>> motor_z = service.get_motor_by_axis(Axis.Z)
        >>> motor_x = service.get_motor_by_axis(Axis.X)
    """
```

#### get_motor

```python
def get_motor(self, slave_id: int) -> Motor:
    """
    Get a motor instance by slave address

    Args:
        slave_id: Slave address (1-247)

    Returns:
        Motor instance

    Raises:
        ConnectionError: Not connected
        ValueError: Invalid slave address

    Example:
        >>> motor = service.get_motor(slave_id=3)
    """
```

#### get_all_motors

```python
def get_all_motors(self) -> Dict[Axis, Motor]:
    """
    Get the motor instances for all axes

    Returns:
        Dictionary mapping axes to motors

    Example:
        >>> motors = service.get_all_motors()
        >>> for axis, motor in motors.items():
        ...     print(f"{axis.value}: enabled={motor.is_enabled()}")
    """
```

### 2.4 Axis Configuration

#### get_axis_config

```python
def get_axis_config(self, axis: Axis) -> AxisConfig:
    """
    Get the axis configuration parameters

    Args:
        axis: Axis type

    Returns:
        AxisConfig configuration object

    Example:
        >>> config = service.get_axis_config(Axis.Z)
        >>> print(f"Max speed: {config.max_velocity} mm/s")
        >>> print(f"Stroke: {config.stroke_min}~{config.stroke_max} mm")
    """
```

---

## 3. Motor Control Class

### 3.1 Class Definition

```python
class Motor:
    """
    High-level motor control class

    Provides a user-friendly motor control interface that encapsulates the
    low-level Modbus communication and state machine management.

    Attributes:
        axis (Axis): The axis this motor belongs to
        slave_id (int): Slave address
        is_connected (bool): Connection status

    Example:
        >>> motor = service.get_motor_by_axis(Axis.Z)
        >>> motor.enable()
        >>> motor.set_velocity_mode()
        >>> motor.set_velocity(100)  # 100 mm/s
        >>> time.sleep(2)
        >>> motor.stop()
        >>> motor.disable()
    """
```

### 3.2 Axis Information

#### get_axis

```python
def get_axis(self) -> Axis:
    """
    Get the axis type

    Returns:
        Axis enum value

    Example:
        >>> motor.get_axis()
        <Axis.Z: 'Z'>
    """
```

#### get_axis_config

```python
def get_axis_config(self) -> AxisConfig:
    """
    Get the axis configuration parameters

    Returns:
        AxisConfig configuration object

    Example:
        >>> config = motor.get_axis_config()
        >>> print(f"Model: {config.model}")
        >>> print(f"Motor power: {config.motor_power}W")
        >>> print(f"Ball screw lead: {config.ball_screw_lead}mm")
    """
```

#### get_max_velocity

```python
def get_max_velocity(self) -> float:
    """
    Get the maximum speed

    Returns:
        Maximum speed (mm/s)

    Example:
        >>> motor.get_max_velocity()
        500.0
    """
```

#### get_stroke_range

```python
def get_stroke_range(self) -> Tuple[float, float]:
    """
    Get the stroke range

    Returns:
        Tuple (min position, max position), in mm

    Example:
        >>> min_pos, max_pos = motor.get_stroke_range()
        >>> print(f"Stroke range: {min_pos}~{max_pos} mm")
    """
```

### 3.3 Brake Control (Z Axis)

#### has_brake

```python
def has_brake(self) -> bool:
    """
    Determine whether a brake is present

    Returns:
        Returns True if a brake is present

    Note:
        Only the Z axis is equipped with a brake

    Example:
        >>> if motor.has_brake():
        ...     print("This axis is equipped with a brake")
    """
```

#### release_brake

```python
def release_brake(self) -> bool:
    """
    Release the brake

    Only valid for the Z axis. The brake is released automatically on enable.

    Returns:
        Returns True on success

    Raises:
        MotorError: The axis has no brake, or release failed

    Example:
        >>> motor.release_brake()
        True
    """
```

#### engage_brake

```python
def engage_brake(self) -> bool:
    """
    Engage the brake

    Only valid for the Z axis. The brake is engaged automatically on disable.

    Returns:
        Returns True on success

    Raises:
        MotorError: The axis has no brake, or engagement failed

    Warning:
        Make sure the motor has stopped moving before engaging the brake

    Example:
        >>> motor.stop()
        >>> motor.engage_brake()
        True
    """
```

### 3.4 Enable Control

#### enable

```python
def enable(self) -> bool:
    """
    Enable the motor

    Automatically performs the CiA402 state machine transitions:
    1. If there is a fault, first attempt a fault reset
    2. If there is a brake (Z axis), first release the brake
    3. Perform the state transition to Operation Enabled

    Returns:
        Returns True on success

    Raises:
        MotorFaultError: Fault reset failed
        CommunicationError: Communication error

    Example:
        >>> if motor.enable():
        ...     print("Enable succeeded")
        ... else:
        ...     print("Enable failed")

    Warning:
        Make sure the motor and load are in a safe state before enabling
    """
```

#### disable

```python
def disable(self) -> bool:
    """
    Disable the motor

    Performs the state machine transition to the Switch On Disabled state.
    If there is a brake (Z axis), the brake is engaged automatically.

    Returns:
        Returns True on success

    Example:
        >>> motor.disable()
        True
    """
```

#### is_enabled

```python
def is_enabled(self) -> bool:
    """
    Query the enable status

    Returns:
        Returns True if enabled

    Example:
        >>> if motor.is_enabled():
        ...     motor.move_absolute(100)
    """
```

#### reset_fault

```python
def reset_fault(self) -> bool:
    """
    Reset the fault

    Sends the fault reset command (rising edge on control word Bit7).

    Returns:
        Returns True if the reset succeeds

    Note:
        Some faults (such as hardware faults) cannot be reset via software

    Example:
        >>> if motor.is_fault():
        ...     motor.reset_fault()
    """
```

#### emergency_stop

```python
def emergency_stop(self) -> bool:
    """
    Emergency stop

    Stops the motor motion immediately, entering the Quick Stop state.

    Returns:
        Returns True on success

    Warning:
        After an emergency stop, the motor must be re-enabled to resume motion

    Example:
        >>> motor.emergency_stop()
        True
    """
```

### 3.5 Motion Direction Control

#### jog_forward

```python
def jog_forward(self, velocity: float) -> bool:
    """
    Jog forward

    Moves the motor continuously in the forward direction at the specified
    speed until stop() is called.

    Args:
        velocity: Speed (mm/s), positive value
            Automatically clamped to the maximum speed range

    Returns:
        Returns True on success

    Raises:
        MotorNotEnabledError: The motor is not enabled

    Example:
        >>> motor.jog_forward(100)  # 100 mm/s forward
        >>> time.sleep(2)
        >>> motor.stop()
    """
```

#### jog_reverse

```python
def jog_reverse(self, velocity: float) -> bool:
    """
    Jog reverse

    Moves the motor continuously in the reverse direction at the specified
    speed until stop() is called.

    Args:
        velocity: Speed (mm/s), positive value
            Automatically clamped to the maximum speed range

    Returns:
        Returns True on success

    Raises:
        MotorNotEnabledError: The motor is not enabled

    Example:
        >>> motor.jog_reverse(100)  # 100 mm/s reverse
        >>> time.sleep(2)
        >>> motor.stop()
    """
```

#### stop

```python
def stop(self) -> bool:
    """
    Stop motion

    Decelerates the current motion to a stop using the configured deceleration.

    Returns:
        Returns True on success

    Example:
        >>> motor.jog_forward(100)
        >>> time.sleep(1)
        >>> motor.stop()
    """
```

#### quick_stop

```python
def quick_stop(self) -> bool:
    """
    Quick stop

    Stops immediately using the quick stop deceleration.

    Returns:
        Returns True on success

    Note:
        The motor remains enabled after a quick stop

    Example:
        >>> motor.quick_stop()
    """
```

### 3.6 Operating Modes

#### set_position_mode

```python
def set_position_mode(self) -> bool:
    """
    Set position mode

    Switches to Profile Position (PP) mode.

    Returns:
        Returns True on success

    Example:
        >>> motor.set_position_mode()
        >>> motor.move_absolute(100)
    """
```

#### set_velocity_mode

```python
def set_velocity_mode(self) -> bool:
    """
    Set velocity mode

    Switches to Profile Velocity (PV) mode.

    Returns:
        Returns True on success

    Example:
        >>> motor.set_velocity_mode()
        >>> motor.set_velocity(100)  # 100 mm/s
    """
```

#### set_torque_mode

```python
def set_torque_mode(self) -> bool:
    """
    Set torque mode

    Switches to Profile Torque (PT) mode.

    Returns:
        Returns True on success

    Example:
        >>> motor.set_torque_mode()
        >>> motor.set_torque(100)  # 10% of rated torque
    """
```

#### set_homing_mode

```python
def set_homing_mode(self) -> bool:
    """
    Set homing mode

    Switches to Homing (HM) mode.

    Returns:
        Returns True on success

    Example:
        >>> motor.set_homing_mode()
        >>> motor.start_homing(method=HomingMethod.NEGATIVE_LIMIT)
    """
```

#### get_current_mode

```python
def get_current_mode(self) -> OperationMode:
    """
    Get the current operating mode

    Returns:
        OperationMode enum value

    Example:
        >>> mode = motor.get_current_mode()
        >>> if mode == OperationMode.PROFILE_POSITION:
        ...     print("Currently in position mode")
    """
```

### 3.7 Position Control

#### move_absolute

```python
def move_absolute(
    self,
    position: float,
    velocity: float = None,
    acceleration: float = None,
    deceleration: float = None,
    wait: bool = False,
    timeout: float = 30.0
) -> bool:
    """
    Absolute position move

    Moves to the specified absolute position.

    Args:
        position: Target position (mm)
            Automatically clamped to the stroke range
        velocity: Speed (mm/s); None uses the default value
            Automatically clamped to the maximum speed range
        acceleration: Acceleration (mm/s²); None uses the default value
        deceleration: Deceleration (mm/s²); None uses the default value
        wait: Whether to wait for the motion to complete
        timeout: Wait timeout (seconds)

    Returns:
        Returns True if the command was sent successfully
        If wait=True, returns True when the motion completes

    Raises:
        MotorNotEnabledError: The motor is not enabled
        PositionOutOfRangeError: The position is outside the stroke range
        TimeoutError: Wait timed out

    Example:
        >>> # Non-blocking move
        >>> motor.move_absolute(100)
        >>> motor.wait_for_position_reached()

        >>> # Blocking move
        >>> motor.move_absolute(100, wait=True, timeout=10)
    """
```

#### move_relative

```python
def move_relative(
    self,
    distance: float,
    velocity: float = None,
    acceleration: float = None,
    deceleration: float = None,
    wait: bool = False,
    timeout: float = 30.0
) -> bool:
    """
    Relative position move

    Moves the specified distance from the current position.

    Args:
        distance: Move distance (mm)
            Positive value moves forward, negative value moves in reverse
        velocity: Speed (mm/s)
        acceleration: Acceleration (mm/s²)
        deceleration: Deceleration (mm/s²)
        wait: Whether to wait for the motion to complete
        timeout: Wait timeout (seconds)

    Returns:
        Returns True on success

    Raises:
        MotorNotEnabledError: The motor is not enabled
        PositionOutOfRangeError: The target position is outside the stroke range

    Example:
        >>> motor.move_relative(10)   # Move forward 10mm
        >>> motor.move_relative(-10)  # Move in reverse 10mm
    """
```

#### get_current_position

```python
def get_current_position(self) -> float:
    """
    Get the current position

    Returns:
        Current position (mm)

    Example:
        >>> pos = motor.get_current_position()
        >>> print(f"Current position: {pos:.2f} mm")
    """
```

#### set_position_zero

```python
def set_position_zero(self) -> bool:
    """
    Set the current position as the zero point

    Sets the current position as the coordinate origin (0).

    Returns:
        Returns True on success

    Warning:
        This operation changes the position reference; use with caution

    Example:
        >>> motor.set_position_zero()
    """
```

#### is_in_position

```python
def is_in_position(self) -> bool:
    """
    Determine whether the target position has been reached

    Checks the target reached bit (Bit10) of the status word.

    Returns:
        Returns True if reached

    Example:
        >>> motor.move_absolute(100)
        >>> while not motor.is_in_position():
        ...     time.sleep(0.1)
        >>> print("Target position reached")
    """
```

#### wait_for_position_reached

```python
def wait_for_position_reached(self, timeout: float = 30.0) -> bool:
    """
    Wait for the position to be reached

    Blocks until the motor reaches the target position.

    Args:
        timeout: Timeout (seconds)

    Returns:
        Returns True if reached, False on timeout

    Raises:
        MotorFaultError: A fault occurred during the motion

    Example:
        >>> motor.move_absolute(100)
        >>> if motor.wait_for_position_reached(timeout=10):
        ...     print("Reached")
        ... else:
        ...     print("Timed out")
    """
```

### 3.8 Speed Control

#### set_velocity

```python
def set_velocity(self, velocity: float) -> bool:
    """
    Set the target speed

    Sets the target speed in velocity mode.

    Args:
        velocity: Target speed (mm/s)
            Positive value = forward, negative value = reverse
            Automatically clamped to the maximum speed range

    Returns:
        Returns True on success

    Raises:
        MotorNotEnabledError: The motor is not enabled

    Example:
        >>> motor.set_velocity_mode()
        >>> motor.set_velocity(100)   # Forward 100 mm/s
        >>> motor.set_velocity(-100)  # Reverse 100 mm/s
        >>> motor.set_velocity(0)     # Stop
    """
```

#### set_acceleration

```python
def set_acceleration(self, acceleration: float) -> bool:
    """
    Set the acceleration

    Args:
        acceleration: Acceleration (mm/s²)

    Returns:
        Returns True on success

    Example:
        >>> motor.set_acceleration(500)
    """
```

#### set_deceleration

```python
def set_deceleration(self, deceleration: float) -> bool:
    """
    Set the deceleration

    Args:
        deceleration: Deceleration (mm/s²)

    Returns:
        Returns True on success

    Example:
        >>> motor.set_deceleration(500)
    """
```

#### get_current_velocity

```python
def get_current_velocity(self) -> float:
    """
    Get the current speed

    Returns:
        Current speed (mm/s); positive = forward, negative = reverse

    Example:
        >>> vel = motor.get_current_velocity()
        >>> print(f"Current speed: {vel:.1f} mm/s")
    """
```

### 3.9 Torque Control

#### set_torque

```python
def set_torque(self, torque: int) -> bool:
    """
    Set the target torque

    Sets the target torque in torque mode.

    Args:
        torque: Target torque (0.1% of rated torque)
            Range -1000 to 1000 (i.e. -100% to 100%)

    Returns:
        Returns True on success

    Raises:
        MotorNotEnabledError: The motor is not enabled

    Example:
        >>> motor.set_torque_mode()
        >>> motor.set_torque(100)  # 10% of rated torque
    """
```

#### set_torque_limit

```python
def set_torque_limit(self, positive: int, negative: int) -> bool:
    """
    Set the torque limits

    Args:
        positive: Forward torque limit (0.1%)
        negative: Reverse torque limit (0.1%)

    Returns:
        Returns True on success

    Example:
        >>> motor.set_torque_limit(500, 500)  # Limit to ±50%
    """
```

#### get_current_torque

```python
def get_current_torque(self) -> int:
    """
    Get the current torque

    Returns:
        Current torque (0.1% of rated torque)

    Example:
        >>> torque = motor.get_current_torque()
        >>> print(f"Current torque: {torque/10:.1f}%")
    """
```

### 3.10 Homing Control

#### start_homing

```python
def start_homing(self, method: HomingMethod = HomingMethod.NEGATIVE_LIMIT) -> bool:
    """
    Start homing

    Starts the homing operation.

    Args:
        method: Homing method
            - HomingMethod.NEGATIVE_LIMIT (17): Negative limit switch
            - HomingMethod.POSITIVE_LIMIT (18): Positive limit switch
            - HomingMethod.NEGATIVE_LIMIT_INDEX (19): Negative limit + Index
            - HomingMethod.POSITIVE_LIMIT_INDEX (20): Positive limit + Index
            - HomingMethod.CURRENT_POSITION (35): Current position
            - HomingMethod.STALL (37): Stall (blocking) homing

    Returns:
        Returns True if started successfully

    Raises:
        MotorNotEnabledError: The motor is not enabled

    Example:
        >>> motor.set_homing_mode()
        >>> motor.start_homing(HomingMethod.NEGATIVE_LIMIT)
        >>> motor.wait_for_homing_done(timeout=60)
    """
```

#### set_homing_velocity

```python
def set_homing_velocity(self, high_speed: float, low_speed: float) -> bool:
    """
    Set the homing speeds

    Args:
        high_speed: High speed to search for the switch (mm/s)
        low_speed: Low speed to search for the home point (mm/s)

    Returns:
        Returns True on success

    Example:
        >>> motor.set_homing_velocity(high_speed=50, low_speed=10)
    """
```

#### set_homing_acceleration

```python
def set_homing_acceleration(self, acceleration: float) -> bool:
    """
    Set the homing acceleration

    Args:
        acceleration: Acceleration (mm/s²)

    Returns:
        Returns True on success
    """
```

#### set_home_offset

```python
def set_home_offset(self, offset: float) -> bool:
    """
    Set the home offset

    The position offset applied after homing completes.

    Args:
        offset: Offset (mm)

    Returns:
        Returns True on success
    """
```

#### is_homing_completed

```python
def is_homing_completed(self) -> bool:
    """
    Determine whether homing has completed

    Returns:
        Returns True if completed

    Example:
        >>> if motor.is_homing_completed():
        ...     print("Homing completed")
    """
```

#### wait_for_homing_done

```python
def wait_for_homing_done(self, timeout: float = 60.0) -> bool:
    """
    Wait for homing to complete

    Args:
        timeout: Timeout (seconds)

    Returns:
        Returns True if completed, False on timeout

    Raises:
        HomingError: An error occurred during homing

    Example:
        >>> motor.start_homing()
        >>> if motor.wait_for_homing_done(timeout=60):
        ...     print("Homing succeeded")
    """
```

### 3.11 Limit Switch Configuration

#### set_positive_limit_switch

```python
def set_positive_limit_switch(
    self,
    di_number: int,
    logic: int = 0
) -> bool:
    """
    Set the positive limit switch

    Args:
        di_number: DI port number (1-3)
        logic: Logic
            - 0: Normally closed (active low)
            - 1: Normally open (active high)

    Returns:
        Returns True on success

    Example:
        >>> motor.set_positive_limit_switch(di_number=1, logic=0)
    """
```

#### set_negative_limit_switch

```python
def set_negative_limit_switch(
    self,
    di_number: int,
    logic: int = 0
) -> bool:
    """
    Set the negative limit switch

    Args:
        di_number: DI port number (1-3)
        logic: Logic (0=normally closed, 1=normally open)

    Returns:
        Returns True on success
    """
```

#### set_home_switch

```python
def set_home_switch(
    self,
    di_number: int,
    logic: int = 0
) -> bool:
    """
    Set the home switch

    Args:
        di_number: DI port number (1-3)
        logic: Logic (0=normally closed, 1=normally open)

    Returns:
        Returns True on success
    """
```

#### enable_software_limit

```python
def enable_software_limit(self, min_pos: float, max_pos: float) -> bool:
    """
    Enable the software limits

    Args:
        min_pos: Minimum position limit (mm)
        max_pos: Maximum position limit (mm)

    Returns:
        Returns True on success

    Example:
        >>> motor.enable_software_limit(min_pos=0, max_pos=100)
    """
```

#### disable_software_limit

```python
def disable_software_limit(self) -> bool:
    """
    Disable the software limits

    Returns:
        Returns True on success
    """
```

#### get_limit_switch_status

```python
def get_limit_switch_status(self) -> Dict[str, bool]:
    """
    Get the limit switch status

    Returns:
        Status dictionary containing:
        - 'positive': Positive limit status
        - 'negative': Negative limit status
        - 'home': Home switch status

    Example:
        >>> status = motor.get_limit_switch_status()
        >>> if status['positive']:
        ...     print("Positive limit triggered")
    """
```

### 3.12 Status Query

#### get_status

```python
def get_status(self) -> MotorStatus:
    """
    Get the comprehensive motor status

    Returns:
        MotorStatus status object

    Example:
        >>> status = motor.get_status()
        >>> print(f"Position: {status.position:.2f} mm")
        >>> print(f"Speed: {status.velocity:.1f} mm/s")
        >>> print(f"Enabled: {status.enabled}")
        >>> print(f"Fault: {status.fault}")
    """
```

#### get_fault_code

```python
def get_fault_code(self) -> int:
    """
    Get the fault code

    Returns:
        Fault code; 0 means no fault

    Example:
        >>> code = motor.get_fault_code()
        >>> if code != 0:
        ...     print(f"Fault code: 0x{code:04X}")
    """
```

#### get_fault_info

```python
def get_fault_info(self) -> Optional[FaultInfo]:
    """
    Get detailed fault information

    Returns:
        FaultInfo object; returns None if there is no fault

    Example:
        >>> info = motor.get_fault_info()
        >>> if info:
        ...     print(f"Fault: {info.name}")
        ...     print(f"Description: {info.description}")
        ...     print(f"Suggestion: {info.suggestion}")
    """
```

#### get_temperature

```python
def get_temperature(self) -> int:
    """
    Get the drive temperature

    Returns:
        Temperature (°C)

    Example:
        >>> temp = motor.get_temperature()
        >>> print(f"Temperature: {temp}°C")
    """
```

#### get_bus_voltage

```python
def get_bus_voltage(self) -> float:
    """
    Get the bus voltage

    Returns:
        Voltage (V)

    Example:
        >>> voltage = motor.get_bus_voltage()
        >>> print(f"Voltage: {voltage:.1f}V")
    """
```

#### is_fault

```python
def is_fault(self) -> bool:
    """
    Determine whether the motor is in a fault state

    Returns:
        Returns True if there is a fault
    """
```

#### is_running

```python
def is_running(self) -> bool:
    """
    Determine whether the motor is moving

    Returns:
        Returns True if moving
    """
```

### 3.13 Parameter Management

#### save_parameters

```python
def save_parameters(self) -> bool:
    """
    Save parameters to EEPROM

    Saves the current parameters to non-volatile storage.

    Returns:
        Returns True on success

    Warning:
        The EEPROM has a limited number of write cycles; avoid frequent saves

    Example:
        >>> motor.set_acceleration(500)
        >>> motor.save_parameters()
    """
```

#### restore_factory_defaults

```python
def restore_factory_defaults(self) -> bool:
    """
    Restore factory defaults

    Returns:
        Returns True on success

    Warning:
        This operation clears all user configuration

    Example:
        >>> motor.restore_factory_defaults()
        >>> motor.save_parameters()
    """
```

### 3.14 Event Callbacks

#### on_position_reached

```python
def on_position_reached(self, callback: Callable[[], None]) -> None:
    """
    Register a position-reached callback

    Args:
        callback: Callback function, no arguments

    Example:
        >>> def on_reached():
        ...     print("Position reached!")
        >>> motor.on_position_reached(on_reached)
    """
```

#### on_fault_occurred

```python
def on_fault_occurred(self, callback: Callable[[int], None]) -> None:
    """
    Register a fault-occurred callback

    Args:
        callback: Callback function; the argument is the fault code

    Example:
        >>> def on_fault(code):
        ...     print(f"Fault: 0x{code:04X}")
        >>> motor.on_fault_occurred(on_fault)
    """
```

#### on_homing_completed

```python
def on_homing_completed(self, callback: Callable[[], None]) -> None:
    """
    Register a homing-completed callback

    Args:
        callback: Callback function
    """
```

#### on_limit_triggered

```python
def on_limit_triggered(self, callback: Callable[[str], None]) -> None:
    """
    Register a limit-triggered callback

    Args:
        callback: Callback function; the argument is the limit type ('positive'/'negative')
    """
```

---

## 4. Axis Configuration

### 4.1 Axis Enum

```python
class Axis(Enum):
    """Axis type enum"""
    X = "X"  # X axis
    Y = "Y"  # Y axis
    Z = "Z"  # Z axis
```

### 4.2 AxisConfig Data Class

```python
@dataclass
class AxisConfig:
    """Axis configuration parameters"""

    axis: Axis                     # Axis type
    model: str                     # Model (CFG4/CFG5/CFG8)
    motor_power: int               # Motor power (W)
    has_brake: bool                # Whether a brake is present
    ball_screw_lead: float         # Ball screw lead (mm)
    max_velocity: float            # Maximum speed (mm/s)
    stroke_min: float              # Minimum stroke (mm)
    stroke_max: float              # Maximum stroke (mm)
    positioning_accuracy: float    # Positioning accuracy (mm)
    repeat_accuracy: float         # Repeatability (mm)
    max_payload_horizontal: float  # Maximum horizontal payload (kg)
    max_payload_vertical: float    # Maximum vertical payload (kg)
    slave_id: int                  # Default slave address
```

### 4.3 Predefined Configurations

```python
AXIS_CONFIGS: Dict[Axis, AxisConfig] = {
    Axis.X: AxisConfig(
        axis=Axis.X,
        model="CFG8",
        motor_power=200,
        has_brake=False,
        ball_screw_lead=20.0,
        max_velocity=1000.0,
        stroke_min=50.0,
        stroke_max=1100.0,
        positioning_accuracy=0.02,
        repeat_accuracy=0.005,
        max_payload_horizontal=75.0,
        max_payload_vertical=30.0,
        slave_id=1
    ),
    Axis.Y: AxisConfig(
        axis=Axis.Y,
        model="CFG5",
        motor_power=100,
        has_brake=False,
        ball_screw_lead=10.0,
        max_velocity=500.0,
        stroke_min=100.0,
        stroke_max=500.0,
        positioning_accuracy=0.015,
        repeat_accuracy=0.005,
        max_payload_horizontal=30.0,
        max_payload_vertical=15.0,
        slave_id=2
    ),
    Axis.Z: AxisConfig(
        axis=Axis.Z,
        model="CFG4",
        motor_power=100,
        has_brake=True,
        ball_screw_lead=10.0,
        max_velocity=500.0,
        stroke_min=50.0,
        stroke_max=100.0,
        positioning_accuracy=0.01,
        repeat_accuracy=0.005,
        max_payload_horizontal=20.0,
        max_payload_vertical=10.0,
        slave_id=3
    ),
}
```

### 4.4 Axis Parameter Comparison Table

| Parameter | X Axis | Y Axis | Z Axis |
|------|------|------|------|
| Model | CFG8 | CFG5 | CFG4 |
| Motor power | 200W | 100W | 100W + brake |
| Ball screw lead | 20 mm | 10 mm | 10 mm |
| Maximum speed | 1000 mm/s | 500 mm/s | 500 mm/s |
| Stroke range | 50~1100 mm | 100~500 mm | 50~100 mm |
| Positioning accuracy | ±0.02 mm | ±0.015 mm | ±0.01 mm |
| Repeatability | ±0.005 mm | ±0.005 mm | ±0.005 mm |
| Horizontal payload | 75 kg | 30 kg | 20 kg |
| Vertical payload | 30 kg | 15 kg | 10 kg |
| Slave address | 1 | 2 | 3 |

---

## 5. Data Types

### 5.1 OperationMode Enum

```python
class OperationMode(IntEnum):
    """Operating mode"""
    NO_MODE = 0x00
    PROFILE_POSITION = 0x01   # PP - Profile Position mode
    VELOCITY_MODE = 0x02      # VM - Velocity mode
    PROFILE_VELOCITY = 0x03   # PV - Profile Velocity mode
    PROFILE_TORQUE = 0x04     # PT - Profile Torque mode
    HOMING = 0x06             # HM - Homing mode
    INTERPOLATION = 0x07      # IP - Interpolation mode
    CSP = 0x08                # Cyclic Synchronous Position mode
    CSV = 0x09                # Cyclic Synchronous Velocity mode
    CST = 0x0A                # Cyclic Synchronous Torque mode
```

### 5.2 HomingMethod Enum

```python
class HomingMethod(IntEnum):
    """Homing method"""
    NEGATIVE_LIMIT = 17       # Negative limit switch
    POSITIVE_LIMIT = 18       # Positive limit switch
    NEGATIVE_LIMIT_INDEX = 19 # Negative limit + Index
    POSITIVE_LIMIT_INDEX = 20 # Positive limit + Index
    NEGATIVE_INDEX = 33       # Negative Index
    POSITIVE_INDEX = 34       # Positive Index
    CURRENT_POSITION = 35     # Current position
    STALL = 37                # Stall (blocking) homing
```

### 5.3 MotorStatus Data Class

```python
@dataclass
class MotorStatus:
    """Motor status"""

    enabled: bool           # Enable status
    fault: bool             # Fault status
    running: bool           # Running status
    in_position: bool       # In-position status
    homing_done: bool       # Homing completed
    position: float         # Current position (mm)
    velocity: float         # Current speed (mm/s)
    torque: int             # Current torque (0.1%)
    state_machine: int      # State machine state value
    fault_code: int         # Fault code
    temperature: int        # Temperature (°C)
    bus_voltage: float      # Bus voltage (V)
    axis: Axis              # The axis this status belongs to
```

### 5.4 FaultInfo Data Class

```python
@dataclass
class FaultInfo:
    """Fault information"""

    code: int               # Fault code
    name: str               # Fault name (English)
    description: str        # Fault description (English)
    severity: str           # Severity: 'warning', 'error', 'critical'
    auto_recover: bool      # Whether it can auto-recover
    suggestion: str         # Handling suggestion
```

### 5.5 Common Fault Codes

| Fault Code | Name | Description | Severity |
|--------|------|------|----------|
| 0x0000 | No error | No fault | - |
| 0x2300 | Overcurrent | Motor overcurrent | critical |
| 0x3110 | Overvoltage | Bus overvoltage | critical |
| 0x3120 | Undervoltage | Bus undervoltage | critical |
| 0x4210 | Over temperature | Drive over temperature | critical |
| 0x7310 | Overspeed | Motor overspeed | critical |
| 0x8611 | Following error | Following error | critical |
| 0x8612 | Homing error | Homing error | error |

---

## 6. Exception Types

### 6.1 Exception Hierarchy

```
ServoMotorError (base class)
├── CommunicationError (communication error)
│   ├── SerialPortError (serial port error)
│   ├── ModbusTimeoutError (communication timeout)
│   ├── ModbusCRCError (CRC check failed)
│   └── ModbusExceptionError (slave exception response)
├── MotorError (motor error)
│   ├── MotorFaultError (motor fault)
│   ├── MotorNotEnabledError (motor not enabled)
│   └── StateMachineError (state machine error)
├── MotionError (motion error)
│   ├── PositionOutOfRangeError (position out of range)
│   ├── VelocityExceededError (speed out of range)
│   └── HomingError (homing error)
└── ConfigurationError (configuration error)
    ├── InvalidParameterError (invalid parameter)
    └── AxisNotFoundError (axis not found)
```

### 6.2 Exception Details

#### ServoMotorError

```python
class ServoMotorError(Exception):
    """Base exception class"""

    def __init__(self, message: str, code: int = 0, details: dict = None):
        """
        Args:
            message: Error message
            code: Error code
            details: Detailed information dictionary
        """
        self.code = code
        self.details = details or {}
        self.timestamp = time.time()
```

#### ModbusTimeoutError

```python
class ModbusTimeoutError(CommunicationError):
    """Communication timeout"""

    def __init__(self, slave_id: int, function_code: int, timeout: float):
        """
        Args:
            slave_id: Slave address
            function_code: Function code
            timeout: Timeout
        """
```

#### MotorFaultError

```python
class MotorFaultError(MotorError):
    """Motor fault"""

    def __init__(self, fault_code: int, axis: Axis = None):
        """
        Args:
            fault_code: Fault code
            axis: The axis this fault belongs to
        """
        self.fault_info = get_fault_info(fault_code)
```

### 6.3 Exception Handling Example

```python
from servo_service import (
    ServoService, Axis,
    ModbusTimeoutError, MotorFaultError, PositionOutOfRangeError
)

service = ServoService()

try:
    service.connect('/dev/ttyUSB0')
    motor = service.get_motor_by_axis(Axis.Z)
    motor.enable()
    motor.move_absolute(200)  # May exceed the stroke

except ModbusTimeoutError as e:
    print(f"Communication timeout: slave {e.details['slave_id']}")

except MotorFaultError as e:
    print(f"Motor fault: {e.fault_info.description}")
    print(f"Handling suggestion: {e.fault_info.suggestion}")

except PositionOutOfRangeError as e:
    print(f"Position out of range: {e.details['position']}mm")
    print(f"Valid range: {e.details['min']}~{e.details['max']}mm")

finally:
    service.disconnect()
```

---

## 7. Modbus Low-Level API

### 7.1 ModbusClient Class

```python
class ModbusClient:
    """Modbus RTU client"""

    def read_holding_registers(
        self,
        slave_id: int,
        address: int,
        count: int
    ) -> List[int]:
        """
        Read holding registers (function code 0x03)

        Args:
            slave_id: Slave address (1-247)
            address: Starting address
            count: Number of registers (1-125)

        Returns:
            List of register values

        Raises:
            ModbusTimeoutError: Timeout
            ModbusCRCError: CRC error
            ModbusExceptionError: Slave exception
        """

    def read_input_registers(
        self,
        slave_id: int,
        address: int,
        count: int
    ) -> List[int]:
        """Read input registers (function code 0x04)"""

    def write_single_register(
        self,
        slave_id: int,
        address: int,
        value: int
    ) -> bool:
        """Write a single register (function code 0x06)"""

    def write_multiple_registers(
        self,
        slave_id: int,
        address: int,
        values: List[int]
    ) -> bool:
        """Write multiple registers (function code 0x10)"""
```

### 7.2 Register Addresses

```python
class Registers:
    """Register address constants"""

    # Control-related
    CONTROL_WORD = 0x0380          # Control word
    STATUS_WORD = 0x0381           # Status word
    OPERATION_MODE = 0x03C3        # Operating mode

    # Position-related
    TARGET_POSITION = 0x03C5       # Target position (32-bit)
    POSITION_ACTUAL = 0x03C8       # Actual position (32-bit)

    # Velocity-related
    TARGET_VELOCITY = 0x03D2       # Target velocity (32-bit)
    VELOCITY_ACTUAL = 0x03D5       # Actual velocity (32-bit)
    PROFILE_VELOCITY = 0x03CD      # Profile velocity

    # Acceleration/deceleration
    PROFILE_ACCELERATION = 0x03D0  # Acceleration
    PROFILE_DECELERATION = 0x03D1  # Deceleration

    # Torque-related
    TARGET_TORQUE = 0x03DB         # Target torque
    TORQUE_ACTUAL = 0x03DC         # Actual torque

    # Homing-related
    HOMING_METHOD = 0x03E3         # Homing method
    HOMING_SPEED_HIGH = 0x03E4     # Homing high speed
    HOMING_SPEED_LOW = 0x03E5      # Homing low speed

    # Fault-related
    FAULT_CODE = 0x0398            # Fault code
```

---

## 8. Usage Examples

### 8.1 Basic Position Control

```python
from servo_service import ServoService, Axis

# Create service and connect
service = ServoService()
service.connect('/dev/ttyUSB0', baudrate=115200)

try:
    # Get the Z-axis motor
    motor = service.get_motor_by_axis(Axis.Z)

    # Enable
    motor.enable()

    # Set position mode
    motor.set_position_mode()

    # Set motion parameters
    motor.set_acceleration(500)
    motor.set_deceleration(500)

    # Absolute position move
    motor.move_absolute(position=50, velocity=100)
    motor.wait_for_position_reached(timeout=10)
    print(f"Current position: {motor.get_current_position():.2f} mm")

    # Relative position move
    motor.move_relative(distance=10)
    motor.wait_for_position_reached()
    print(f"Current position: {motor.get_current_position():.2f} mm")

finally:
    motor.disable()
    service.disconnect()
```

### 8.2 Speed Control

```python
from servo_service import ServoService, Axis
import time

service = ServoService()
service.connect('/dev/ttyUSB0')

motor = service.get_motor_by_axis(Axis.Z)
motor.enable()

try:
    # Set velocity mode
    motor.set_velocity_mode()

    # Forward
    print("Forward 100 mm/s")
    motor.set_velocity(100)
    time.sleep(2)

    # Reverse
    print("Reverse 100 mm/s")
    motor.set_velocity(-100)
    time.sleep(2)

    # Stop
    motor.set_velocity(0)

finally:
    motor.disable()
    service.disconnect()
```

### 8.3 Jog Control

```python
from servo_service import ServoService, Axis
import time

service = ServoService()
service.connect('/dev/ttyUSB0')

motor = service.get_motor_by_axis(Axis.Z)
motor.enable()

try:
    # Jog forward
    print("Jogging forward...")
    motor.jog_forward(velocity=50)
    time.sleep(1)
    motor.stop()

    time.sleep(0.5)

    # Jog reverse
    print("Jogging in reverse...")
    motor.jog_reverse(velocity=50)
    time.sleep(1)
    motor.stop()

finally:
    motor.disable()
    service.disconnect()
```

### 8.4 Homing Operation

```python
from servo_service import ServoService, Axis, HomingMethod

service = ServoService()
service.connect('/dev/ttyUSB0')

motor = service.get_motor_by_axis(Axis.Z)

try:
    # Configure the limit switches
    motor.set_negative_limit_switch(di_number=1, logic=0)
    motor.set_positive_limit_switch(di_number=2, logic=0)

    # Enable and set homing mode
    motor.enable()
    motor.set_homing_mode()

    # Configure the homing parameters
    motor.set_homing_velocity(high_speed=50, low_speed=10)
    motor.set_homing_acceleration(100)
    motor.set_home_offset(0)

    # Start homing
    print("Starting homing...")
    motor.start_homing(method=HomingMethod.NEGATIVE_LIMIT)

    # Wait for completion
    if motor.wait_for_homing_done(timeout=60):
        print("Homing completed!")
        print(f"Current position: {motor.get_current_position():.2f} mm")
    else:
        print("Homing timed out!")

finally:
    motor.disable()
    service.disconnect()
```

### 8.5 Multi-Axis Control

```python
from servo_service import ServoService, Axis
import threading

service = ServoService()
service.connect('/dev/ttyUSB0')

# Get all axes
motors = service.get_all_motors()

def move_axis(motor, position):
    """Move a single axis"""
    motor.enable()
    motor.set_position_mode()
    motor.move_absolute(position)
    motor.wait_for_position_reached()

try:
    # Move all axes in parallel
    threads = []
    positions = {Axis.X: 500, Axis.Y: 200, Axis.Z: 50}

    for axis, motor in motors.items():
        t = threading.Thread(
            target=move_axis,
            args=(motor, positions[axis])
        )
        threads.append(t)
        t.start()

    # Wait for all axes to complete
    for t in threads:
        t.join()

    print("All axes have finished moving")

    # Print the position of each axis
    for axis, motor in motors.items():
        pos = motor.get_current_position()
        print(f"{axis.value} axis position: {pos:.2f} mm")

finally:
    for motor in motors.values():
        motor.disable()
    service.disconnect()
```

### 8.6 Status Monitoring

```python
from servo_service import ServoService, Axis
import time

service = ServoService()
service.connect('/dev/ttyUSB0')

motor = service.get_motor_by_axis(Axis.Z)

# Register a callback
def on_fault(code):
    info = motor.get_fault_info()
    print(f"Fault! Code: 0x{code:04X}")
    print(f"Description: {info.description}")
    print(f"Suggestion: {info.suggestion}")

motor.on_fault_occurred(on_fault)

try:
    motor.enable()
    motor.set_velocity_mode()
    motor.set_velocity(100)

    # Monitor status
    for _ in range(20):
        status = motor.get_status()
        print(f"Position: {status.position:8.2f} mm | "
              f"Speed: {status.velocity:6.1f} mm/s | "
              f"Torque: {status.torque/10:5.1f}% | "
              f"Temperature: {status.temperature}°C")
        time.sleep(0.5)

    motor.stop()

finally:
    motor.disable()
    service.disconnect()
```

### 8.7 Exception Handling

```python
from servo_service import (
    ServoService, Axis,
    ServoMotorError, ModbusTimeoutError, MotorFaultError,
    PositionOutOfRangeError
)
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

service = ServoService()

try:
    # Connect
    service.connect('/dev/ttyUSB0')
    motor = service.get_motor_by_axis(Axis.Z)

    # Enable (there may be a fault)
    if motor.is_fault():
        logger.warning("Fault detected, attempting reset...")
        motor.reset_fault()

    motor.enable()

    # Get the stroke range
    min_pos, max_pos = motor.get_stroke_range()
    logger.info(f"Stroke range: {min_pos}~{max_pos} mm")

    # Attempt to move to a position outside the range
    try:
        motor.move_absolute(position=200)  # May be out of range
    except PositionOutOfRangeError as e:
        logger.error(f"Position out of range: {e}")
        # Move to a safe position
        motor.move_absolute(position=max_pos)

except ModbusTimeoutError as e:
    logger.error(f"Communication timeout: {e}")

except MotorFaultError as e:
    logger.error(f"Motor fault: {e.fault_info.description}")
    logger.info(f"Handling suggestion: {e.fault_info.suggestion}")

except ServoMotorError as e:
    logger.error(f"Servo error: {e}")

finally:
    try:
        if service.is_connected:
            motor.disable()
            service.disconnect()
    except Exception:
        pass
```

---

## Appendix

### A. Unit Descriptions

| Quantity | Unit | Description |
|--------|------|------|
| Position | mm | Millimeters |
| Speed | mm/s | Millimeters/second |
| Acceleration | mm/s² | Millimeters/second² |
| Torque | 0.1% | One-thousandth of rated torque |
| Temperature | °C | Degrees Celsius |
| Voltage | V | Volts |
| Time | s | Seconds |

### B. Status Word Bit Definitions

| Bit | Name | Description |
|----|------|------|
| 0 | Ready to switch on | Ready |
| 1 | Switched on | Powered on |
| 2 | Operation enabled | Operation enabled |
| 3 | Fault | Fault |
| 4 | Voltage enabled | Voltage enabled |
| 5 | Quick stop | Quick stop (active low) |
| 6 | Switch on disabled | Switch on disabled |
| 7 | Warning | Warning |
| 10 | Target reached | Target reached |
| 12 | Set-point ack | Set-point acknowledge |
| 13 | Following error | Following error |

### C. Control Word Commands

| Command | Value | Target State |
|------|-----|----------|
| Shutdown | 0x0006 | Ready to Switch On |
| Switch On | 0x0007 | Switched On |
| Enable Operation | 0x000F | Operation Enabled |
| Disable Voltage | 0x0000 | Switch On Disabled |
| Quick Stop | 0x0002 | Quick Stop Active |
| Fault Reset | 0x0080 | (rising edge triggered) |

---

*End of document*
