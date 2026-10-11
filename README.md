# NiMotion Servo Motor Control System

A Python-based control system for NiMotion servo motors, supporting the Modbus RTU communication protocol and the CiA402 standard state machine.

## Features

- **Multi-axis support**: Supports multi-axis platforms (Z4/Y/Z)
- **Modbus RTU**: Complete implementation of the Modbus RTU protocol
- **CiA402 state machine**: Standard servo drive state management
- **PyQt5 GUI**: Modern graphical user interface with view switching
- **Modbus debugging**: Built-in Modbus debug panel for manual register read/write
- **Thread-safe**: Supports safe operation in multi-threaded environments
- **Unit conversion**: Automatic millimeter/pulse unit conversion

## System Architecture

```
┌─────────────────────────────────────────────────────────┐
│                Application Layer (PyQt5 GUI)             │
├─────────────────────────────────────────────────────────┤
│              High-Level API Layer (ServoService)         │
├─────────────────────────────────────────────────────────┤
│           Motor Control Layer (Motor, StateMachine)      │
├─────────────────────────────────────────────────────────┤
│               Modbus RTU Layer (ModbusClient)           │
├─────────────────────────────────────────────────────────┤
│             Serial Communication Layer (SerialPort)      │
└─────────────────────────────────────────────────────────┘
```

## Installation

### Requirements

- Python 3.9+
- PyQt5
- pyserial
- PyYAML

### Installation Steps

```bash
# Clone the project
git clone <repository-url>
cd CreateServoMotor

# Install dependencies
pip install -r requirements.txt

# Install development dependencies (optional)
pip install -r requirements-dev.txt
```

## Quick Start

### Command-Line Usage

```python
from servo_service import ServoService, AxisName

# Create the service and connect
service = ServoService(port="/dev/ttyUSB0")
service.connect()

# Select the Z4 axis (default)
service.current_axis = AxisName.Z4

# Enable the motor
service.enable()

# Home
service.home()

# Move to a specified position
service.move_to(50.0)  # Move to 50mm

# Relative move
service.move_by(10.0)  # Move forward 10mm

# Jog
service.jog(100.0)  # Jog forward at 100mm/s

# Stop
service.stop()

# Disconnect
service.disconnect()
```

### Using the Context Manager

```python
from servo_service import ServoService, AxisName

with ServoService(port="/dev/ttyUSB0") as service:
    service.enable()
    service.move_to(50.0)
    # Automatically disconnects on exit
```

### Launching the GUI

```bash
python app/main.py
```

### GUI Overview

The GUI supports three views, switched via the menu or keyboard shortcuts:

| View | Shortcut | Description |
|-----|-------|-----|
| Motor Control View | Ctrl+1 | Motion control, parameter settings |
| Modbus Debug View | Ctrl+2 | Register read/write, communication log |
| Register Config View | Ctrl+3 | Drive register viewing and configuration |

**Motor Control View features:**
- Enable/disable the motor
- Jog control (forward/reverse)
- Absolute/relative position moves
- Homing operation
- Motion parameter settings

**Modbus Debug View features:**
- Quick reads of common registers (status word, position, velocity, error code)
- Manual sending of Modbus requests (supports FC 0x03, 0x04, 0x06, 0x10)
- Real-time communication log (TX/RX frame display)
- Communication statistics (send/receive/error counts, success rate)

**Register Config View features:**
- Browse drive registers by category (core control, position, velocity, homing, DI config, encoder)
- Display register address, name, current value, and description
- Read register values individually or in batch
- Modify register values (with write verification)
- Warnings for critical registers (e.g., homing timeout)
- Save parameters to EEPROM

## Project Structure

```
CreateServoMotor/
├── servo_service/           # Core service module
│   ├── serial_comm/         # Serial communication layer
│   ├── modbus_rtu/          # Modbus RTU protocol layer
│   ├── motor_control/       # Motor control layer
│   └── high_level_api/      # High-level API layer
├── app/                     # GUI application
│   ├── widgets/             # UI components
│   └── main.py              # Application entry point
├── tests/                   # Unit tests
├── examples/                # Usage examples
├── docs/                    # Documentation
├── config.yaml              # Configuration file
├── requirements.txt         # Runtime dependencies
└── requirements-dev.txt     # Development dependencies
```

## Axis Configuration

The default configuration supports the XYG321-A 3-axis platform:

| Axis | Slave Address | Model | Power | Stroke | Max Speed | Features |
|---|---------|-----|-----|-----|---------|-----|
| X | 1 | CFG8 | 200W | 50-1100mm | 1000mm/s | - |
| Y | 2 | CFG5 | 100W | 100-500mm | 500mm/s | - |
| Z | 3 | CFG4 | 100W | 0-100mm | 500mm/s | With brake |

## API Documentation

### Main ServoService Methods

| Method | Description |
|-----|-----|
| `connect(port, baudrate)` | Connect to the servo system |
| `disconnect()` | Disconnect |
| `enable(axis)` | Enable the specified axis |
| `disable(axis)` | Disable the specified axis |
| `home(axis)` | Perform homing |
| `move_to(position, velocity, axis)` | Absolute position move |
| `move_by(distance, velocity, axis)` | Relative position move |
| `jog(velocity, axis)` | Jog operation |
| `stop(axis)` | Stop motion |
| `quick_stop(axis)` | Quick stop |
| `get_position(axis)` | Get current position |
| `get_velocity(axis)` | Get current velocity |
| `get_axis_status(axis)` | Get axis status |

### Drive State

State machine based on the CiA402 standard:

```
Not ready to switch on
        ↓
Switch on disabled
        ↓ Shutdown
Ready to switch on
        ↓ Switch on
   Switched on
        ↓ Enable operation
Operation enabled ←→ Quick stop active
        ↓
      Fault
```

## Communication Protocol

### Modbus RTU Configuration

- Default baud rate: 115200
- Data bits: 8
- Parity: none
- Stop bits: 1

### Supported Function Codes

| Function Code | Description |
|-------|-----|
| 0x03 | Read holding register |
| 0x04 | Read input register |
| 0x06 | Write single register |
| 0x10 | Write multiple registers |

## Development

### Running Tests

```bash
# Using pytest
pytest tests/ -v

# Or using simple tests
python -m pytest tests/
```

### Code Formatting

```bash
# Format
black .
isort .

# Check
flake8
mypy servo_service/
```

## License

MIT License

## Related Documentation

- [Requirements Document](docs/requirements.md)
- [Design Document](docs/design.md)
- [API Reference](docs/api_reference.md)
- [Coding Standards](docs/coding_standards.md)
