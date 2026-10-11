# NiMotion Servo Motor Control System - Hardware Integration Test Plan

## Document Information

| Item | Content |
|------|------|
| Project Name | NiMotion Servo Motor Control System |
| Document Version | 1.0 |
| Creation Date | 2026-01-09 |
| Applicable Hardware | XYG321-A 3-axis platform + LMS-C12-24050 servo motor |

---

## Table of Contents

1. [Test Overview](#1-test-overview)
2. [Test Environment](#2-test-environment)
3. [Layer 1: Serial Communication Tests](#3-layer-1-serial-communication-tests)
4. [Layer 2: Modbus RTU Protocol Tests](#4-layer-2-modbus-rtu-protocol-tests)
5. [Layer 3: Motor Control Layer Tests](#5-layer-3-motor-control-layer-tests)
6. [Layer 4: High-Level API Layer Tests](#6-layer-4-high-level-api-layer-tests)
7. [Layer 5: Application Layer (GUI) Tests](#7-layer-5-application-layer-gui-tests)
8. [Integration Tests](#8-integration-tests)
9. [System Tests](#9-system-tests)
10. [Performance Tests](#10-performance-tests)
11. [Safety Tests](#11-safety-tests)
12. [Test Checklist](#12-test-checklist)

---

## 1. Test Overview

### 1.1 Test Objectives

Verify the complete functional chain of the NiMotion servo motor control system, from low-level serial communication up to the top-level GUI application.

### 1.2 Test Strategy

A bottom-up test strategy is adopted:

```
Layer 5: Application Layer (GUI)     ← Tested last
    ↑
Layer 4: High-Level API (ServoService)
    ↑
Layer 3: Motor Control (Motor, StateMachine)
    ↑
Layer 2: Modbus RTU (ModbusClient)
    ↑
Layer 1: Serial Communication (SerialPort)  ← Tested first
```

### 1.3 Test Categories

| Type | Description | Hardware Required |
|------|------|--------------|
| Unit Tests | Internal module logic tests | No |
| Integration Tests | Inter-module interface tests | Yes |
| System Tests | Full functionality verification | Yes |
| Performance Tests | Response time, throughput | Yes |

---

## 2. Test Environment

### 2.1 Hardware Requirements

| Device | Specification | Quantity |
|------|------|------|
| XYG321-A 3-axis platform | X/Y/Z axes | 1 set |
| LMS-C12-24050 motor | X axis: 200W, Y/Z axes: 100W | 3 units |
| USB-RS485 converter | Supports 115200bps | 1 |
| 24V DC power supply | ≥10A | 1 |
| Emergency stop button | Normally closed contact | 1 |

### 2.2 Software Environment

```bash
# Operating system
Linux Ubuntu 22.04+ / Windows 10+

# Python version
Python 3.9+

# Dependency packages
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### 2.3 Communication Configuration

| Parameter | Value |
|------|-----|
| Baud rate | 115200 |
| Data bits | 8 |
| Parity | None |
| Stop bits | 1 |
| Slave address | X=1, Y=2, Z=3 |

### 2.4 Safety Notes

> **Warning**: Before performing hardware tests, ensure that:
> - The emergency stop button is functioning correctly
> - There are no obstructions within the range of motion
> - You understand the stroke limits of each axis
> - Low-speed settings are used for the first test

---

## 3. Layer 1: Serial Communication Tests

### 3.1 Test Objectives

Verify low-level serial communication functionality, ensuring the ability to correctly open/close the serial port and send/receive data.

### 3.2 Preconditions

- The USB-RS485 converter is connected
- The servo drive is powered on
- The serial device name is known (e.g., `/dev/ttyUSB0` or `COM3`)

### 3.3 Test Cases

#### TC-L1-001: Serial Port Scan

| Item | Content |
|------|------|
| **Test Purpose** | Verify that the system can scan and list available serial ports |
| **Test Steps** | 1. Connect the USB-RS485 converter<br>2. Run the port scan<br>3. Check the returned results |
| **Expected Result** | Returns a list containing the target serial port |
| **Test Code** | See below |

```python
from servo_service.serial_comm import PortScanner

def test_port_scanner():
    scanner = PortScanner()
    ports = scanner.scan_ports()

    print("Discovered serial ports:")
    for port in ports:
        print(f"  - {port.device}: {port.description}")

    assert len(ports) > 0, "No serial ports found"
    # Check whether the target serial port exists
    devices = [p.device for p in ports]
    assert "/dev/ttyUSB0" in devices or "COM3" in devices
```

#### TC-L1-002: Serial Port Open/Close

| Item | Content |
|------|------|
| **Test Purpose** | Verify that the serial port can be opened and closed normally |
| **Test Steps** | 1. Open the serial port<br>2. Check the state<br>3. Close the serial port<br>4. Check the state |
| **Expected Result** | The serial port state switches correctly |

```python
from servo_service.serial_comm import SerialPort

def test_serial_open_close():
    port = SerialPort(port="/dev/ttyUSB0", baudrate=115200)

    # Test open
    assert not port.is_open
    port.open()
    assert port.is_open
    print(f"Serial port opened: {port}")

    # Test close
    port.close()
    assert not port.is_open
    print("Serial port closed")
```

#### TC-L1-003: Basic Data Transmission

| Item | Content |
|------|------|
| **Test Purpose** | Verify that data can be sent over the serial port |
| **Test Steps** | 1. Open the serial port<br>2. Send test data<br>3. Check the number of bytes returned |
| **Expected Result** | Returns the correct number of bytes sent |

```python
def test_serial_write():
    with SerialPort(port="/dev/ttyUSB0", baudrate=115200) as port:
        # Send a Modbus request to read the status word
        # Slave address=0x03, function code=0x03, address=0x0381, quantity=0x0001
        test_data = bytes([0x03, 0x03, 0x03, 0x81, 0x00, 0x01, 0x54, 0x58])

        bytes_written = port.write(test_data)
        assert bytes_written == len(test_data)
        print(f"Sent {bytes_written} bytes: {test_data.hex()}")
```

#### TC-L1-004: Data Reception

| Item | Content |
|------|------|
| **Test Purpose** | Verify that slave response data can be received |
| **Test Steps** | 1. Send a read request<br>2. Wait for the response<br>3. Validate the response data |
| **Expected Result** | A valid Modbus response frame is received |

```python
def test_serial_read():
    with SerialPort(port="/dev/ttyUSB0", baudrate=115200, timeout=0.5) as port:
        # Send a request to read the status word (Z axis, address 3)
        request = bytes([0x03, 0x03, 0x03, 0x81, 0x00, 0x01, 0x54, 0x58])
        port.write(request)

        # Read the response (expected: slave address + function code + byte count + data + CRC = 7 bytes)
        response = port.read_until(expected_length=7, timeout=0.5)

        print(f"Response received: {response.hex()}")
        assert len(response) == 7, f"Incorrect response length: {len(response)}"
        assert response[0] == 0x03, "Slave address mismatch"
        assert response[1] == 0x03, "Function code mismatch"
```

#### TC-L1-005: Timeout Handling

| Item | Content |
|------|------|
| **Test Purpose** | Verify read timeout exception handling |
| **Test Steps** | 1. Send a request to a nonexistent slave<br>2. Wait for timeout |
| **Expected Result** | ReadTimeoutError is raised |

```python
from servo_service.serial_comm import ReadTimeoutError

def test_serial_timeout():
    with SerialPort(port="/dev/ttyUSB0", baudrate=115200, timeout=0.5) as port:
        # Send a request to a nonexistent slave address (0xFF)
        request = bytes([0xFF, 0x03, 0x03, 0x81, 0x00, 0x01, 0x80, 0x14])
        port.write(request)

        try:
            response = port.read_until(expected_length=7, timeout=0.5)
            assert False, "A timeout exception should have been raised"
        except ReadTimeoutError as e:
            print(f"Timeout exception correctly caught: {e}")
```

#### TC-L1-006: Baud Rate Configuration

| Item | Content |
|------|------|
| **Test Purpose** | Verify the baud rate setting functionality |
| **Test Steps** | 1. Attempt communication at different baud rates<br>2. Verify that only the correct baud rate can communicate |
| **Expected Result** | Only 115200 can communicate normally |

```python
def test_baudrate_configuration():
    # Wrong baud rate - communication should not be possible
    with SerialPort(port="/dev/ttyUSB0", baudrate=9600, timeout=0.3) as port:
        request = bytes([0x03, 0x03, 0x03, 0x81, 0x00, 0x01, 0x54, 0x58])
        port.write(request)
        response = port.read(7)
        assert len(response) == 0, "No response should be received at the wrong baud rate"

    # Correct baud rate - communication should work
    with SerialPort(port="/dev/ttyUSB0", baudrate=115200, timeout=0.3) as port:
        port.write(request)
        response = port.read_until(7, timeout=0.3)
        assert len(response) == 7, "A response should be received at the correct baud rate"
        print("Baud rate configuration test passed")
```

### 3.4 Test Result Record Table

| Case ID | Test Item | Test Date | Result | Notes |
|----------|----------|----------|------|------|
| TC-L1-001 | Serial port scan | | □ Pass □ Fail | |
| TC-L1-002 | Serial port open/close | | □ Pass □ Fail | |
| TC-L1-003 | Basic data transmission | | □ Pass □ Fail | |
| TC-L1-004 | Data reception | | □ Pass □ Fail | |
| TC-L1-005 | Timeout handling | | □ Pass □ Fail | |
| TC-L1-006 | Baud rate configuration | | □ Pass □ Fail | |

---

## 4. Layer 2: Modbus RTU Protocol Tests

### 4.1 Test Objectives

Verify the frame building, CRC checking, and request/response handling functionality of the Modbus RTU protocol layer.

### 4.2 Preconditions

- All Layer 1 tests have passed
- Serial communication is working normally

### 4.3 Test Cases

#### TC-L2-001: CRC Check Calculation

| Item | Content |
|------|------|
| **Test Purpose** | Verify the correctness of CRC-16 calculation |
| **Test Steps** | Verify CRC calculation using known data |
| **Expected Result** | The CRC value matches the standard value |

```python
from servo_service.modbus_rtu import calculate_crc, verify_crc, append_crc

def test_crc_calculation():
    # Standard test vector: slave=0x01, FC=0x03, address=0x0000, quantity=0x0001
    data = bytes([0x01, 0x03, 0x00, 0x00, 0x00, 0x01])

    crc = calculate_crc(data)
    print(f"CRC value: 0x{crc:04X}")
    assert crc == 0x0A84, f"CRC calculation error: 0x{crc:04X}"

    # Verify the frame after appending the CRC
    frame = append_crc(data)
    assert verify_crc(frame), "CRC verification failed"
    print("CRC check test passed")
```

#### TC-L2-002: Read Holding Registers (FC=0x03)

| Item | Content |
|------|------|
| **Test Purpose** | Verify the read holding registers functionality |
| **Test Steps** | 1. Build a read request<br>2. Send it and receive the response<br>3. Parse the response data |
| **Expected Result** | The status word register value is read correctly |

```python
from servo_service.modbus_rtu import ModbusClient

def test_read_holding_registers():
    client = ModbusClient(timeout=0.5, retries=3)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        # Read the status word (address 0x0381) of the Z axis (slave 3)
        values = client.read_holding_registers(
            slave_id=3,
            start_address=0x0381,
            quantity=1
        )

        status_word = values[0]
        print(f"Status word: 0x{status_word:04X}")

        # The status word should be a valid value
        assert 0x0000 <= status_word <= 0xFFFF
        print("Read holding registers test passed")

    finally:
        client.disconnect()
```

#### TC-L2-003: Read Input Registers (FC=0x04)

| Item | Content |
|------|------|
| **Test Purpose** | Verify the read input registers functionality |
| **Test Steps** | Read the actual position value |
| **Expected Result** | Valid position data is returned |

```python
def test_read_input_registers():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        # Read the actual position (32-bit, 2 registers)
        values = client.read_input_registers(
            slave_id=3,
            start_address=0x03A7,  # POSITION_ACTUAL_VALUE
            quantity=2
        )

        position = (values[0] << 16) | values[1]
        print(f"Actual position: {position} pulses")

    finally:
        client.disconnect()
```

#### TC-L2-004: Write Single Register (FC=0x06)

| Item | Content |
|------|------|
| **Test Purpose** | Verify the write single register functionality |
| **Test Steps** | 1. Write the operation mode register<br>2. Read back to verify |
| **Expected Result** | The written value matches the read-back value |

```python
def test_write_single_register():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        # Write the operation mode (6060h -> 0x03C3)
        # Mode 1 = Profile Position Mode
        client.write_single_register(
            slave_id=3,
            address=0x03C3,
            value=1
        )
        print("Wrote operation mode: 1 (PP)")

        # Read back to verify
        values = client.read_holding_registers(3, 0x03C4, 1)  # Mode display
        print(f"Read-back operation mode: {values[0]}")
        # Note: The mode display may take a little time to update

    finally:
        client.disconnect()
```

#### TC-L2-005: Write Multiple Registers (FC=0x10)

| Item | Content |
|------|------|
| **Test Purpose** | Verify the write multiple registers functionality |
| **Test Steps** | Write a 32-bit target position (2 registers) |
| **Expected Result** | Write succeeds with no exceptions |

```python
def test_write_multiple_registers():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        # Write the target position (32-bit = 2 registers)
        target_position = 10000  # 10000 pulses
        high_word = (target_position >> 16) & 0xFFFF
        low_word = target_position & 0xFFFF

        client.write_multiple_registers(
            slave_id=3,
            start_address=0x03BD,  # TARGET_POSITION
            values=[high_word, low_word]
        )
        print(f"Wrote target position: {target_position} pulses")

    finally:
        client.disconnect()
```

#### TC-L2-006: Modbus Exception Response Handling

| Item | Content |
|------|------|
| **Test Purpose** | Verify exception response handling |
| **Test Steps** | Read an invalid register address |
| **Expected Result** | ModbusExceptionResponse is caught |

```python
from servo_service.modbus_rtu import ModbusExceptionResponse

def test_modbus_exception():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        # Read an invalid address
        try:
            client.read_holding_registers(
                slave_id=3,
                start_address=0xFFFF,  # Invalid address
                quantity=1
            )
            assert False, "An exception should have been raised"
        except ModbusExceptionResponse as e:
            print(f"Modbus exception correctly caught: {e}")

    finally:
        client.disconnect()
```

#### TC-L2-007: Communication Retry Mechanism

| Item | Content |
|------|------|
| **Test Purpose** | Verify the communication failure retry mechanism |
| **Test Steps** | 1. Set a short timeout<br>2. Verify the number of retries |
| **Expected Result** | Communication recovers after retries |

```python
def test_retry_mechanism():
    import logging
    logging.basicConfig(level=logging.DEBUG)

    client = ModbusClient(timeout=0.05, retries=3)  # Very short timeout
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        # This may require retries
        values = client.read_holding_registers(3, 0x0381, 1)
        print(f"Read succeeded after retries: 0x{values[0]:04X}")

    finally:
        client.disconnect()
```

### 4.4 Test Result Record Table

| Case ID | Test Item | Test Date | Result | Notes |
|----------|----------|----------|------|------|
| TC-L2-001 | CRC check calculation | | □ Pass □ Fail | |
| TC-L2-002 | Read holding registers | | □ Pass □ Fail | |
| TC-L2-003 | Read input registers | | □ Pass □ Fail | |
| TC-L2-004 | Write single register | | □ Pass □ Fail | |
| TC-L2-005 | Write multiple registers | | □ Pass □ Fail | |
| TC-L2-006 | Exception response handling | | □ Pass □ Fail | |
| TC-L2-007 | Communication retry mechanism | | □ Pass □ Fail | |

---

## 5. Layer 3: Motor Control Layer Tests

### 5.1 Test Objectives

Verify core functionality such as the CiA402 state machine, motor enable/disable, and motion control.

### 5.2 Preconditions

- All Layer 1 and Layer 2 tests have passed
- The motor is correctly wired
- The emergency stop button is ready

### 5.3 Test Cases

#### TC-L3-001: Read Drive State

| Item | Content |
|------|------|
| **Test Purpose** | Verify the status word parsing functionality |
| **Test Steps** | Read and parse the status word |
| **Expected Result** | The drive state is correctly identified |

```python
from servo_service.modbus_rtu import ModbusClient
from servo_service.motor_control import Motor, DriveState

def test_read_drive_state():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        motor = Motor(modbus_client=client, slave_id=3)

        state = motor.get_state()
        print(f"Drive state: {state.value}")

        # Verify state validity
        assert state in DriveState, f"Invalid state: {state}"

        # After power-on, the state is usually SWITCH_ON_DISABLED
        print(f"State name: {state.name}")

    finally:
        client.disconnect()
```

#### TC-L3-002: Read Full Motor Status

| Item | Content |
|------|------|
| **Test Purpose** | Verify full status reading |
| **Test Steps** | Get the MotorStatus object |
| **Expected Result** | Valid status data is returned |

```python
def test_read_motor_status():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        motor = Motor(modbus_client=client, slave_id=3)
        status = motor.get_status()

        print("=== Motor Status ===")
        print(f"  Drive state: {status.state.value}")
        print(f"  Status word: 0x{status.status_word:04X}")
        print(f"  Current position: {status.position} pulses")
        print(f"  Current velocity: {status.velocity}")
        print(f"  Current torque: {status.torque}")
        print(f"  Operation mode: {status.operation_mode}")
        print(f"  Target reached: {status.is_target_reached}")
        print(f"  Fault: {status.is_fault}")
        print(f"  Error code: 0x{status.error_code:04X}")

    finally:
        client.disconnect()
```

#### TC-L3-003: Motor Enable

| Item | Content |
|------|------|
| **Test Purpose** | Verify the motor enable procedure |
| **Test Steps** | Perform the enable operation and observe the state transitions |
| **Expected Result** | Successfully enters the OPERATION_ENABLED state |

> **Warning**: After enabling, the motor may lock. Ensure the axis can move freely or that there is sufficient torque.

```python
def test_motor_enable():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        motor = Motor(modbus_client=client, slave_id=3)

        print(f"State before enable: {motor.get_state().value}")

        # Enable the motor
        motor.enable(timeout=5.0)

        state = motor.get_state()
        print(f"State after enable: {state.value}")
        assert state == DriveState.OPERATION_ENABLED

        print("Motor enable test passed")

    finally:
        # Ensure the motor is disabled
        motor.disable()
        client.disconnect()
```

#### TC-L3-004: Motor Disable

| Item | Content |
|------|------|
| **Test Purpose** | Verify the motor disable functionality |
| **Test Steps** | Disable after enabling |
| **Expected Result** | Successfully enters the SWITCHED_ON state |

```python
def test_motor_disable():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        motor = Motor(modbus_client=client, slave_id=3)

        # Enable first
        motor.enable()
        assert motor.get_state() == DriveState.OPERATION_ENABLED

        # Disable
        motor.disable()
        state = motor.get_state()
        print(f"State after disable: {state.value}")
        assert state == DriveState.SWITCHED_ON

    finally:
        client.disconnect()
```

#### TC-L3-005: Quick Stop

| Item | Content |
|------|------|
| **Test Purpose** | Verify the quick stop functionality |
| **Test Steps** | Perform a quick stop after enabling |
| **Expected Result** | Enters the QUICK_STOP_ACTIVE state |

```python
def test_quick_stop():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        motor = Motor(modbus_client=client, slave_id=3)

        motor.enable()
        print("Motor enabled")

        # Quick stop
        motor.quick_stop()

        import time
        time.sleep(0.1)

        state = motor.get_state()
        print(f"State after quick stop: {state.value}")
        # The state may be QUICK_STOP_ACTIVE or SWITCH_ON_DISABLED

    finally:
        client.disconnect()
```

#### TC-L3-006: Fault Reset

| Item | Content |
|------|------|
| **Test Purpose** | Verify the fault reset functionality |
| **Test Steps** | Perform a reset after simulating a fault |
| **Expected Result** | The fault is cleared successfully |

```python
def test_fault_reset():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        motor = Motor(modbus_client=client, slave_id=3)

        state = motor.get_state()
        if state == DriveState.FAULT:
            print("Fault state detected, performing reset")
            motor.fault_reset()

            state = motor.get_state()
            print(f"State after reset: {state.value}")
            assert state != DriveState.FAULT
        else:
            print(f"Current state: {state.value} (no fault, skipping test)")

    finally:
        client.disconnect()
```

#### TC-L3-007: Absolute Position Move

| Item | Content |
|------|------|
| **Test Purpose** | Verify the absolute position move functionality |
| **Test Steps** | Move to a specified position |
| **Expected Result** | The motor moves to the target position |

> **Warning**: Ensure the target position is within the safe range.

```python
def test_absolute_move():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        motor = Motor(modbus_client=client, slave_id=3)

        # Enable
        motor.enable()

        # Set a low speed to ensure safety
        motor.set_profile_velocity(10000)  # Lower speed

        # Read the current position
        start_pos = motor.read_position()
        print(f"Start position: {start_pos}")

        # Move to the target position (small distance test)
        target_pos = start_pos + 1000
        motor.move_absolute(target_pos, wait=True, timeout=10.0)

        # Verify the position
        end_pos = motor.read_position()
        print(f"End position: {end_pos}")

        error = abs(end_pos - target_pos)
        assert error < 10, f"Position error too large: {error}"

    finally:
        motor.disable()
        client.disconnect()
```

#### TC-L3-008: Relative Position Move

| Item | Content |
|------|------|
| **Test Purpose** | Verify the relative position move functionality |
| **Test Steps** | Perform a relative move |
| **Expected Result** | Moves the specified distance |

```python
def test_relative_move():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        motor = Motor(modbus_client=client, slave_id=3)
        motor.enable()
        motor.set_profile_velocity(10000)

        start_pos = motor.read_position()
        print(f"Start position: {start_pos}")

        # Relative move of 500 pulses
        distance = 500
        motor.move_relative(distance, wait=True, timeout=10.0)

        end_pos = motor.read_position()
        print(f"End position: {end_pos}")

        actual_distance = end_pos - start_pos
        error = abs(actual_distance - distance)
        print(f"Actual movement: {actual_distance}, error: {error}")
        assert error < 10

    finally:
        motor.disable()
        client.disconnect()
```

#### TC-L3-009: Velocity Mode Operation

| Item | Content |
|------|------|
| **Test Purpose** | Verify velocity mode (jogging) |
| **Test Steps** | Run at a specified speed for a period, then stop |
| **Expected Result** | The motor runs at the specified speed |

```python
import time

def test_velocity_mode():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        motor = Motor(modbus_client=client, slave_id=3)
        motor.enable()

        # Run at a lower speed
        velocity = 5000  # pulses/s
        motor.run_velocity(velocity)

        print(f"Velocity mode running: {velocity} pulses/s")

        # Run for 1 second
        time.sleep(1.0)

        # Read the actual velocity
        actual_vel = motor.read_velocity()
        print(f"Actual velocity: {actual_vel}")

        # Stop
        motor.stop()
        print("Stopped")

    finally:
        motor.disable()
        client.disconnect()
```

#### TC-L3-010: Homing Operation

| Item | Content |
|------|------|
| **Test Purpose** | Verify the homing functionality |
| **Test Steps** | Perform a homing operation |
| **Expected Result** | Homing completes successfully |

> **Warning**: Homing moves the motor to the mechanical origin. Ensure there are no obstructions within the stroke.

```python
from servo_service.motor_control import HomingMethod

def test_homing():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    try:
        motor = Motor(modbus_client=client, slave_id=3)
        motor.enable()

        # Set homing speeds
        motor.set_homing_speeds(
            high_speed=10000,   # Switch search speed
            low_speed=2000,     # Zero point search speed
            acceleration=5000
        )

        print("Starting homing...")
        motor.home(method=HomingMethod.NEGATIVE_LIMIT_SWITCH, wait=True, timeout=60.0)

        print("Homing complete")
        position = motor.read_position()
        print(f"Position after homing: {position}")

    finally:
        motor.disable()
        client.disconnect()
```

### 5.4 Test Result Record Table

| Case ID | Test Item | Test Date | Result | Notes |
|----------|----------|----------|------|------|
| TC-L3-001 | Read drive state | | □ Pass □ Fail | |
| TC-L3-002 | Read full status | | □ Pass □ Fail | |
| TC-L3-003 | Motor enable | | □ Pass □ Fail | |
| TC-L3-004 | Motor disable | | □ Pass □ Fail | |
| TC-L3-005 | Quick stop | | □ Pass □ Fail | |
| TC-L3-006 | Fault reset | | □ Pass □ Fail | |
| TC-L3-007 | Absolute position move | | □ Pass □ Fail | |
| TC-L3-008 | Relative position move | | □ Pass □ Fail | |
| TC-L3-009 | Velocity mode operation | | □ Pass □ Fail | |
| TC-L3-010 | Homing operation | | □ Pass □ Fail | |

---

## 6. Layer 4: High-Level API Layer Tests

### 6.1 Test Objectives

Verify the ServoService high-level API, including unit conversion, multi-axis management, and safety checks.

### 6.2 Preconditions

- All Layer 1-3 tests have passed
- The stroke range of each axis is understood

### 6.3 Test Cases

#### TC-L4-001: Connection Management

| Item | Content |
|------|------|
| **Test Purpose** | Verify the ServoService connection functionality |
| **Test Steps** | Connect and disconnect the servo system |
| **Expected Result** | The connection state is managed correctly |

```python
from servo_service import ServoService

def test_service_connection():
    service = ServoService()

    assert not service.is_connected

    service.connect(port="/dev/ttyUSB0", baudrate=115200)
    assert service.is_connected
    print("Service connected")

    service.disconnect()
    assert not service.is_connected
    print("Service disconnected")
```

#### TC-L4-002: Context Manager

| Item | Content |
|------|------|
| **Test Purpose** | Verify usage of the with statement |
| **Expected Result** | Automatically disconnects on exit |

```python
def test_context_manager():
    with ServoService(port="/dev/ttyUSB0") as service:
        assert service.is_connected
        print(f"Connection state: {service}")

    # Should automatically disconnect after exit
    print("Automatically disconnected")
```

#### TC-L4-003: Axis Selection

| Item | Content |
|------|------|
| **Test Purpose** | Verify the multi-axis selection functionality |
| **Test Steps** | Switch between different axes and verify |
| **Expected Result** | The current axis switches correctly |

```python
from servo_service import AxisName

def test_axis_selection():
    with ServoService(port="/dev/ttyUSB0") as service:
        # Default is the Z axis
        assert service.current_axis == AxisName.Z

        # Switch to the X axis
        service.current_axis = AxisName.X
        assert service.current_axis == AxisName.X

        # Switch to the Y axis
        service.current_axis = AxisName.Y
        assert service.current_axis == AxisName.Y

        print("Axis selection test passed")
```

#### TC-L4-004: Get Axis Status

| Item | Content |
|------|------|
| **Test Purpose** | Verify axis status retrieval |
| **Expected Result** | Correct status data is returned |

```python
def test_axis_status():
    with ServoService(port="/dev/ttyUSB0") as service:
        # Get the status of all axes
        all_status = service.get_all_axis_status()

        for axis, status in all_status.items():
            print(f"=== {axis.value} axis ===")
            print(f"  Connected: {status.connected}")
            print(f"  State: {status.state.value}")
            print(f"  Position: {status.position_mm:.3f} mm")
            print(f"  Velocity: {status.velocity_mm_s:.3f} mm/s")
            print(f"  Enabled: {status.is_enabled}")
            print(f"  Fault: {status.is_fault}")
```

#### TC-L4-005: Unit Conversion - Position

| Item | Content |
|------|------|
| **Test Purpose** | Verify mm to pulses conversion |
| **Expected Result** | The conversion result is correct |

```python
def test_position_unit_conversion():
    with ServoService(port="/dev/ttyUSB0") as service:
        service.current_axis = AxisName.Z
        config = service.get_axis_config()

        # Test conversion
        test_mm = 10.0
        pulses = config.mm_to_pulses(test_mm)
        back_mm = config.pulses_to_mm(pulses)

        print(f"{test_mm} mm -> {pulses} pulses -> {back_mm} mm")

        assert abs(back_mm - test_mm) < 0.001, "Conversion error too large"
```

#### TC-L4-006: Move to Position (mm)

| Item | Content |
|------|------|
| **Test Purpose** | Verify movement in units of mm |
| **Expected Result** | Moves to the correct position |

```python
def test_move_to_mm():
    with ServoService(port="/dev/ttyUSB0") as service:
        service.current_axis = AxisName.Z
        service.enable()

        # Get the current position
        start_pos = service.get_position()
        print(f"Start position: {start_pos:.3f} mm")

        # Move 5mm
        target_pos = start_pos + 5.0
        service.move_to(target_pos, velocity_mm_s=50.0)

        end_pos = service.get_position()
        print(f"End position: {end_pos:.3f} mm")

        error = abs(end_pos - target_pos)
        print(f"Position error: {error:.3f} mm")
        assert error < 0.1, f"Position error too large: {error}"

        service.disable()
```

#### TC-L4-007: Relative Move (mm)

| Item | Content |
|------|------|
| **Test Purpose** | Verify relative movement in units of mm |
| **Expected Result** | Moves the correct distance |

```python
def test_move_by_mm():
    with ServoService(port="/dev/ttyUSB0") as service:
        service.current_axis = AxisName.Z
        service.enable()

        start_pos = service.get_position()

        # Relative move of 3mm
        distance = 3.0
        service.move_by(distance, velocity_mm_s=50.0)

        end_pos = service.get_position()
        actual_distance = end_pos - start_pos

        print(f"Target distance: {distance} mm, actual distance: {actual_distance:.3f} mm")
        assert abs(actual_distance - distance) < 0.1

        service.disable()
```

#### TC-L4-008: Jog Control

| Item | Content |
|------|------|
| **Test Purpose** | Verify the jog functionality |
| **Expected Result** | Runs at the specified speed |

```python
import time

def test_jog():
    with ServoService(port="/dev/ttyUSB0") as service:
        service.current_axis = AxisName.Z
        service.enable()

        # Forward jog
        service.jog(velocity_mm_s=20.0)
        print("Forward jog 20 mm/s")
        time.sleep(0.5)

        # Stop
        service.stop()
        print("Stop")
        time.sleep(0.2)

        # Reverse jog
        service.jog(velocity_mm_s=-20.0)
        print("Reverse jog -20 mm/s")
        time.sleep(0.5)

        service.stop()
        service.disable()
```

#### TC-L4-009: Stroke Limit Check

| Item | Content |
|------|------|
| **Test Purpose** | Verify the software stroke limits |
| **Expected Result** | An error is raised when exceeding the stroke |

```python
def test_stroke_limit():
    with ServoService(port="/dev/ttyUSB0") as service:
        service.current_axis = AxisName.Z
        config = service.get_axis_config()

        print(f"Z-axis stroke: {config.stroke_min} - {config.stroke_max} mm")

        # Try to move to a position outside the range
        try:
            service.enable()
            service.move_to(config.stroke_max + 10.0)
            assert False, "An exception should have been raised"
        except ValueError as e:
            print(f"Stroke limit correctly caught: {e}")
        finally:
            service.disable()
```

#### TC-L4-010: Multi-Axis Operation

| Item | Content |
|------|------|
| **Test Purpose** | Verify multi-axis switching operations |
| **Expected Result** | Each axis is controlled independently and correctly |

```python
def test_multi_axis():
    with ServoService(port="/dev/ttyUSB0") as service:
        # Get the status of all axes
        for axis in [AxisName.X, AxisName.Y, AxisName.Z]:
            service.current_axis = axis
            status = service.get_axis_status()
            print(f"{axis.value} axis: position={status.position_mm:.2f}mm, state={status.state.value}")

        # Enable each axis individually
        for axis in [AxisName.X, AxisName.Y, AxisName.Z]:
            service.enable(axis)
            print(f"{axis.value} axis enabled")

        # Disable all axes
        service.disable_all()
        print("All axes disabled")
```

#### TC-L4-011: Motor Parameter Initialization

| Item | Content |
|------|------|
| **Test Purpose** | Verify the motor parameter initialization functionality |
| **Test Steps** | 1. Connect the motor<br>2. Call initialize_motor_parameters()<br>3. Verify the parameters have been written to the drive |
| **Expected Result** | Homing timeout, DI configuration, and blocking parameters are written correctly |

> **Important**: The homing timeout parameter defaults to 0ms, which causes homing to time out instantly. It must be initialized to a reasonable value (e.g., 60000ms).

```python
def test_motor_initialization():
    with ServoService(port="/dev/ttyUSB0") as service:
        service.current_axis = AxisName.Z

        # Perform initialization
        service.initialize_motor_parameters()

        # Verify parameters
        motor = service.get_motor()
        modbus = service.get_modbus_client()
        slave_id = 3

        # Verify homing timeout (should be 60000ms)
        timeout = modbus.read_register(slave_id, 0x012E)
        print(f"Homing timeout: {timeout}ms")
        assert timeout == 60000, f"Homing timeout error: {timeout}"

        # Verify DI2 (negative limit)
        di2_func = modbus.read_register(slave_id, 0x00D7)
        assert di2_func == 15, f"DI2 function error: {di2_func}"

        # Verify DI3 (positive limit)
        di3_func = modbus.read_register(slave_id, 0x00D9)
        assert di3_func == 14, f"DI3 function error: {di3_func}"

        print("Motor parameter initialization test passed")
```

**Test script:**
```bash
python3 tests/integration/test_motor_initialization.py --axis Z
```

### 6.4 Test Result Record Table

| Case ID | Test Item | Test Date | Result | Notes |
|----------|----------|----------|------|------|
| TC-L4-001 | Connection management | | □ Pass □ Fail | |
| TC-L4-002 | Context manager | | □ Pass □ Fail | |
| TC-L4-003 | Axis selection | | □ Pass □ Fail | |
| TC-L4-004 | Get axis status | | □ Pass □ Fail | |
| TC-L4-005 | Unit conversion | | □ Pass □ Fail | |
| TC-L4-006 | Move to position | | □ Pass □ Fail | |
| TC-L4-007 | Relative move | | □ Pass □ Fail | |
| TC-L4-008 | Jog control | | □ Pass □ Fail | |
| TC-L4-009 | Stroke limit check | | □ Pass □ Fail | |
| TC-L4-010 | Multi-axis operation | | □ Pass □ Fail | |

---

## 7. Layer 5: Application Layer (GUI) Tests

### 7.1 Test Objectives

Verify the functional completeness and user interaction of the PyQt5 GUI application.

### 7.2 Preconditions

- All Layer 1-4 tests have passed
- The display is working normally
- PyQt5 is installed

### 7.3 Test Cases

#### TC-L5-001: Application Startup

| Item | Content |
|------|------|
| **Test Purpose** | Verify that the GUI application can start normally |
| **Test Steps** | Run `python app/main.py` |
| **Expected Result** | The main window displays normally |

```bash
# Startup command
python app/main.py
```

**Checklist:**
- [ ] The main window displays normally
- [ ] The window title is correct
- [ ] All panels load normally
- [ ] No error messages

#### TC-L5-002: Serial Connection Panel

| Test Steps | Expected Result |
|----------|----------|
| 1. View the serial port dropdown list | Displays available serial ports |
| 2. Click the "Refresh" button | Updates the serial port list |
| 3. Select the target serial port | The serial port is selected |
| 4. Select the baud rate | Default 115200 |
| 5. Click the "Connect" button | The state changes to connected |
| 6. Click the "Disconnect" button | The state changes to disconnected |

#### TC-L5-003: Axis Selection Panel

| Test Steps | Expected Result |
|----------|----------|
| 1. View the axis selection area | Displays the X/Y/Z options |
| 2. The Z axis is selected by default | The Z axis is selected |
| 3. Click the X axis | Switches to the X axis, displays X axis information |
| 4. Click the Y axis | Switches to the Y axis, displays Y axis information |
| 5. Check the axis information display | Displays slave address, model, stroke, etc. |

#### TC-L5-004: Status Monitoring Panel

| Test Steps | Expected Result |
|----------|----------|
| 1. View the status after connecting | The status refreshes periodically |
| 2. Check the position display | Displays the current position (mm) |
| 3. Check the velocity display | Displays the current velocity (mm/s) |
| 4. Check the status indicators | Correctly displays enable/fault/homing/target-reached status |
| 5. Check the stroke progress bar | Correctly displays the current position relative to the stroke |

#### TC-L5-005: Motion Control Panel - Enable/Disable

| Test Steps | Expected Result |
|----------|----------|
| 1. Click the "Enable" button | The motor is enabled, the indicator turns green |
| 2. Click the "Disable" button | The motor is disabled, the indicator turns gray |
| 3. Click the "Emergency Stop" button | The motor quickly stops |
| 4. If there is a fault, click "Reset" | The fault is cleared |

#### TC-L5-006: Motion Control Panel - Jog

| Test Steps | Expected Result |
|----------|----------|
| 1. Enable the motor | The motor is enabled |
| 2. Set the jog speed | The speed value is updated |
| 3. Press and hold the "Forward" button | The motor moves forward |
| 4. Release the button | The motor stops |
| 5. Press and hold the "Reverse" button | The motor moves in reverse |
| 6. Release the button | The motor stops |

#### TC-L5-007: Motion Control Panel - Position Move

| Test Steps | Expected Result |
|----------|----------|
| 1. Enter the target position | The position value is accepted |
| 2. Set the move speed | The speed value is updated |
| 3. Click the "Move To" button | The motor moves to the target position |
| 4. Enter the relative distance | The distance value is accepted |
| 5. Click the "Relative Move" button | The motor moves the specified distance |

#### TC-L5-008: Motion Control Panel - Homing

| Test Steps | Expected Result |
|----------|----------|
| 1. Select the homing method | The homing method is selected |
| 2. Click the "Start Homing" button | The motor starts homing |
| 3. Wait for homing to complete | The homing indicator turns green |
| 4. Click the "Set as Origin" button | The current position is set to 0 |

#### TC-L5-009: Parameter Settings Panel

| Test Steps | Expected Result |
|----------|----------|
| 1. Enter the velocity parameter | The parameter value is accepted |
| 2. Enter the acceleration parameter | The parameter value is accepted |
| 3. Enter the deceleration parameter | The parameter value is accepted |
| 4. Click the "Apply" button | The parameters are written to the motor |
| 5. Click the "Read" button | Displays the current parameter values |

#### TC-L5-010: Menu Functions

| Test Steps | Expected Result |
|----------|----------|
| 1. File → Exit | The application exits normally |
| 2. Help → About | Displays the About dialog |

#### TC-L5-011: View Switching

| Test Steps | Expected Result |
|----------|----------|
| 1. Default view | Displays the Motor Control view |
| 2. Click View → Modbus Debug | Switches to the Modbus Debug view |
| 3. Press Ctrl+1 | Switches to the Motor Control view |
| 4. Press Ctrl+2 | Switches to the Modbus Debug view |
| 5. Left panels across both views | The connection panel, axis selection panel, and status panel remain displayed |
| 6. Status bar update | Displays the current view name |

#### TC-L5-012: Modbus Debug Panel - Quick Actions

| Test Steps | Expected Result |
|----------|----------|
| 1. Switch to the Modbus Debug view after connecting the motor | The debug panel is available |
| 2. Click the "Status Word" quick button | Reads and displays the status word value |
| 3. Click the "Position" quick button | Reads and displays the 32-bit position value |
| 4. Click the "Velocity" quick button | Reads and displays the 32-bit velocity value |
| 5. Click the "Error Code" quick button | Reads and displays the error code |
| 6. Change the slave address | Reads the registers of the target slave |

#### TC-L5-013: Modbus Debug Panel - Manual Send

| Test Steps | Expected Result |
|----------|----------|
| 1. Select function code 0x03 (read holding registers) | The function code is selected |
| 2. Enter start address 0x0381 | The address is entered correctly |
| 3. Enter quantity 1 | The quantity is entered correctly |
| 4. View the frame preview | Displays the complete Modbus frame (including CRC) |
| 5. Click the "Send" button | Sends the request and displays the response |
| 6. Select function code 0x06 (write single register) | The function code switches |
| 7. Enter the address and data | Entered correctly |
| 8. Click the "Send" button | Write succeeds and the response is displayed |

#### TC-L5-014: Modbus Debug Panel - Communication Log

| Test Steps | Expected Result |
|----------|----------|
| 1. Perform a read operation | The log displays the TX frame (blue) |
| 2. Receive the response | The log displays the RX frame (green) |
| 3. Send to an invalid address | The log displays the error (red) |
| 4. Click the "Clear" button | The log is cleared |
| 5. Check the timestamps | Each log entry has a timestamp |
| 6. Check the frame parsing | Displays the register names and values |

#### TC-L5-015: Modbus Debug Panel - Statistics

| Test Steps | Expected Result |
|----------|----------|
| 1. Perform multiple read operations | The send count increases |
| 2. Receive responses | The receive count increases |
| 3. Simulate a communication error | The error count increases |
| 4. Check the success rate | Displays the correct success rate percentage |

### 7.4 Test Result Record Table

| Case ID | Test Item | Test Date | Result | Notes |
|----------|----------|----------|------|------|
| TC-L5-001 | Application startup | | □ Pass □ Fail | |
| TC-L5-002 | Serial connection panel | | □ Pass □ Fail | |
| TC-L5-003 | Axis selection panel | | □ Pass □ Fail | |
| TC-L5-004 | Status monitoring panel | | □ Pass □ Fail | |
| TC-L5-005 | Enable/disable | | □ Pass □ Fail | |
| TC-L5-006 | Jog control | | □ Pass □ Fail | |
| TC-L5-007 | Position move | | □ Pass □ Fail | |
| TC-L5-008 | Homing operation | | □ Pass □ Fail | |
| TC-L5-009 | Parameter settings | | □ Pass □ Fail | |
| TC-L5-010 | Menu functions | | □ Pass □ Fail | |
| TC-L5-011 | View switching | | □ Pass □ Fail | |
| TC-L5-012 | Modbus quick actions | | □ Pass □ Fail | |
| TC-L5-013 | Modbus manual send | | □ Pass □ Fail | |
| TC-L5-014 | Modbus communication log | | □ Pass □ Fail | |
| TC-L5-015 | Modbus statistics | | □ Pass □ Fail | |

---

## 8. Integration Tests

### 8.1 Test Objectives

Verify that the interfaces and data flows between the layers are correct.

### 8.2 Test Cases

#### TC-INT-001: Complete Communication Chain

| Item | Content |
|------|------|
| **Test Purpose** | Verify the complete GUI → Service → Motor → Modbus → Serial chain |
| **Test Steps** | Perform operations via the GUI and verify the low-level communication |
| **Expected Result** | Data is correctly passed to the motor |

```python
import logging
logging.basicConfig(level=logging.DEBUG)

# Observe the complete communication chain via DEBUG logging
```

#### TC-INT-002: Multi-Axis Coordination

| Item | Content |
|------|------|
| **Test Purpose** | Verify sequential multi-axis operations |
| **Test Steps** | Operate the X/Y/Z axes in sequence |
| **Expected Result** | Each axis works independently and correctly |

```python
def test_multi_axis_coordination():
    with ServoService(port="/dev/ttyUSB0") as service:
        # Enable each axis in sequence
        for axis in [AxisName.X, AxisName.Y, AxisName.Z]:
            service.enable(axis)

        # Move each axis in sequence
        for axis in [AxisName.X, AxisName.Y, AxisName.Z]:
            service.current_axis = axis
            pos = service.get_position()
            service.move_to(pos + 5.0, velocity_mm_s=50.0)

        # Disable all axes
        service.disable_all()
```

#### TC-INT-003: Exception Recovery

| Item | Content |
|------|------|
| **Test Purpose** | Verify the recovery procedure after a fault |
| **Test Steps** | Trigger a fault → reset → resume operation |
| **Expected Result** | The system recovers normally |

#### TC-INT-004: Connection Interruption Recovery

| Item | Content |
|------|------|
| **Test Purpose** | Verify handling after a communication interruption |
| **Test Steps** | Unplug and replug the USB cable → reconnect |
| **Expected Result** | Disconnection is handled correctly and reconnection is possible |

### 8.3 Test Result Record Table

| Case ID | Test Item | Test Date | Result | Notes |
|----------|----------|----------|------|------|
| TC-INT-001 | Complete communication chain | | □ Pass □ Fail | |
| TC-INT-002 | Multi-axis coordination | | □ Pass □ Fail | |
| TC-INT-003 | Exception recovery | | □ Pass □ Fail | |
| TC-INT-004 | Connection interruption recovery | | □ Pass □ Fail | |

---

## 9. System Tests

### 9.1 Test Objectives

Verify the complete functionality of the system under actual working conditions.

### 9.2 Test Cases

#### TC-SYS-001: Complete Workflow

| Item | Content |
|------|------|
| **Test Purpose** | Verify a typical workflow |
| **Test Steps** | Connect → enable → home → move → disable → disconnect |
| **Expected Result** | The complete workflow executes normally |

```python
def test_complete_workflow():
    """Complete workflow test"""
    with ServoService(port="/dev/ttyUSB0") as service:
        # 1. Enable the Z axis
        service.current_axis = AxisName.Z
        service.enable()
        print("Z axis enabled")

        # 2. Perform homing
        service.home()
        print("Homing complete")

        # 3. Move to multiple positions
        positions = [10.0, 30.0, 20.0, 0.0]
        for pos in positions:
            service.move_to(pos, velocity_mm_s=100.0)
            print(f"Moved to {pos}mm")

        # 4. Disable
        service.disable()
        print("Disabled")
```

#### TC-SYS-002: Long-Running Operation

| Item | Content |
|------|------|
| **Test Purpose** | Verify system stability |
| **Test Steps** | Run continuously for 1 hour, repeatedly performing moves |
| **Expected Result** | No errors, no memory leaks |

```python
import time

def test_long_running():
    """Long-running operation test"""
    with ServoService(port="/dev/ttyUSB0") as service:
        service.enable()
        service.home()

        start_time = time.time()
        cycle_count = 0

        while time.time() - start_time < 3600:  # 1 hour
            # Back-and-forth movement
            service.move_to(10.0, velocity_mm_s=100.0)
            service.move_to(0.0, velocity_mm_s=100.0)

            cycle_count += 1
            if cycle_count % 100 == 0:
                print(f"Completed {cycle_count} cycles")

        print(f"Test complete, {cycle_count} cycles total")
        service.disable()
```

#### TC-SYS-003: Boundary Conditions

| Item | Content |
|------|------|
| **Test Purpose** | Verify stroke boundary behavior |
| **Test Steps** | Move to the stroke boundary positions |
| **Expected Result** | The boundary positions are reachable and the limits work normally |

#### TC-SYS-004: Emergency Stop Functionality

| Item | Content |
|------|------|
| **Test Purpose** | Verify the emergency stop response |
| **Test Steps** | Trigger the emergency stop during motion |
| **Expected Result** | Stops immediately and can recover |

### 9.3 Test Result Record Table

| Case ID | Test Item | Test Date | Result | Notes |
|----------|----------|----------|------|------|
| TC-SYS-001 | Complete workflow | | □ Pass □ Fail | |
| TC-SYS-002 | Long-running operation | | □ Pass □ Fail | |
| TC-SYS-003 | Boundary conditions | | □ Pass □ Fail | |
| TC-SYS-004 | Emergency stop functionality | | □ Pass □ Fail | |

---

## 10. Performance Tests

### 10.1 Test Objectives

Verify that the system performance metrics meet the requirements.

### 10.2 Test Cases

#### TC-PERF-001: Communication Response Time

| Item | Content |
|------|------|
| **Test Purpose** | Measure the Modbus request-response time |
| **Test Method** | Send 1000 read requests and measure the response times |
| **Acceptance Criterion** | Average response time < 10ms |

```python
import time
import statistics

def test_response_time():
    client = ModbusClient(timeout=0.5)
    client.connect(port="/dev/ttyUSB0", baudrate=115200)

    times = []
    for i in range(1000):
        start = time.perf_counter()
        client.read_holding_registers(3, 0x0381, 1)
        end = time.perf_counter()
        times.append((end - start) * 1000)  # Convert to milliseconds

    print(f"Average response time: {statistics.mean(times):.2f} ms")
    print(f"Minimum response time: {min(times):.2f} ms")
    print(f"Maximum response time: {max(times):.2f} ms")
    print(f"Standard deviation: {statistics.stdev(times):.2f} ms")

    client.disconnect()
```

#### TC-PERF-002: Status Update Rate

| Item | Content |
|------|------|
| **Test Purpose** | Measure the status read rate |
| **Test Method** | Continuously read the status and measure the rate |
| **Acceptance Criterion** | Status update > 50Hz |

```python
def test_status_update_rate():
    with ServoService(port="/dev/ttyUSB0") as service:
        start = time.perf_counter()
        count = 0

        while time.perf_counter() - start < 10:  # Test for 10 seconds
            service.get_axis_status()
            count += 1

        rate = count / 10
        print(f"Status update rate: {rate:.1f} Hz")
        assert rate > 50, f"Update rate too low: {rate}"
```

#### TC-PERF-003: Positioning Accuracy

| Item | Content |
|------|------|
| **Test Purpose** | Measure positioning accuracy |
| **Test Method** | Move to multiple positions and measure the errors |
| **Acceptance Criterion** | Positioning accuracy < 0.02mm |

```python
def test_positioning_accuracy():
    with ServoService(port="/dev/ttyUSB0") as service:
        service.enable()
        service.home()

        errors = []
        targets = [10.0, 20.0, 30.0, 40.0, 50.0]

        for target in targets:
            service.move_to(target, velocity_mm_s=50.0)
            time.sleep(0.5)  # Wait for settling
            actual = service.get_position()
            error = abs(actual - target)
            errors.append(error)
            print(f"Target: {target}mm, actual: {actual:.4f}mm, error: {error:.4f}mm")

        max_error = max(errors)
        avg_error = sum(errors) / len(errors)
        print(f"Maximum error: {max_error:.4f}mm, average error: {avg_error:.4f}mm")

        service.disable()
```

#### TC-PERF-004: Repeatability

| Item | Content |
|------|------|
| **Test Purpose** | Measure repeatability |
| **Test Method** | Repeatedly move to the same position and measure the deviation |
| **Acceptance Criterion** | Repeatability < 0.01mm |

```python
def test_repeat_accuracy():
    with ServoService(port="/dev/ttyUSB0") as service:
        service.enable()
        service.home()

        target = 25.0
        positions = []

        for i in range(20):
            service.move_to(0.0, velocity_mm_s=100.0)
            service.move_to(target, velocity_mm_s=100.0)
            time.sleep(0.2)
            positions.append(service.get_position())

        mean_pos = statistics.mean(positions)
        std_dev = statistics.stdev(positions)

        print(f"Average position: {mean_pos:.4f}mm")
        print(f"Standard deviation: {std_dev:.4f}mm")
        print(f"Repeatability (3σ): {3*std_dev:.4f}mm")

        service.disable()
```

### 10.3 Test Result Record Table

| Case ID | Test Item | Test Date | Measured Value | Acceptance Criterion | Result |
|----------|----------|----------|--------|----------|------|
| TC-PERF-001 | Communication response time | | ms | < 10ms | □ Pass □ Fail |
| TC-PERF-002 | Status update rate | | Hz | > 50Hz | □ Pass □ Fail |
| TC-PERF-003 | Positioning accuracy | | mm | < 0.02mm | □ Pass □ Fail |
| TC-PERF-004 | Repeatability | | mm | < 0.01mm | □ Pass □ Fail |

---

## 11. Safety Tests

### 11.1 Test Objectives

Verify the system safety protection mechanisms.

### 11.2 Test Cases

#### TC-SAF-001: Software Stroke Limits

| Item | Content |
|------|------|
| **Test Purpose** | Verify the software limit functionality |
| **Test Steps** | Attempt to move beyond the stroke |
| **Expected Result** | Over-limit move commands are rejected |

#### TC-SAF-002: Emergency Stop Functionality

| Item | Content |
|------|------|
| **Test Purpose** | Verify the emergency stop response |
| **Test Steps** | Trigger the emergency stop during high-speed motion |
| **Expected Result** | Stops immediately, using maximum deceleration |

#### TC-SAF-003: Fault Protection

| Item | Content |
|------|------|
| **Test Purpose** | Verify fault detection and protection |
| **Test Steps** | Simulate faults such as overload and encoder disconnection |
| **Expected Result** | Correctly detects and enters the protection state |

#### TC-SAF-004: Power-Loss Protection (Z axis)

| Item | Content |
|------|------|
| **Test Purpose** | Verify the Z-axis brake functionality |
| **Test Steps** | Check whether the Z axis drops after power-off |
| **Expected Result** | The brake engages and the Z axis holds its position |

### 11.3 Test Result Record Table

| Case ID | Test Item | Test Date | Result | Notes |
|----------|----------|----------|------|------|
| TC-SAF-001 | Software stroke limits | | □ Pass □ Fail | |
| TC-SAF-002 | Emergency stop functionality | | □ Pass □ Fail | |
| TC-SAF-003 | Fault protection | | □ Pass □ Fail | |
| TC-SAF-004 | Power-loss protection | | □ Pass □ Fail | |

---

## 12. Test Checklist

### 12.1 Pre-Test Preparation

- [ ] Hardware is connected correctly
- [ ] Power supply is normal (24V DC)
- [ ] The emergency stop button is functioning correctly
- [ ] The USB-RS485 converter is connected
- [ ] There are no obstructions within the range of motion
- [ ] All dependency packages are installed
- [ ] Correct serial port permissions are configured

### 12.2 Test Progress by Layer

| Layer | Test Item | Total | Pass | Fail | Progress |
|------|----------|------|------|------|------|
| Layer 1 | Serial communication | 6 | | | % |
| Layer 2 | Modbus RTU | 7 | | | % |
| Layer 3 | Motor control | 10 | | | % |
| Layer 4 | High-level API | 10 | | | % |
| Layer 5 | GUI application | 15 | | | % |
| Integration tests | | 4 | | | % |
| System tests | | 4 | | | % |
| Performance tests | | 4 | | | % |
| Safety tests | | 4 | | | % |
| **Total** | | **64** | | | **%** |

### 12.3 Test Completion Criteria

1. **Layer 1-4**: 100% of all cases pass
2. **Layer 5 (GUI)**: 100% of all cases pass
3. **Integration tests**: 100% of all cases pass
4. **System tests**: 100% of all cases pass
5. **Performance tests**: All metrics meet the criteria
6. **Safety tests**: All protection mechanisms work normally

### 12.4 Test Report Template

```markdown
# Test Report

## Summary Information
- Test date:
- Tester:
- Software version:
- Hardware configuration:

## Test Result Summary
- Total test cases: 59
- Passed:
- Failed:
- Skipped:

## Issue Log
| ID | Description | Severity | Status |
|------|------|----------|------|
| | | | |

## Conclusions and Recommendations

```

---

## Appendix

### A. Test Script Run Commands

```bash
# Run a single test
python -c "from tests.integration.test_xxx import test_xxx; test_xxx()"

# Run pytest tests
pytest tests/ -v

# Run tests with logging
python -c "import logging; logging.basicConfig(level=logging.DEBUG); from tests.integration.test_xxx import test_xxx; test_xxx()"
```

### B. Common Troubleshooting

| Issue | Possible Cause | Solution |
|------|----------|----------|
| Cannot open the serial port | Insufficient permissions | `sudo chmod 666 /dev/ttyUSB0` |
| Communication timeout | Baud rate mismatch | Confirm that 115200 is used |
| No response | Wrong slave address | Confirm X=1, Y=2, Z=3 |
| Enable fails | The motor has a fault | Check the error code and reset |

### C. Reference Documents

- [NiMotion Modbus Communication Manual](../documents/README.md)
- [XYG321-A 3-Axis Platform Datasheet](../documents/XYG321-A_Stage_Datasheet.pdf)
- [CiA402 Standard Reference](https://www.can-cia.org/can-knowledge/)
- [Modbus RTU Protocol Specification](https://modbus.org/)

---

*End of Document*
