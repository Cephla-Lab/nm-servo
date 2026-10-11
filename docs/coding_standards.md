# Coding Standards Document

## Document Information

| Item | Content |
|------|------|
| Project Name | NiMotion Servo Motor Control System |
| Document Version | 1.0 |
| Creation Date | 2026-01-09 |

---

## Table of Contents

1. [General Standards](#1-general-standards)
2. [Naming Conventions](#2-naming-conventions)
3. [Code Formatting](#3-code-formatting)
4. [Comment Conventions](#4-comment-conventions)
5. [Docstrings](#5-docstrings)
6. [Type Annotations](#6-type-annotations)
7. [Exception Handling](#7-exception-handling)
8. [Logging Standards](#8-logging-standards)
9. [Testing Standards](#9-testing-standards)
10. [Git Commit Standards](#10-git-commit-standards)
11. [PyQt5 Standards](#11-pyqt5-standards)
12. [Code Review Checklist](#12-code-review-checklist)

---

## 1. General Standards

### 1.1 Python Version

- The project uses **Python 3.9+**
- Take full advantage of newer language features (type annotations, dataclass, walrus operator, etc.)

### 1.2 Code Style

- Follow the **PEP 8** code style guide
- Use **Black** for code formatting
- Use **isort** for import sorting
- Use **flake8** for linting
- Use **mypy** for type checking

### 1.3 Tool Configuration

```toml
# pyproject.toml

[tool.black]
line-length = 100
target-version = ['py39']
include = '\.pyi?$'
exclude = '''
/(
    \.git
    | \.venv
    | build
    | dist
)/
'''

[tool.isort]
profile = "black"
line_length = 100
known_first_party = ["servo_service", "app"]
sections = ["FUTURE", "STDLIB", "THIRDPARTY", "FIRSTPARTY", "LOCALFOLDER"]

[tool.mypy]
python_version = "3.9"
warn_return_any = true
warn_unused_configs = true
disallow_untyped_defs = true
ignore_missing_imports = true

[tool.flake8]
max-line-length = 100
extend-ignore = ["E203", "W503"]
exclude = [".git", "__pycache__", "build", "dist", ".venv"]
```

### 1.4 Line Length

- Maximum line length: **100 characters**
- Docstrings and comments: **80 characters** (recommended)

---

## 2. Naming Conventions

### 2.1 General Principles

- Names should be clear, accurate, and meaningful
- Avoid abbreviations unless they are widely recognized
- Use English for names; do not use pinyin

### 2.2 Naming Styles

| Type | Style | Example |
|------|------|------|
| Module | snake_case | `serial_port.py`, `motor_control.py` |
| Package | snake_case | `servo_service`, `high_level_api` |
| Class | PascalCase | `SerialPort`, `MotorController` |
| Exception class | PascalCase + Error | `SerialPortError`, `ModbusTimeoutError` |
| Function/method | snake_case | `read_register()`, `get_status()` |
| Variable | snake_case | `slave_id`, `target_position` |
| Constant | UPPER_SNAKE_CASE | `MAX_RETRIES`, `DEFAULT_TIMEOUT` |
| Private member | _ prefix | `_port`, `_is_connected` |
| Protected member | _ prefix | `_parse_frame()` |
| Name mangling | __ prefix | `__internal_state` (rarely used) |
| Type variable | PascalCase | `T`, `ResponseType` |
| Enum member | UPPER_SNAKE_CASE | `Axis.X`, `OperationMode.HOMING` |

### 2.3 Specific Naming Rules

#### 2.3.1 Class Naming

```python
# Good
class SerialPort:
    pass

class ModbusClient:
    pass

class MotorController:
    pass

class AxisConfig:
    pass

# Bad
class serialport:  # Should use PascalCase
    pass

class Modbus_Client:  # Should not use underscores
    pass
```

#### 2.3.2 Function/Method Naming

```python
# Good - start with a verb
def read_register(address: int) -> int:
    pass

def write_control_word(value: int) -> bool:
    pass

def is_connected() -> bool:  # Use is_/has_/can_ for boolean return values
    pass

def has_brake() -> bool:
    pass

def get_current_position() -> int:  # Use get_ to retrieve a property
    pass

def set_target_velocity(velocity: int) -> None:  # Use set_ to set a property
    pass

# Bad
def register_read():  # Verb should come first
    pass

def position():  # Unclear whether this gets or sets
    pass
```

#### 2.3.3 Variable Naming

```python
# Good
slave_id = 1
target_position = 10000
max_velocity = 1000
is_enabled = True
fault_code = 0x2300
axis_config = AxisConfig(...)

# Bad
id = 1           # Avoid shadowing built-in names
pos = 10000      # Avoid excessive abbreviation
maxV = 1000      # Do not use camelCase
flag = True      # Unclear meaning
```

#### 2.3.4 Constant Naming

```python
# Good
MAX_RETRIES = 3
DEFAULT_BAUDRATE = 115200
CONTROL_WORD_ADDRESS = 0x0380
STATUS_WORD_ADDRESS = 0x0381

# Register address constants
class Registers:
    CONTROL_WORD = 0x0380
    STATUS_WORD = 0x0381
    TARGET_POSITION = 0x03C5

# Protocol-related constants
class ModbusFunctionCode:
    READ_HOLDING_REGISTERS = 0x03
    READ_INPUT_REGISTERS = 0x04
    WRITE_SINGLE_REGISTER = 0x06
    WRITE_MULTIPLE_REGISTERS = 0x10
```

#### 2.3.5 Private Member Naming

```python
class Motor:
    def __init__(self):
        # Private attributes
        self._controller = None
        self._axis_config = None
        self._is_enabled = False

        # Cache/internal state
        self._status_cache = {}
        self._last_update_time = 0.0

    # Private methods
    def _validate_position(self, position: int) -> bool:
        pass

    def _send_command(self, command: int) -> bool:
        pass
```

### 2.4 Special Naming

```python
# Iteration variables
for i, item in enumerate(items):
    pass

for axis in [Axis.X, Axis.Y, Axis.Z]:
    pass

# Temporary variables
_, result = some_function()  # Ignore return values you don't need

# Context managers
with open(file_path) as f:
    pass

# Exception variables
try:
    pass
except SomeError as e:
    logger.error(f"Error: {e}")
```

---

## 3. Code Formatting

### 3.1 Import Order

```python
# 1. Standard library imports
import os
import sys
import time
import logging
from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import Dict, List, Optional, Tuple, Callable

# 2. Third-party library imports
import serial
from PyQt5.QtCore import Qt, pyqtSignal, QThread
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QPushButton

# 3. Local application imports
from servo_service.serial_comm import SerialPort
from servo_service.modbus_rtu import ModbusClient
from servo_service.high_level_api import Motor, Axis

# 4. Relative imports (within the same package)
from .exceptions import MotorError
from .constants import Registers
```

### 3.2 Blank Line Rules

```python
# Module level: use two blank lines between top-level definitions
import os


CONSTANT_VALUE = 100


class FirstClass:
    pass


class SecondClass:
    pass


def top_level_function():
    pass


# Inside a class: use one blank line between methods
class Motor:
    """Motor control class"""

    def __init__(self):
        self._enabled = False

    def enable(self) -> bool:
        """Enable the motor"""
        pass

    def disable(self) -> bool:
        """Disable the motor"""
        pass


# Inside a function: use blank lines to separate logical blocks
def complex_function():
    # Initialization
    result = []
    counter = 0

    # Processing logic
    for item in items:
        processed = process(item)
        result.append(processed)
        counter += 1

    # Return result
    return result
```

### 3.3 Indentation

- Use **4 spaces** for indentation
- Do not use Tab characters

```python
# Good
def function():
    if condition:
        do_something()
        if another_condition:
            do_another_thing()

# Multi-line arguments
result = some_function(
    first_argument,
    second_argument,
    third_argument,
)

# Multi-line conditions
if (condition_one
        and condition_two
        and condition_three):
    do_something()

# Multi-line lists/dictionaries
config = {
    'baudrate': 115200,
    'timeout': 0.1,
    'retries': 3,
}
```

### 3.4 Whitespace Usage

```python
# Good
x = 1
result = function(arg1, arg2)
my_list = [1, 2, 3]
my_dict = {'key': 'value'}

if x == 1:
    pass

def function(arg1: int, arg2: str = 'default') -> bool:
    pass

# Bad
x=1                              # Spaces are needed around the assignment operator
result = function( arg1, arg2 )  # No spaces needed inside parentheses
my_list = [ 1, 2, 3 ]            # No spaces needed inside brackets
my_dict = { 'key' : 'value' }    # No space needed before the colon

def function(arg1 : int):        # No space needed before the type annotation colon
    pass
```

### 3.5 String Formatting

```python
# Recommended: f-string (Python 3.6+)
name = "Motor"
position = 12345
message = f"Current {name} position: {position}"

# Debug info
logger.debug(f"Reading register 0x{address:04X}, count={count}")

# Multi-line f-string
error_message = (
    f"Communication error: slave {slave_id}, "
    f"function code 0x{function_code:02X}, "
    f"timeout {timeout}s"
)

# Use variables for complex expressions
velocity_mm = velocity * lead / encoder_resolution
message = f"Speed: {velocity_mm:.2f} mm/s"

# Not recommended: % formatting (old style)
message = "Position: %d" % position

# Not recommended: str.format() (unless necessary)
message = "Position: {}".format(position)
```

---

## 4. Comment Conventions

### 4.1 Commenting Principles

- Comments should explain **why (Why)**, not **what (What)**
- Code should be self-explanatory; avoid redundant comments
- Keep comments updated in sync with the code
- Use English comments (project convention)

### 4.2 Inline Comments

```python
# Good
x = x + 1  # Compensate for boundary condition
timeout = 0.1  # Unit: seconds

# Compute CRC-16 checksum (Modbus RTU standard)
crc = calculate_crc(data)

# Bad
x = x + 1  # Add 1 to x (redundant comment)
i += 1  # Increment the counter (obvious)
```

### 4.3 Block Comments

```python
# Good: explain complex logic
# State machine transitions must be executed in a specific order:
# 1. First send the Shutdown command to enter the Ready to Switch On state
# 2. Then send the Switch On command to enter the Switched On state
# 3. Finally send the Enable Operation command to enter the Operation Enabled state
# After each transition, wait for state confirmation
self._execute_state_transition()

# Explain business rules
# The Z axis has a brake; the brake must be released before enabling
# After disabling, the brake must be automatically engaged to prevent the load from slipping
if self._axis_config.has_brake:
    self._release_brake()
```

### 4.4 TODO Comments

```python
# TODO: Implement automatic reconnection mechanism
# TODO(author): Add timeout parameter configuration
# FIXME: Race condition may exist under high concurrency
# HACK: Temporary workaround, waiting for upstream library fix
# NOTE: Performance-critical here, avoid frequent memory allocation
# XXX: This section of code needs refactoring
```

### 4.5 Check-Disabling Comments

```python
# Disable type checking (use with caution)
value = some_dynamic_value  # type: ignore

# Disable flake8
from module import *  # noqa: F401

# Disable formatting
# fmt: off
matrix = [
    [1, 0, 0],
    [0, 1, 0],
    [0, 0, 1],
]
# fmt: on
```

---

## 5. Docstrings

### 5.1 Style

Use **Google-style** docstrings.

### 5.2 Module Documentation

```python
"""
Serial communication module

This module provides basic serial communication functionality, including:
- Serial device enumeration and scanning
- Opening/closing the serial port
- Sending and receiving data
- Timeout and error handling

Example:
    Basic usage example::

        from servo_service.serial_comm import SerialPort

        port = SerialPort('/dev/ttyUSB0', 115200)
        port.open()
        port.write(b'\\x01\\x03\\x00\\x00\\x00\\x01')
        response = port.read(7)
        port.close()

Note:
    All serial operations are thread-safe.

Attributes:
    DEFAULT_BAUDRATE (int): Default baud rate 115200
    DEFAULT_TIMEOUT (float): Default timeout 0.1 seconds
"""

import serial
from typing import List, Optional

DEFAULT_BAUDRATE = 115200
DEFAULT_TIMEOUT = 0.1
```

### 5.3 Class Documentation

```python
class SerialPort:
    """
    Serial communication class

    Wraps the pyserial library to provide thread-safe serial operations.

    Attributes:
        port_name (str): Serial port name
        baudrate (int): Baud rate
        timeout (float): Read timeout (seconds)
        is_open (bool): Whether the serial port is open

    Example:
        Create and use a serial port::

            port = SerialPort('/dev/ttyUSB0', 115200)
            try:
                port.open()
                port.write(data)
                response = port.read(10)
            finally:
                port.close()

        Use a context manager::

            with SerialPort('/dev/ttyUSB0') as port:
                port.write(data)
                response = port.read(10)

    Note:
        In multi-threaded environments, all read/write operations are automatically locked.
    """

    def __init__(self, port_name: str, baudrate: int = 115200,
                 timeout: float = 0.1):
        """
        Initialize a serial port instance

        Args:
            port_name: Serial port name, e.g. '/dev/ttyUSB0' or 'COM3'
            baudrate: Baud rate, default 115200
            timeout: Read timeout (seconds), default 0.1

        Raises:
            ValueError: If the baud rate is outside the supported range
        """
        pass
```

### 5.4 Function/Method Documentation

```python
def read_holding_registers(
    self,
    slave_id: int,
    address: int,
    count: int,
    timeout: float = None
) -> List[int]:
    """
    Read holding registers

    Read the holding registers of the specified slave using Modbus function code 0x03.

    Args:
        slave_id: Slave address, range 1-247
        address: Starting register address
        count: Number of registers to read, range 1-125
        timeout: Timeout (seconds), None means use the default value

    Returns:
        List of register values read, each element being a 16-bit unsigned integer

    Raises:
        ModbusTimeoutError: Communication timeout
        ModbusCRCError: CRC check failed
        ModbusExceptionError: Slave returned an exception response
        ValueError: Parameter out of valid range

    Example:
        Read the control word and status word::

            values = client.read_holding_registers(1, 0x0380, 2)
            control_word = values[0]
            status_word = values[1]

    Note:
        At most 125 registers can be read in a single call. To read more, split into multiple reads.

    See Also:
        write_single_register: Write a single register
        write_multiple_registers: Write multiple registers
    """
    pass


def enable(self) -> bool:
    """
    Enable the motor

    Automatically performs the CiA402 state machine transitions to move the motor
    from any state to the Operation Enabled state. If the motor has a fault, it will
    first attempt a fault reset. For the Z axis (equipped with a brake), it will
    first release the brake.

    Returns:
        True if enabling succeeds, False if it fails

    Raises:
        MotorFaultError: Fault reset failed
        CommunicationError: Communication error

    Example:
        Basic enable::

            motor = service.get_motor_by_axis(Axis.Z)
            if motor.enable():
                print("Motor enabled successfully")
            else:
                print("Motor enable failed")

    Warning:
        Before enabling, make sure the motor and load are in a safe state.
    """
    pass
```

### 5.5 Property Documentation

```python
class AxisConfig:
    """Axis configuration class"""

    @property
    def max_velocity(self) -> float:
        """
        Maximum velocity (mm/s)

        Returns the maximum operating velocity allowed for this axis. The target
        velocity should not exceed this value when set.

        Returns:
            Maximum velocity value, in mm/s

        Example:
            >>> config = AXIS_CONFIGS[Axis.Z]
            >>> print(f"Z axis max velocity: {config.max_velocity} mm/s")
            Z axis max velocity: 500.0 mm/s
        """
        return self._max_velocity

    @property
    def stroke_range(self) -> Tuple[float, float]:
        """
        Stroke range (mm)

        Returns:
            Tuple (minimum position, maximum position), in mm
        """
        return (self._stroke_min, self._stroke_max)
```

---

## 6. Type Annotations

### 6.1 Basic Type Annotations

```python
from typing import (
    Dict, List, Tuple, Set,
    Optional, Union,
    Callable, Awaitable,
    TypeVar, Generic,
    Any, Final
)


# Basic types
name: str = "Motor"
count: int = 10
value: float = 3.14
is_enabled: bool = True

# Optional types (may be None)
result: Optional[int] = None
config: Optional[AxisConfig] = None

# Union types
value: Union[int, float] = 10
identifier: Union[str, int] = "motor_1"

# Container types
values: List[int] = [1, 2, 3]
mapping: Dict[str, int] = {'a': 1, 'b': 2}
coordinates: Tuple[float, float, float] = (1.0, 2.0, 3.0)
unique_ids: Set[int] = {1, 2, 3}

# Callable types
callback: Callable[[int], None] = lambda x: print(x)
handler: Callable[[str, int], bool] = some_function

# Final (constants)
MAX_RETRIES: Final[int] = 3
DEFAULT_TIMEOUT: Final[float] = 0.1
```

### 6.2 Function Type Annotations

```python
def simple_function(x: int, y: int) -> int:
    return x + y


def function_with_default(
    name: str,
    count: int = 10,
    timeout: Optional[float] = None
) -> bool:
    pass


def function_returning_none(message: str) -> None:
    print(message)


def function_with_callback(
    data: bytes,
    on_success: Callable[[bytes], None],
    on_error: Callable[[Exception], None]
) -> None:
    pass


# Generator function
def generate_values(start: int, end: int) -> Iterator[int]:
    for i in range(start, end):
        yield i


# Async function
async def async_read(address: int) -> int:
    pass
```

### 6.3 Class Type Annotations

```python
from __future__ import annotations  # Support forward references
from dataclasses import dataclass
from typing import ClassVar, Self


class Motor:
    # Class variables
    instances: ClassVar[Dict[int, Motor]] = {}

    def __init__(self, slave_id: int) -> None:
        self._slave_id: int = slave_id
        self._controller: Optional[MotorController] = None

    def clone(self) -> Self:
        """Return an instance of the same type"""
        return type(self)(self._slave_id)

    @classmethod
    def create(cls, slave_id: int) -> Motor:
        """Factory method"""
        return cls(slave_id)


@dataclass
class MotorStatus:
    """Motor status data class"""
    enabled: bool
    position: float
    velocity: float
    fault_code: int = 0
```

### 6.4 Generic Types

```python
from typing import TypeVar, Generic

T = TypeVar('T')
ResponseT = TypeVar('ResponseT', bound='Response')


class Cache(Generic[T]):
    """Generic cache class"""

    def __init__(self) -> None:
        self._data: Dict[str, T] = {}

    def get(self, key: str) -> Optional[T]:
        return self._data.get(key)

    def set(self, key: str, value: T) -> None:
        self._data[key] = value


# Usage
status_cache: Cache[MotorStatus] = Cache()
config_cache: Cache[AxisConfig] = Cache()
```

### 6.5 Type Aliases

```python
from typing import TypeAlias

# Simple aliases
SlaveId: TypeAlias = int
RegisterAddress: TypeAlias = int
RegisterValue: TypeAlias = int

# Complex aliases
RegisterMap: TypeAlias = Dict[RegisterAddress, RegisterValue]
Callback: TypeAlias = Callable[[MotorStatus], None]
AxisMotorMap: TypeAlias = Dict[Axis, Motor]

# Usage
def read_registers(
    slave_id: SlaveId,
    addresses: List[RegisterAddress]
) -> RegisterMap:
    pass
```

---

## 7. Exception Handling

### 7.1 Exception Handling Principles

- Only catch exceptions you can handle
- Avoid bare `except:` statements
- Use specific exception types
- Log exception information
- Re-raise exceptions when appropriate

### 7.2 Exception Handling Patterns

```python
# Good: catch specific exceptions
try:
    result = client.read_holding_registers(1, 0x0380, 1)
except ModbusTimeoutError:
    logger.warning("Communication timeout, retrying...")
    result = client.read_holding_registers(1, 0x0380, 1)
except ModbusCRCError as e:
    logger.error(f"CRC check failed: {e}")
    raise


# Good: multiple exception types
try:
    port.open()
    port.write(data)
except FileNotFoundError:
    logger.error(f"Serial port {port_name} does not exist")
    raise SerialPortError(f"Port not found: {port_name}")
except PermissionError:
    logger.error(f"No permission to access serial port {port_name}")
    raise SerialPortError(f"Permission denied: {port_name}")
except serial.SerialException as e:
    logger.error(f"Serial port error: {e}")
    raise SerialPortError(str(e))


# Good: finally ensures resource release
port = None
try:
    port = SerialPort(port_name)
    port.open()
    return port.read(size)
finally:
    if port is not None:
        port.close()


# Good: context manager
with SerialPort(port_name) as port:
    return port.read(size)


# Bad: bare except
try:
    do_something()
except:  # Catches all exceptions, including KeyboardInterrupt
    pass


# Bad: overly broad exception
try:
    do_something()
except Exception:  # Should be more specific
    pass
```

### 7.3 Custom Exceptions

```python
class ServoMotorError(Exception):
    """Base exception class"""

    def __init__(
        self,
        message: str,
        code: int = 0,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(message)
        self.code = code
        self.details = details or {}
        self.timestamp = time.time()

    def __str__(self) -> str:
        if self.code:
            return f"[{self.code}] {self.args[0]}"
        return self.args[0]


class MotorFaultError(ServoMotorError):
    """Motor fault exception"""

    def __init__(self, fault_code: int, axis: Optional[Axis] = None):
        fault_info = get_fault_info(fault_code)
        super().__init__(
            message=f"{fault_info.name}: {fault_info.description}",
            code=fault_code,
            details={'axis': axis, 'fault_info': fault_info}
        )
        self.fault_info = fault_info
```

### 7.4 Exception Chaining

```python
# Preserve the original exception information
try:
    result = low_level_operation()
except LowLevelError as e:
    raise HighLevelError("Operation failed") from e


# Explicitly suppress the original exception
try:
    cleanup()
except CleanupError:
    raise OperationError("Cleanup failed") from None
```

---

## 8. Logging Standards

### 8.1 Logging Configuration

```python
import logging
import logging.handlers
from pathlib import Path


def setup_logging(
    log_dir: str = "logs",
    log_level: int = logging.INFO,
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5
) -> None:
    """Configure the logging system"""

    # Create the log directory
    Path(log_dir).mkdir(parents=True, exist_ok=True)

    # Log format
    formatter = logging.Formatter(
        fmt='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG)
    console_handler.setFormatter(formatter)

    # File handler (rotating)
    file_handler = logging.handlers.RotatingFileHandler(
        filename=f"{log_dir}/servo_motor.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding='utf-8'
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    # Configure the root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)
```

### 8.2 Logging Usage

```python
import logging

# Get the module logger
logger = logging.getLogger(__name__)


class MotorController:
    def __init__(self, slave_id: int):
        self._slave_id = slave_id
        self._logger = logging.getLogger(f"{__name__}.Motor{slave_id}")

    def enable(self) -> bool:
        self._logger.info("Starting to enable the motor")

        try:
            # Operation...
            self._logger.debug(f"Writing control word: 0x{control_word:04X}")

            if success:
                self._logger.info("Motor enabled successfully")
                return True
            else:
                self._logger.warning("Motor enable failed, abnormal state")
                return False

        except CommunicationError as e:
            self._logger.error(f"Communication error: {e}")
            raise
        except Exception as e:
            self._logger.exception("Unexpected error")  # Automatically logs the stack
            raise
```

### 8.3 Log Level Usage

| Level | Use Case | Example |
|------|----------|------|
| DEBUG | Detailed debug information | Register read/write values, frame contents |
| INFO | Normal operation records | Connection succeeded, enable completed |
| WARNING | Abnormal but recoverable | Communication timeout retry, out-of-range parameter correction |
| ERROR | Error but program continues | Command execution failed, fault occurred |
| CRITICAL | Serious error | System cannot continue running |

```python
# DEBUG - debug details
logger.debug(f"Sent frame: {frame.hex(' ')}")
logger.debug(f"Received frame: {response.hex(' ')}")
logger.debug(f"Read register 0x{address:04X} = 0x{value:04X}")

# INFO - operation records
logger.info(f"Connected to {port_name}, baud rate {baudrate}")
logger.info(f"Motor {slave_id} enabled successfully")
logger.info(f"Starting homing, method: {homing_method}")

# WARNING - warnings
logger.warning(f"Communication timeout, retry {retry}/{max_retries}")
logger.warning(f"Velocity {velocity} exceeds the maximum, limited to {max_velocity}")

# ERROR - errors
logger.error(f"Fault occurred: 0x{fault_code:04X} - {fault_name}")
logger.error(f"Enable failed, current state: {state}")

# CRITICAL - critical
logger.critical("Emergency stop triggered")
logger.critical("Hardware limit switch triggered, stopping all motion")
```

---

## 9. Testing Standards

### 9.1 Test Structure

```
tests/
├── __init__.py
├── conftest.py                 # pytest configuration and fixtures
├── unit/                       # Unit tests
│   ├── __init__.py
│   ├── test_serial_port.py
│   ├── test_modbus_client.py
│   ├── test_motor_controller.py
│   └── test_state_machine.py
├── integration/                # Integration tests
│   ├── __init__.py
│   ├── test_servo_service.py
│   └── test_motor_operations.py
└── fixtures/                   # Test data
    ├── modbus_frames.py
    └── motor_responses.py
```

### 9.2 Test Naming

```python
# Test file: test_<module_name>.py
# test_serial_port.py
# test_motor_controller.py

# Test class: Test<ClassUnderTest>
class TestSerialPort:
    pass

class TestMotorController:
    pass

# Test method: test_<method_name>_<scenario>_<expected_result>
class TestMotorController:
    def test_enable_when_not_connected_raises_error(self):
        pass

    def test_enable_when_fault_resets_and_enables(self):
        pass

    def test_read_position_returns_correct_value(self):
        pass
```

### 9.3 Writing Tests

```python
import pytest
from unittest.mock import Mock, patch, MagicMock


class TestModbusClient:
    """Modbus client tests"""

    @pytest.fixture
    def mock_serial(self):
        """Mock serial port"""
        serial = Mock()
        serial.is_open = True
        return serial

    @pytest.fixture
    def client(self, mock_serial):
        """Create a test client"""
        return ModbusClient(mock_serial)

    def test_read_holding_registers_success(self, client, mock_serial):
        """Test successfully reading holding registers"""
        # Arrange
        mock_serial.read.return_value = bytes([
            0x01, 0x03, 0x02, 0x00, 0x27, 0xF9, 0xB4
        ])

        # Act
        result = client.read_holding_registers(1, 0x0380, 1)

        # Assert
        assert result == [0x0027]
        mock_serial.write.assert_called_once()

    def test_read_holding_registers_timeout(self, client, mock_serial):
        """Test read timeout"""
        # Arrange
        mock_serial.read.return_value = b''

        # Act & Assert
        with pytest.raises(ModbusTimeoutError):
            client.read_holding_registers(1, 0x0380, 1)

    def test_read_holding_registers_crc_error(self, client, mock_serial):
        """Test CRC error"""
        # Arrange - incorrect CRC
        mock_serial.read.return_value = bytes([
            0x01, 0x03, 0x02, 0x00, 0x27, 0xFF, 0xFF
        ])

        # Act & Assert
        with pytest.raises(ModbusCRCError):
            client.read_holding_registers(1, 0x0380, 1)

    @pytest.mark.parametrize("slave_id,address,count", [
        (0, 0x0380, 1),     # Invalid slave address
        (248, 0x0380, 1),   # Invalid slave address
        (1, 0x0380, 0),     # Invalid count
        (1, 0x0380, 126),   # Count exceeds limit
    ])
    def test_read_holding_registers_invalid_params(
        self, client, slave_id, address, count
    ):
        """Test invalid parameters"""
        with pytest.raises(ValueError):
            client.read_holding_registers(slave_id, address, count)
```

### 9.4 Test Coverage

```bash
# Run tests and generate a coverage report
pytest --cov=servo_service --cov-report=html tests/

# Require a minimum coverage
pytest --cov=servo_service --cov-fail-under=80 tests/
```

---

## 10. Git Commit Standards

### 10.1 Commit Message Format

```
<type>(<scope>): <subject>

<body>

<footer>
```

### 10.2 Type

| Type | Description | Example |
|------|------|------|
| feat | New feature | feat(motor): add multi-axis control support |
| fix | Bug fix | fix(modbus): fix CRC calculation error |
| docs | Documentation update | docs: update API documentation |
| style | Code formatting | style: format code |
| refactor | Refactoring | refactor(serial): refactor serial port class |
| test | Testing | test: add state machine tests |
| chore | Build/tooling | chore: update dependency versions |
| perf | Performance optimization | perf: optimize communication response time |

### 10.3 Scope

- `serial` - Serial communication layer
- `modbus` - Modbus protocol layer
- `motor` - Motor control layer
- `api` - High-level API layer
- `ui` - UI layer
- `config` - Configuration-related
- `docs` - Documentation-related

### 10.4 Examples

```
feat(motor): add Z-axis brake control feature

- Add release_brake() and engage_brake() methods
- Automatically release the brake when enabling
- Automatically engage the brake when disabling
- Add brake state detection

Closes #123
```

```
fix(modbus): fix byte order issue when writing multiple registers

When writing multiple registers, an incorrect byte order caused wrong values.
Now correctly uses big-endian order (MSB first).

Fixes #456
```

### 10.5 Branch Naming

```
main                    # Main branch
develop                 # Development branch
feature/multi-axis      # Feature branch
bugfix/crc-calculation  # Bug fix branch
release/v1.0.0          # Release branch
hotfix/critical-bug     # Hotfix branch
```

---

## 11. PyQt5 Standards

### 11.1 Signal and Slot Naming

```python
class MotorControlView(QWidget):
    """Motor control view"""

    # Signal naming: <action>_<object> or <object>_<state>
    enable_requested = pyqtSignal()
    axis_changed = pyqtSignal(Axis)
    position_updated = pyqtSignal(float)
    fault_occurred = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self._setup_ui()
        self._connect_signals()

    def _connect_signals(self):
        """Connect signals and slots"""
        # Slot naming: _on_<signal_source>_<signal_name> or _handle_<event>
        self._enable_btn.clicked.connect(self._on_enable_btn_clicked)
        self._axis_selector.axis_changed.connect(self._on_axis_changed)
        self._status_monitor.fault_detected.connect(self._handle_fault)

    def _on_enable_btn_clicked(self):
        """Handle enable button click"""
        self.enable_requested.emit()

    def _on_axis_changed(self, axis: Axis):
        """Handle axis switch"""
        self._update_axis_info(axis)
        self.axis_changed.emit(axis)

    def _handle_fault(self, fault_code: int):
        """Handle fault"""
        self._show_fault_dialog(fault_code)
```

### 11.2 UI Component Organization

```python
class MotorControlView(QWidget):
    def __init__(self):
        super().__init__()
        self._setup_ui()
        self._setup_style()
        self._connect_signals()

    def _setup_ui(self):
        """Set up UI components"""
        # Create the main layout
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(16)

        # Create sub-components
        self._create_connection_panel()
        self._create_axis_panel()
        self._create_status_panel()
        self._create_control_panel()

        # Add to the layout
        main_layout.addWidget(self._connection_panel)
        main_layout.addWidget(self._axis_panel)
        main_layout.addWidget(self._status_panel)
        main_layout.addWidget(self._control_panel)
        main_layout.addStretch()

    def _create_connection_panel(self):
        """Create the connection configuration panel"""
        self._connection_panel = QGroupBox("Connection Settings")
        layout = QHBoxLayout(self._connection_panel)

        # Serial port selection
        layout.addWidget(QLabel("Serial Port:"))
        self._port_combo = QComboBox()
        layout.addWidget(self._port_combo)

        # Baud rate
        layout.addWidget(QLabel("Baud Rate:"))
        self._baudrate_combo = QComboBox()
        self._baudrate_combo.addItems(['9600', '115200', '256000'])
        layout.addWidget(self._baudrate_combo)

        # Connect button
        self._connect_btn = QPushButton("Connect")
        layout.addWidget(self._connect_btn)

    def _setup_style(self):
        """Set up styling"""
        self.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                border: 1px solid #BDBDBD;
                border-radius: 4px;
                margin-top: 12px;
                padding-top: 12px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """)
```

### 11.3 Thread Safety

```python
class StatusMonitor(QThread):
    """Status monitoring thread"""

    status_updated = pyqtSignal(MotorStatus)

    def __init__(self, motor: Motor):
        super().__init__()
        self._motor = motor
        self._running = False

    def run(self):
        """Thread main function"""
        self._running = True
        while self._running:
            try:
                status = self._motor.get_status()
                # Send data to the main thread via a signal
                self.status_updated.emit(status)
            except Exception as e:
                logging.error(f"Status read error: {e}")
            time.sleep(0.1)

    def stop(self):
        """Stop the thread"""
        self._running = False
        self.wait()  # Wait for the thread to finish


class MotorControlView(QWidget):
    def __init__(self, motor: Motor):
        super().__init__()
        self._motor = motor

        # Create the monitoring thread
        self._monitor = StatusMonitor(motor)
        self._monitor.status_updated.connect(self._update_status)
        self._monitor.start()

    def _update_status(self, status: MotorStatus):
        """Update the UI in the main thread"""
        self._position_label.setText(f"{status.position:.2f}")
        self._velocity_label.setText(f"{status.velocity:.1f}")

    def closeEvent(self, event):
        """Stop the thread when the window closes"""
        self._monitor.stop()
        super().closeEvent(event)
```

---

## 12. Code Review Checklist

### 12.1 General Checks

- [ ] Code conforms to PEP 8 standards
- [ ] All public interfaces have docstrings
- [ ] Function parameters and return values have type annotations
- [ ] No hard-coded magic numbers
- [ ] Error handling is thorough
- [ ] Logging is sufficient
- [ ] No leftover debug code

### 12.2 Security Checks

- [ ] No sensitive information leakage
- [ ] Input validation is thorough
- [ ] No SQL injection risk
- [ ] No command injection risk

### 12.3 Performance Checks

- [ ] No unnecessary loops
- [ ] Avoid frequent small memory allocations
- [ ] Use appropriate data structures
- [ ] No operations that block the UI thread

### 12.4 Maintainability Checks

- [ ] Functions have a single responsibility
- [ ] Class design is reasonable
- [ ] Code duplication is minimized
- [ ] Naming is clear and accurate

---

## Appendix

### A. Common Abbreviations

| Abbreviation | Full Name | Description |
|------|------|------|
| ID | Identifier | Identifier |
| CRC | Cyclic Redundancy Check | Cyclic redundancy check |
| RTU | Remote Terminal Unit | Remote terminal unit |
| DI | Digital Input | Digital input |
| DO | Digital Output | Digital output |
| PP | Profile Position | Profile position mode |
| PV | Profile Velocity | Profile velocity mode |
| HM | Homing Mode | Homing mode |
| CSP | Cyclic Sync Position | Cyclic synchronous position |
| CSV | Cyclic Sync Velocity | Cyclic synchronous velocity |

### B. References

- [PEP 8 - Python Code Style Guide](https://pep8.org/)
- [PEP 257 - Docstring Conventions](https://www.python.org/dev/peps/pep-0257/)
- [PEP 484 - Type Hints](https://www.python.org/dev/peps/pep-0484/)
- [Google Python Style Guide](https://google.github.io/styleguide/pyguide.html)
- [Black Code Formatter](https://black.readthedocs.io/)

---

*End of document*
