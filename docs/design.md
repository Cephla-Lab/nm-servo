# Motor Control System Software Design Document

## Document Information

| Item | Content |
|------|------|
| Project Name | NiMotion Servo Motor Control System |
| Document Version | 1.0 |
| Creation Date | 2026-01-09 |
| Based on Requirements | requirements.md v1.1 |

---

## Table of Contents

1. [System Architecture Design](#1-system-architecture-design)
2. [Layer 1: Serial Communication Layer Design](#2-layer-1-serial-communication-layer-design)
3. [Layer 2: Modbus Protocol Layer Design](#3-layer-2-modbus-protocol-layer-design)
4. [Layer 3: Motor Control Layer Design](#4-layer-3-motor-control-layer-design)
5. [Layer 4: High-Level API Layer Design](#5-layer-4-high-level-api-layer-design)
6. [Layer 5: Application Layer Design](#6-layer-5-application-layer-design)
7. [Data Structure Design](#7-data-structure-design)
8. [State Machine Design](#8-state-machine-design)
9. [Error Handling Design](#9-error-handling-design)
10. [Thread Model Design](#10-thread-model-design)
11. [Configuration Management Design](#11-configuration-management-design)

---

## 1. System Architecture Design

### 1.1 Overall Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              Layer 5: Application Layer                          │
│  ┌─────────────────────────────────────────────────────────────────────────────┐│
│  │                              MainWindow                                      ││
│  │  ┌─────────────────────┐ ┌─────────────────────┐ ┌─────────────────────┐    ││
│  │  │  MotorControlView   │ │   ModbusDebugView   │ │  RegisterConfigView │    ││
│  │  │ ┌───────┐ ┌───────┐ │ │ ┌───────┐ ┌───────┐ │ │ ┌─────────────────┐ │    ││
│  │  │ │AxisSel│ │Status │ │ │ │Send   │ │Log    │ │ │ │ RegisterTables  │ │    ││
│  │  │ ├───────┤ ├───────┤ │ │ ├───────┤ ├───────┤ │ │ │ (6 categories)  │ │    ││
│  │  │ │JogPnl │ │Param  │ │ │ │Quick  │ │Stats  │ │ │ ├─────────────────┤ │    ││
│  │  │ ├───────┤ ├───────┤ │ │ └───────┘ └───────┘ │ │ │ Read/Write/Save │ │    ││
│  │  │ │Plot   │ │Homing │ │ │                     │ │ └─────────────────┘ │    ││
│  │  │ └───────┘ └───────┘ │ │                     │ │                     │    ││
│  │  └─────────────────────┘ └─────────────────────┘ └─────────────────────┘    ││
│  └─────────────────────────────────────────────────────────────────────────────┘│
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                 │
│    ┌─────────────────────────────────────────────────────────────────────────┐  │
│    │                         ServoService (Service Module)                    │  │
│    │  ┌───────────────────────────────────────────────────────────────────┐  │  │
│    │  │                    Layer 4: High-Level API Layer                   │  │  │
│    │  │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────────┐  │  │  │
│    │  │  │  Motor  │ │ Motion  │ │ Homing  │ │  Limits │ │ AxisConfig  │  │  │  │
│    │  │  └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘ └──────┬──────┘  │  │  │
│    │  └───────┼───────────┼───────────┼───────────┼─────────────┼─────────┘  │  │
│    │  ┌───────┴───────────┴───────────┴───────────┴─────────────┴─────────┐  │  │
│    │  │                    Layer 3: Motor Control Layer                    │  │  │
│    │  │  ┌───────────────┐ ┌───────────────┐ ┌───────────────────────────┐│  │  │
│    │  │  │MotorController│ │ StateMachine  │ │      Registers            ││  │  │
│    │  │  └───────┬───────┘ └───────┬───────┘ └─────────────┬─────────────┘│  │  │
│    │  └──────────┼─────────────────┼───────────────────────┼──────────────┘  │  │
│    │  ┌──────────┴─────────────────┴───────────────────────┴──────────────┐  │  │
│    │  │                    Layer 2: Modbus Protocol Layer                  │  │  │
│    │  │  ┌───────────────┐ ┌───────────────┐ ┌───────────────────────────┐│  │  │
│    │  │  │ ModbusClient  │ │ FrameBuilder  │ │      FrameParser          ││  │  │
│    │  │  └───────┬───────┘ └───────────────┘ └───────────────────────────┘│  │  │
│    │  └──────────┼────────────────────────────────────────────────────────┘  │  │
│    │  ┌──────────┴────────────────────────────────────────────────────────┐  │  │
│    │  │                    Layer 1: Serial Communication Layer             │  │  │
│    │  │  ┌───────────────┐ ┌───────────────┐                              │  │  │
│    │  │  │  SerialPort   │ │  PortScanner  │                              │  │  │
│    │  │  └───────────────┘ └───────────────┘                              │  │  │
│    │  └───────────────────────────────────────────────────────────────────┘  │  │
│    └─────────────────────────────────────────────────────────────────────────┘  │
│                                                                                 │
└─────────────────────────────────────────────────────────────────────────────────┘
                                        │
                                        ▼
                              ┌───────────────────┐
                              │   USB-to-Serial   │
                              │     RS-485        │
                              └─────────┬─────────┘
                                        │
                    ┌───────────────────┼───────────────────┐
                    ▼                   ▼                   ▼
              ┌───────────┐       ┌───────────┐       ┌───────────┐
              │  X Axis   │       │  Y Axis   │       │  Z Axis   │
              │ Slave: 1  │       │ Slave: 2  │       │ Slave: 3  │
              │ CFG8/200W │       │ CFG5/100W │       │ CFG4/100W │
              └───────────┘       └───────────┘       └───────────┘
```

### 1.2 Module Dependencies

```
┌─────────────────────────────────────────────────────────────────┐
│                          app (Layer 5)                          │
│                               │                                 │
│                               ▼                                 │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                    ServoService                          │   │
│  │  ┌─────────────────────────────────────────────────────┐│   │
│  │  │              high_level_api (Layer 4)               ││   │
│  │  │                        │                            ││   │
│  │  │                        ▼                            ││   │
│  │  │  ┌─────────────────────────────────────────────┐   ││   │
│  │  │  │           motor_control (Layer 3)           │   ││   │
│  │  │  │                     │                       │   ││   │
│  │  │  │                     ▼                       │   ││   │
│  │  │  │  ┌─────────────────────────────────────┐   │   ││   │
│  │  │  │  │         modbus_rtu (Layer 2)        │   │   ││   │
│  │  │  │  │                  │                  │   │   ││   │
│  │  │  │  │                  ▼                  │   │   ││   │
│  │  │  │  │  ┌─────────────────────────────┐   │   │   ││   │
│  │  │  │  │  │    serial_comm (Layer 1)    │   │   │   ││   │
│  │  │  │  │  └─────────────────────────────┘   │   │   ││   │
│  │  │  │  └─────────────────────────────────────┘   │   ││   │
│  │  │  └─────────────────────────────────────────────┘   ││   │
│  │  └─────────────────────────────────────────────────────┘│   │
│  └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

### 1.3 Data Flow Diagram

```
┌──────────────┐   User Action    ┌──────────────┐
│    User      │ ───────────────▶ │ Application  │
│  Interface   │                  │    Layer     │
│  (Layer 5)   │ ◀─────────────── │  (Layer 5)   │
└──────────────┘  Status Update   └──────┬───────┘
                                         │
                                     API Call
                                         │
                                         ▼
                                  ┌──────────────┐
                                  │ High-Level   │
                                  │    API       │
                                  │  (Layer 4)   │
                                  └──────┬───────┘
                                         │
                                Register Operation
                                         │
                                         ▼
                                  ┌──────────────┐
                                  │ Motor        │
                                  │ Control      │
                                  │  (Layer 3)   │
                                  └──────┬───────┘
                                         │
                                  Modbus Request
                                         │
                                         ▼
                                  ┌──────────────┐
                                  │   Modbus     │
                                  │   Protocol   │
                                  │  (Layer 2)   │
                                  └──────┬───────┘
                                         │
                                    Serial Data
                                         │
                                         ▼
                                  ┌──────────────┐
                                  │   Serial     │
                                  │ Communication│
                                  │  (Layer 1)   │
                                  └──────┬───────┘
                                         │
                                    RS-485
                                         │
                                         ▼
                                  ┌──────────────┐
                                  │ Servo Driver │
                                  │  (X/Y/Z axis)│
                                  └──────────────┘
```

---

## 2. Layer 1: Serial Communication Layer Design

### 2.1 Module Structure

```
serial_comm/
├── __init__.py
├── serial_port.py      # Serial port operations class
├── port_scanner.py     # Port scanning class
└── exceptions.py       # Exception definitions
```

### 2.2 Class Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                         SerialPort                               │
├─────────────────────────────────────────────────────────────────┤
│ - _port: serial.Serial                                          │
│ - _port_name: str                                                │
│ - _baudrate: int                                                 │
│ - _timeout: float                                                │
│ - _is_open: bool                                                 │
│ - _lock: threading.Lock                                          │
│ - _read_buffer: bytes                                            │
├─────────────────────────────────────────────────────────────────┤
│ + __init__(port_name: str, baudrate: int, timeout: float)       │
│ + open() -> bool                                                 │
│ + close() -> None                                                │
│ + is_open() -> bool                                              │
│ + write(data: bytes) -> int                                      │
│ + read(size: int) -> bytes                                       │
│ + read_until(terminator: bytes, timeout: float) -> bytes        │
│ + flush() -> None                                                │
│ + set_baudrate(baudrate: int) -> None                           │
│ + set_timeout(timeout: float) -> None                           │
│ + get_port_info() -> PortInfo                                   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              │ uses
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                         PortScanner                              │
├─────────────────────────────────────────────────────────────────┤
│ + scan_ports() -> List[PortInfo]                                │
│ + get_available_ports() -> List[str]                            │
│ + is_port_available(port_name: str) -> bool                     │
│ + get_port_description(port_name: str) -> str                   │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                          PortInfo                                │
├─────────────────────────────────────────────────────────────────┤
│ + device: str                                                    │
│ + description: str                                               │
│ + hwid: str                                                      │
│ + vid: int                                                       │
│ + pid: int                                                       │
│ + serial_number: str                                             │
│ + manufacturer: str                                              │
└─────────────────────────────────────────────────────────────────┘
```

### 2.3 SerialPort Detailed Design

```python
class SerialPort:
    """
    Serial communication class

    Features:
    - Thread-safe read/write operations
    - Automatic reconnection mechanism
    - Timeout handling
    - Buffer management
    """

    # Default configuration
    DEFAULT_BAUDRATE = 115200
    DEFAULT_TIMEOUT = 0.1  # 100ms
    DEFAULT_BYTESIZE = serial.EIGHTBITS
    DEFAULT_PARITY = serial.PARITY_NONE
    DEFAULT_STOPBITS = serial.STOPBITS_ONE

    def __init__(self, port_name: str = None,
                 baudrate: int = DEFAULT_BAUDRATE,
                 timeout: float = DEFAULT_TIMEOUT):
        """
        Initialize the serial port

        Args:
            port_name: Serial port name (e.g. '/dev/ttyUSB0', 'COM3')
            baudrate: Baud rate
            timeout: Read timeout (seconds)
        """
        self._port_name = port_name
        self._baudrate = baudrate
        self._timeout = timeout
        self._port: Optional[serial.Serial] = None
        self._is_open = False
        self._lock = threading.RLock()

    def open(self) -> bool:
        """
        Open the serial port

        Returns:
            True on success

        Raises:
            SerialPortError: Failed to open
        """
        with self._lock:
            if self._is_open:
                return True

            try:
                self._port = serial.Serial(
                    port=self._port_name,
                    baudrate=self._baudrate,
                    bytesize=self.DEFAULT_BYTESIZE,
                    parity=self.DEFAULT_PARITY,
                    stopbits=self.DEFAULT_STOPBITS,
                    timeout=self._timeout
                )
                self._is_open = True
                return True
            except serial.SerialException as e:
                raise SerialPortError(f"Failed to open port {self._port_name}: {e}")

    def write(self, data: bytes) -> int:
        """
        Write data

        Args:
            data: Byte data to send

        Returns:
            Number of bytes actually written

        Raises:
            SerialPortError: Write failed
        """
        with self._lock:
            if not self._is_open:
                raise SerialPortError("Port is not open")
            try:
                return self._port.write(data)
            except serial.SerialException as e:
                raise SerialPortError(f"Write failed: {e}")

    def read(self, size: int, timeout: float = None) -> bytes:
        """
        Read a specified number of bytes

        Args:
            size: Number of bytes to read
            timeout: Timeout (None uses the default)

        Returns:
            The data read
        """
        with self._lock:
            if not self._is_open:
                raise SerialPortError("Port is not open")

            if timeout is not None:
                old_timeout = self._port.timeout
                self._port.timeout = timeout

            try:
                data = self._port.read(size)
                return data
            finally:
                if timeout is not None:
                    self._port.timeout = old_timeout
```

### 2.4 Communication Timing

```
Sending a request:
┌─────────┐                              ┌─────────┐
│ Master  │                              │ Slave   │
│(Master) │                              │(Slave)  │
└────┬────┘                              └────┬────┘
     │                                        │
     │  ──────── Request Frame ───────────▶   │
     │  [Addr][Func][Data...][CRC16]         │
     │                                        │
     │         t_response (response wait)     │
     │                                        │
     │  ◀─────── Response Frame ────────────  │
     │  [Addr][Func][Data...][CRC16]         │
     │                                        │
     │         t3.5 (frame interval)          │
     │                                        │
     │  ──────── Next Request Frame ──────▶   │
     │                                        │

Timing requirements:
- t3.5: minimum frame interval = 3.5 × character time
- At 115200bps: t3.5 ≈ 0.3ms
- Response timeout: default 100ms
```

---

## 3. Layer 2: Modbus Protocol Layer Design

### 3.1 Module Structure

```
modbus_rtu/
├── __init__.py
├── modbus_client.py    # Modbus client
├── frame_builder.py    # Frame builder
├── frame_parser.py     # Frame parser
├── crc.py              # CRC validation
├── exceptions.py       # Exception definitions
└── constants.py        # Constant definitions
```

### 3.2 Class Diagram

```
┌───────────────────────────────────────────────────────────────────────────┐
│                              ModbusClient                                  │
├───────────────────────────────────────────────────────────────────────────┤
│ - _serial: SerialPort                                                      │
│ - _frame_builder: FrameBuilder                                             │
│ - _frame_parser: FrameParser                                               │
│ - _timeout: float                                                          │
│ - _retries: int                                                            │
│ - _transaction_lock: threading.Lock                                        │
│ - _statistics: CommunicationStatistics                                     │
├───────────────────────────────────────────────────────────────────────────┤
│ + __init__(serial_port: SerialPort)                                        │
│ + read_holding_registers(slave_id, address, count) -> List[int]           │
│ + read_input_registers(slave_id, address, count) -> List[int]             │
│ + write_single_register(slave_id, address, value) -> bool                 │
│ + write_multiple_registers(slave_id, address, values) -> bool             │
│ + send_raw_frame(frame: bytes) -> bytes                                   │
│ + get_statistics() -> CommunicationStatistics                             │
│ + reset_statistics() -> None                                               │
│ - _execute_transaction(request: bytes) -> bytes                           │
│ - _wait_for_response(expected_length: int) -> bytes                       │
└───────────────────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┼───────────────┐
              │               │               │
              ▼               ▼               ▼
┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐
│  FrameBuilder   │ │  FrameParser    │ │      CRC        │
├─────────────────┤ ├─────────────────┤ ├─────────────────┤
│ + build_read_   │ │ + parse_response│ │ + calculate()   │
│   holding_regs()│ │ + validate_crc()│ │ + verify()      │
│ + build_write_  │ │ + extract_data()│ │ + crc16_table   │
│   single_reg()  │ │ + get_exception │ └─────────────────┘
│ + build_write_  │ │   _code()       │
│   multi_regs()  │ └─────────────────┘
└─────────────────┘
```

### 3.3 Modbus RTU Frame Format

```
Request frame format:
┌──────────┬──────────┬──────────────────────┬──────────┐
│ Slave Addr│ Func Code│      Data Field       │  CRC16   │
│  1 byte  │  1 byte  │      N bytes         │  2 bytes │
└──────────┴──────────┴──────────────────────┴──────────┘

Function code 0x03 (read holding registers):
┌──────────┬──────────┬──────────┬──────────┬──────────┐
│  Addr    │   0x03   │ Start Addr│ Reg Count│   CRC16  │
│  1 byte  │  1 byte  │ 2 bytes  │ 2 bytes  │  2 bytes │
└──────────┴──────────┴──────────┴──────────┴──────────┘

Response frame:
┌──────────┬──────────┬──────────┬──────────────────┬──────────┐
│  Addr    │   0x03   │ Byte Count│   Register Data   │   CRC16  │
│  1 byte  │  1 byte  │  1 byte  │     N bytes      │  2 bytes │
└──────────┴──────────┴──────────┴──────────────────┴──────────┘

Function code 0x06 (write single register):
Request:
┌──────────┬──────────┬──────────┬──────────┬──────────┐
│  Addr    │   0x06   │ Register │  Value   │   CRC16  │
│  1 byte  │  1 byte  │ 2 bytes  │ 2 bytes  │  2 bytes │
└──────────┴──────────┴──────────┴──────────┴──────────┘

Response (echoed back):
┌──────────┬──────────┬──────────┬──────────┬──────────┐
│  Addr    │   0x06   │ Register │  Value   │   CRC16  │
│  1 byte  │  1 byte  │ 2 bytes  │ 2 bytes  │  2 bytes │
└──────────┴──────────┴──────────┴──────────┴──────────┘

Function code 0x10 (write multiple registers):
Request:
┌──────────┬──────────┬──────────┬──────────┬──────────┬───────────┬──────────┐
│  Addr    │   0x10   │ Start Addr│ Reg Count│ Byte Count│ Reg Data │   CRC16  │
│  1 byte  │  1 byte  │ 2 bytes  │ 2 bytes  │  1 byte  │  N bytes  │  2 bytes │
└──────────┴──────────┴──────────┴──────────┴──────────┴───────────┴──────────┘

Response:
┌──────────┬──────────┬──────────┬──────────┬──────────┐
│  Addr    │   0x10   │ Start Addr│ Reg Count│   CRC16  │
│  1 byte  │  1 byte  │ 2 bytes  │ 2 bytes  │  2 bytes │
└──────────┴──────────┴──────────┴──────────┴──────────┘

Exception response:
┌──────────┬──────────┬──────────┬──────────┐
│  Addr    │ Func|0x80│ Exc Code │   CRC16  │
│  1 byte  │  1 byte  │  1 byte  │  2 bytes │
└──────────┴──────────┴──────────┴──────────┘
```

### 3.4 CRC-16 Calculation

```python
class CRC:
    """Modbus RTU CRC-16 calculation"""

    # CRC-16 lookup table (precomputed)
    CRC_TABLE = [
        0x0000, 0xC0C1, 0xC181, 0x0140, 0xC301, 0x03C0, 0x0280, 0xC241,
        0xC601, 0x06C0, 0x0780, 0xC741, 0x0500, 0xC5C1, 0xC481, 0x0440,
        # ... full 256-entry table
    ]

    @classmethod
    def calculate(cls, data: bytes) -> int:
        """
        Calculate CRC-16

        Args:
            data: Data to compute over

        Returns:
            CRC-16 value (low byte first)
        """
        crc = 0xFFFF
        for byte in data:
            crc = (crc >> 8) ^ cls.CRC_TABLE[(crc ^ byte) & 0xFF]
        return crc

    @classmethod
    def verify(cls, frame: bytes) -> bool:
        """
        Verify frame CRC

        Args:
            frame: Complete frame including CRC

        Returns:
            True if CRC is correct
        """
        if len(frame) < 3:
            return False
        data = frame[:-2]
        received_crc = frame[-2] | (frame[-1] << 8)
        calculated_crc = cls.calculate(data)
        return received_crc == calculated_crc

    @classmethod
    def append(cls, data: bytes) -> bytes:
        """
        Append CRC to data

        Args:
            data: Raw data

        Returns:
            Data with CRC appended
        """
        crc = cls.calculate(data)
        return data + bytes([crc & 0xFF, (crc >> 8) & 0xFF])
```

### 3.5 Exception Code Definitions

```python
class ModbusException(IntEnum):
    """Modbus exception codes"""
    ILLEGAL_FUNCTION = 0x01      # Illegal function code
    ILLEGAL_DATA_ADDRESS = 0x02  # Illegal data address
    ILLEGAL_DATA_VALUE = 0x03    # Illegal data value
    SLAVE_DEVICE_FAILURE = 0x04  # Slave device failure
    ACKNOWLEDGE = 0x05           # Acknowledge
    SLAVE_DEVICE_BUSY = 0x06     # Slave device busy
    MEMORY_PARITY_ERROR = 0x08   # Memory parity error
    GATEWAY_PATH_UNAVAILABLE = 0x0A  # Gateway path unavailable
    GATEWAY_TARGET_NO_RESP = 0x0B    # Gateway target device no response
```

---

## 4. Layer 3: Motor Control Layer Design

### 4.1 Module Structure

```
motor_control/
├── __init__.py
├── motor_controller.py  # Low-level motor controller
├── state_machine.py     # CiA402 state machine
├── registers.py         # Register address definitions
├── constants.py         # Constant definitions
└── exceptions.py        # Exception definitions
```

### 4.2 Class Diagram

```
┌───────────────────────────────────────────────────────────────────────────┐
│                           MotorController                                  │
├───────────────────────────────────────────────────────────────────────────┤
│ - _modbus: ModbusClient                                                    │
│ - _slave_id: int                                                           │
│ - _state_machine: StateMachine                                             │
│ - _current_mode: OperationMode                                             │
│ - _status_cache: MotorStatusCache                                          │
├───────────────────────────────────────────────────────────────────────────┤
│ + __init__(modbus: ModbusClient, slave_id: int)                           │
│ + read_control_word() -> int                                               │
│ + write_control_word(value: int) -> bool                                   │
│ + read_status_word() -> int                                                │
│ + read_operation_mode() -> OperationMode                                   │
│ + set_operation_mode(mode: OperationMode) -> bool                         │
│ + read_position() -> int                                                   │
│ + write_target_position(position: int) -> bool                            │
│ + read_velocity() -> int                                                   │
│ + write_target_velocity(velocity: int) -> bool                            │
│ + read_torque() -> int                                                     │
│ + write_target_torque(torque: int) -> bool                                │
│ + read_fault_code() -> int                                                 │
│ + get_state_machine() -> StateMachine                                      │
└───────────────────────────────────────────────────────────────────────────┘
                              │
                              │ uses
                              ▼
┌───────────────────────────────────────────────────────────────────────────┐
│                            StateMachine                                    │
├───────────────────────────────────────────────────────────────────────────┤
│ - _controller: MotorController                                             │
│ - _current_state: CiA402State                                              │
│ - _state_handlers: Dict[CiA402State, Callable]                            │
├───────────────────────────────────────────────────────────────────────────┤
│ + get_current_state() -> CiA402State                                       │
│ + update_state() -> CiA402State                                            │
│ + transition_to(target: CiA402State) -> bool                              │
│ + shutdown() -> bool                                                       │
│ + switch_on() -> bool                                                      │
│ + enable_operation() -> bool                                               │
│ + disable_operation() -> bool                                              │
│ + quick_stop() -> bool                                                     │
│ + fault_reset() -> bool                                                    │
│ - _parse_status_word(status: int) -> CiA402State                          │
│ - _get_control_word_for_transition(target: CiA402State) -> int            │
└───────────────────────────────────────────────────────────────────────────┘
```

### 4.3 Register Address Definitions

```python
class Registers:
    """NiMotion register address definitions"""

    # ==================== Control-related ====================
    CONTROL_WORD = 0x0380          # 6040h - Control word
    STATUS_WORD = 0x0381           # 6041h - Status word
    OPERATION_MODE = 0x03C3        # 6060h - Operation mode setting
    OPERATION_MODE_DISPLAY = 0x03C2  # 6061h - Operation mode display

    # ==================== Position-related ====================
    TARGET_POSITION = 0x03C5       # 607Ah - Target position (32-bit)
    POSITION_ACTUAL = 0x03C8       # 6064h - Actual position (32-bit)
    POSITION_WINDOW = 0x03CB       # 6067h - Position reached window
    POSITION_WINDOW_TIME = 0x03CC  # 6068h - Position reached time

    # ==================== Velocity-related ====================
    TARGET_VELOCITY = 0x03D2       # 60FFh - Target velocity (32-bit)
    VELOCITY_ACTUAL = 0x03D5       # 606Ch - Actual velocity (32-bit)
    PROFILE_VELOCITY = 0x03CD      # 6081h - Profile velocity
    MAX_PROFILE_VELOCITY = 0x03CF  # 607Fh - Max profile velocity

    # ==================== Acceleration/Deceleration-related ====================
    PROFILE_ACCELERATION = 0x03D0  # 6083h - Profile acceleration
    PROFILE_DECELERATION = 0x03D1  # 6084h - Profile deceleration
    QUICK_STOP_DECELERATION = 0x038B  # 6085h - Quick stop deceleration

    # ==================== Torque-related ====================
    TARGET_TORQUE = 0x03DB         # 6071h - Target torque
    TORQUE_ACTUAL = 0x03DC         # 6077h - Actual torque
    MAX_TORQUE = 0x03E0            # 6072h - Max torque

    # ==================== Homing-related ====================
    HOMING_METHOD = 0x03E3         # 6098h - Homing method
    HOMING_SPEED_HIGH = 0x03E4     # 6099h:01 - Homing high speed
    HOMING_SPEED_LOW = 0x03E5      # 6099h:02 - Homing low speed
    HOMING_ACCELERATION = 0x03E6   # 609Ah - Homing acceleration
    HOME_OFFSET = 0x03C7           # 607Ch - Home offset

    # ==================== Fault-related ====================
    FAULT_CODE = 0x0398            # 603Fh - Fault code

    # ==================== DI/DO-related ====================
    DI_FUNCTION_BASE = 0x0400      # 2010h - DI function config base address
    DI_LOGIC_BASE = 0x0410         # 2011h - DI logic config base address
    DI_STATUS = 0x0420             # 60FDh - DI status
    DO_FUNCTION_BASE = 0x0430      # 2020h - DO function config base address
    DO_CONTROL = 0x0440            # 60FEh - DO control

    # ==================== Software limits ====================
    SW_POSITION_LIMIT_MIN = 0x03C9  # 607Dh:01 - Software limit minimum
    SW_POSITION_LIMIT_MAX = 0x03CA  # 607Dh:02 - Software limit maximum

    # ==================== Communication config ====================
    SLAVE_ADDRESS = 0x0230         # 200Ch:02 - Slave address
    BAUDRATE = 0x0231              # 200Ch:03 - Baud rate

    # ==================== Holding brake control ====================
    BRAKE_CONTROL = 0x0450         # Holding brake control register
    BRAKE_STATUS = 0x0451          # Holding brake status register
```

### 4.4 Operation Mode Definitions

```python
class OperationMode(IntEnum):
    """Operation modes"""
    NO_MODE = 0x00
    PROFILE_POSITION = 0x01       # PP - Profile Position Mode
    VELOCITY_MODE = 0x02          # VM - Velocity Mode
    PROFILE_VELOCITY = 0x03       # PV - Profile Velocity Mode
    PROFILE_TORQUE = 0x04         # PT - Profile Torque Mode
    HOMING = 0x06                 # HM - Homing Mode
    INTERPOLATION = 0x07          # IP - Interpolation Mode
    CSP = 0x08                    # CSP - Cyclic Synchronous Position Mode
    CSV = 0x09                    # CSV - Cyclic Synchronous Velocity Mode
    CST = 0x0A                    # CST - Cyclic Synchronous Torque Mode
```

---

## 5. Layer 4: High-Level API Layer Design

### 5.1 Module Structure

```
high_level_api/
├── __init__.py
├── motor.py            # High-level motor interface
├── axis_config.py      # Axis configuration definitions
├── motion.py           # Motion control
├── homing.py           # Homing control
├── io_control.py       # IO control
├── limits.py           # Limit switch configuration
├── brake.py            # Holding brake control
├── parameters.py       # Parameter management
├── events.py           # Event callbacks
└── exceptions.py       # Exception definitions
```

### 5.2 Motor Class Design

```
┌───────────────────────────────────────────────────────────────────────────────┐
│                                   Motor                                        │
├───────────────────────────────────────────────────────────────────────────────┤
│ - _controller: MotorController                                                 │
│ - _axis: Axis                                                                  │
│ - _axis_config: AxisConfig                                                     │
│ - _motion: MotionControl                                                       │
│ - _homing: HomingControl                                                       │
│ - _limits: LimitsControl                                                       │
│ - _brake: BrakeControl                                                         │
│ - _io: IOControl                                                               │
│ - _events: EventManager                                                        │
│ - _status_monitor: StatusMonitor                                               │
├───────────────────────────────────────────────────────────────────────────────┤
│ «Axis Configuration»                                                           │
│ + get_axis() -> Axis                                                           │
│ + get_axis_config() -> AxisConfig                                              │
│ + get_max_velocity() -> float                                                  │
│ + get_stroke_range() -> Tuple[float, float]                                    │
│ + has_brake() -> bool                                                          │
│ + release_brake() -> bool                                                      │
│ + engage_brake() -> bool                                                       │
├───────────────────────────────────────────────────────────────────────────────┤
│ «Enable Control»                                                               │
│ + enable() -> bool                                                             │
│ + disable() -> bool                                                            │
│ + is_enabled() -> bool                                                         │
│ + reset_fault() -> bool                                                        │
│ + emergency_stop() -> bool                                                     │
├───────────────────────────────────────────────────────────────────────────────┤
│ «Motion Control»                                                               │
│ + jog_forward(velocity: int) -> bool                                           │
│ + jog_reverse(velocity: int) -> bool                                           │
│ + stop() -> bool                                                               │
│ + quick_stop() -> bool                                                         │
│ + set_position_mode() -> bool                                                  │
│ + set_velocity_mode() -> bool                                                  │
│ + set_torque_mode() -> bool                                                    │
│ + move_absolute(position, velocity, acceleration) -> bool                      │
│ + move_relative(distance, velocity, acceleration) -> bool                      │
│ + set_velocity(velocity: int) -> bool                                          │
│ + set_torque(torque: int) -> bool                                              │
├───────────────────────────────────────────────────────────────────────────────┤
│ «Homing Control»                                                               │
│ + set_homing_mode() -> bool                                                    │
│ + start_homing(method: int) -> bool                                            │
│ + set_homing_velocity(high: int, low: int) -> bool                            │
│ + is_homing_completed() -> bool                                                │
│ + wait_for_homing_done(timeout: float) -> bool                                 │
├───────────────────────────────────────────────────────────────────────────────┤
│ «Limit Configuration»                                                          │
│ + set_positive_limit_switch(di: int, logic: int) -> bool                      │
│ + set_negative_limit_switch(di: int, logic: int) -> bool                      │
│ + enable_software_limit(min: int, max: int) -> bool                           │
│ + disable_software_limit() -> bool                                             │
├───────────────────────────────────────────────────────────────────────────────┤
│ «Status Query»                                                                 │
│ + get_current_position() -> int                                                │
│ + get_current_velocity() -> int                                                │
│ + get_current_torque() -> int                                                  │
│ + get_status() -> MotorStatus                                                  │
│ + get_fault_code() -> int                                                      │
│ + is_in_position() -> bool                                                     │
│ + is_fault() -> bool                                                           │
│ + is_running() -> bool                                                         │
├───────────────────────────────────────────────────────────────────────────────┤
│ «Event Callbacks»                                                              │
│ + on_position_reached(callback: Callable) -> None                              │
│ + on_fault_occurred(callback: Callable) -> None                                │
│ + on_homing_completed(callback: Callable) -> None                              │
│ + on_limit_triggered(callback: Callable) -> None                               │
└───────────────────────────────────────────────────────────────────────────────┘
```

### 5.3 AxisConfig Design

```python
@dataclass
class AxisConfig:
    """Axis configuration parameters"""
    axis: Axis                    # Axis type (X/Y/Z)
    model: str                    # Model (CFG4/CFG5/CFG8)
    motor_power: int              # Motor power (W)
    has_brake: bool               # Whether a holding brake is present
    ball_screw_lead: float        # Ball screw lead (mm)
    max_velocity: float           # Max velocity (mm/s)
    stroke_min: float             # Minimum stroke (mm)
    stroke_max: float             # Maximum stroke (mm)
    positioning_accuracy: float   # Positioning accuracy (mm)
    repeat_accuracy: float        # Repeatability (mm)
    max_payload_horizontal: float # Max horizontal payload (kg)
    max_payload_vertical: float   # Max vertical payload (kg)
    slave_id: int                 # Default slave address

    def validate_velocity(self, velocity: float) -> float:
        """Validate and clamp velocity to the valid range"""
        return min(abs(velocity), self.max_velocity)

    def validate_position(self, position: float) -> float:
        """Validate and clamp position to the stroke range"""
        return max(self.stroke_min, min(position, self.stroke_max))

    def mm_to_pulse(self, mm: float) -> int:
        """Convert millimeters to pulse count"""
        # Assume encoder resolution is 10000 pulses/rev
        pulses_per_rev = 10000
        pulse = int(mm / self.ball_screw_lead * pulses_per_rev)
        return pulse

    def pulse_to_mm(self, pulse: int) -> float:
        """Convert pulse count to millimeters"""
        pulses_per_rev = 10000
        mm = pulse * self.ball_screw_lead / pulses_per_rev
        return mm


# Predefined axis configurations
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

### 5.4 Enable Flow Design

```
Motor.enable() call flow:

┌─────────────────────┐
│     enable() call    │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐    Yes    ┌─────────────────────┐
│   Already enabled?   │ ────────▶ │     Return True      │
└──────────┬──────────┘           └─────────────────────┘
           │ No
           ▼
┌─────────────────────┐    Yes    ┌─────────────────────┐
│    Fault present?    │ ────────▶ │    Try fault reset   │
└──────────┬──────────┘           └──────────┬──────────┘
           │ No                              │
           │ ◀───────────────────────────────┘
           ▼
┌─────────────────────┐    Yes    ┌─────────────────────┐
│      Has brake?      │ ────────▶ │    Release brake     │
│       (Z axis)       │           └──────────┬──────────┘
└──────────┬──────────┘                       │
           │ No                               │
           │ ◀────────────────────────────────┘
           ▼
┌─────────────────────┐
│  Read current state  │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ State machine        │
│ transition           │
│ ┌─────────────┐      │
│ │ Switch On   │      │
│ │  Disabled   │      │
│ └──────┬──────┘      │
│        ▼             │
│ ┌─────────────┐      │
│ │ Ready to    │      │◀── Write 0x0006 (Shutdown)
│ │ Switch On   │      │
│ └──────┬──────┘      │
│        ▼             │
│ ┌─────────────┐      │
│ │ Switched On │      │◀── Write 0x0007 (Switch On)
│ └──────┬──────┘      │
│        ▼             │
│ ┌─────────────┐      │
│ │ Operation   │      │◀── Write 0x000F (Enable Operation)
│ │  Enabled    │      │
│ └─────────────┘      │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Verify enable state  │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│    Return result     │
└─────────────────────┘
```

### 5.5 Position Motion Flow Design

```
Motor.move_absolute() call flow:

┌─────────────────────┐
│ move_absolute() call │
│ position, velocity   │
│ acceleration         │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐     No     ┌─────────────────┐
│   Already enabled?   │ ─────────▶ │  Return False   │
└──────────┬──────────┘            │ (enable first)  │
           │ Yes                    └─────────────────┘
           ▼
┌─────────────────────┐
│ Validate parameters  │
│ - position in stroke │
│ - velocity <= max    │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐     No     ┌─────────────────┐
│ Current mode = PP?   │ ─────────▶ │ Switch to PP    │
└──────────┬──────────┘            └────────┬────────┘
           │ Yes                            │
           │ ◀───────────────────────────────┘
           ▼
┌─────────────────────┐
│ Write motion params  │
│  1. Profile velocity │
│  2. Profile accel    │
│  3. Profile decel    │
│  4. Target position  │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Set control word     │
│ Bit4=1 (new setpoint)│
│ Bit5=0 (immediate)   │
│ Bit6=0 (absolute)    │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Wait for Bit12=1     │
│ (setpoint ack)       │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Clear Bit4           │
│ (ready for next move)│
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│    Return True       │
└─────────────────────┘
```

---

## 6. Layer 5: Application Layer Design

### 6.1 Module Structure

```
app/
├── __init__.py
├── main.py                 # Main program entry point
├── main_window.py          # Main window (supports view switching)
└── widgets/
    ├── __init__.py
    ├── connection_panel.py     # Serial connection panel
    ├── axis_panel.py           # Axis selection panel
    ├── status_panel.py         # Status monitoring panel
    ├── motion_panel.py         # Motion control panel (enable, jog, position move, homing)
    ├── parameter_panel.py      # Parameter settings panel
    ├── modbus_debug_panel.py   # Modbus debug panel
    └── register_config_panel.py  # Register configuration panel
```

**View switching mechanism:**
- Uses QStackedWidget to switch between three views
- Switch via the "View" menu or keyboard shortcuts (Ctrl+1/Ctrl+2/Ctrl+3)
- The left panel (connection, axis selection, status) is shared across all views

### 6.2 Main Window Class Diagram

```
┌───────────────────────────────────────────────────────────────────────────────┐
│                                 MainWindow                                     │
├───────────────────────────────────────────────────────────────────────────────┤
│ - _service: ServoService                                                       │
│ - _view_stack: QStackedWidget          # View switching container              │
│ - _current_view: int                   # Current view index                    │
│ - _status_timer: QTimer                # Status update timer                    │
│ - _statusbar: QStatusBar                                                       │
├───────────────────────────────────────────────────────────────────────────────┤
│ Left panel (shared):                                                           │
│ - _connection_panel: ConnectionPanel   # Serial connection panel              │
│ - _axis_panel: AxisPanel               # Axis selection panel                 │
│ - _status_panel: StatusPanel           # Status monitoring panel              │
├───────────────────────────────────────────────────────────────────────────────┤
│ Motor Control view (VIEW_MOTOR_CONTROL = 0):                                   │
│ - _motion_panel: MotionPanel           # Motion control panel                 │
│ - _parameter_panel: ParameterPanel     # Parameter settings panel             │
├───────────────────────────────────────────────────────────────────────────────┤
│ Modbus Debug view (VIEW_MODBUS_DEBUG = 1):                                     │
│ - _modbus_debug_panel: ModbusDebugPanel  # Modbus debug panel                 │
├───────────────────────────────────────────────────────────────────────────────┤
│ Register Config view (VIEW_REGISTER_CONFIG = 2):                               │
│ - _register_config_panel: RegisterConfigPanel  # Register config panel        │
├───────────────────────────────────────────────────────────────────────────────┤
│ + _init_ui() -> None                                                           │
│ + _init_menu() -> None                                                         │
│ + _switch_view(view_index: int) -> None  # View switching                     │
│ + _on_connected() -> None                                                      │
│ + _on_disconnected() -> None                                                   │
│ + pause_status_timer() -> None           # Pause status update (avoid conflict)│
│ + resume_status_timer() -> None          # Resume status update               │
│ + closeEvent(event: QCloseEvent) -> None                                       │
└───────────────────────────────────────────────────────────────────────────────┘

UI Layout:
┌─────────────────────────────────────────────────────────────────────────────┐
│ Menu bar: File | View | Connect | Control | Help                            │
├────────────────────┬────────────────────────────────────────────────────────┤
│ Left panel (fixed) │ Right panel (QStackedWidget)                            │
│                    │                                                        │
│ ┌────────────────┐ │ View 1: Motor Control (Ctrl+1)                          │
│ │Connection panel│ │ ┌────────────────────────────────────────────────────┐ │
│ │[Port] [Connect]│ │ │ Motion control panel                               │ │
│ └────────────────┘ │ │ [Enable] [Disable] [Stop] [E-Stop]                 │ │
│                    │ │ [Jog Fwd] [Jog Rev]                                │ │
│ ┌────────────────┐ │ │ [Target Pos] [Move To] [Move Rel]                  │ │
│ │Axis panel      │ │ │ [Homing Method] [Start Homing]                     │ │
│ │(X) (Y) (Z)     │ │ └────────────────────────────────────────────────────┘ │
│ └────────────────┘ │ ┌────────────────────────────────────────────────────┐ │
│                    │ │ Parameter panel                                    │ │
│ ┌────────────────┐ │ │ [Velocity] [Accel] [Decel] [Apply] [Read]          │ │
│ │Status panel    │ │ └────────────────────────────────────────────────────┘ │
│ │Position: xxx mm│ │                                                        │
│ │Speed: xxx mm/s │ │ View 2: Modbus Debug (Ctrl+2)                           │
│ │State: xxx      │ │ ┌────────────────────────────────────────────────────┐ │
│ │[■En][■Fault]   │ │ │ [Quick] [Status] [Pos] [Vel] [ErrCode]             │ │
│ └────────────────┘ │ │ [Manual Send] Func/Addr/Count [Send]               │ │
│                    │ │ [Comm Log] TX/RX frame display                     │ │
│                    │ │ [Stats] TX:xx RX:xx Err:xx Success:xx%             │ │
│                    │ └────────────────────────────────────────────────────┘ │
│                    │                                                        │
│                    │ View 3: Register Config (Ctrl+3)                        │
│                    │ ┌────────────────────────────────────────────────────┐ │
│                    │ │ [Tabs] Core|Position|Velocity|Homing|DI|Encoder    │ │
│                    │ │ [Register List] Address|Name|Value|Description     │ │
│                    │ │ [Actions] Read|Read All|Write|Save to EEPROM       │ │
│                    │ └────────────────────────────────────────────────────┘ │
├────────────────────┴────────────────────────────────────────────────────────┤
│ Status bar: Connected - Motor Control view                                  │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 6.3 Axis Selector Widget Design

```python
class AxisSelector(QWidget):
    """
    Axis selector widget

    Provides X/Y/Z axis selection and displays the current axis parameters
    """

    # Signal definitions
    axis_changed = pyqtSignal(Axis)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_axis = Axis.Z  # Default Z axis
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Axis selection button group
        axis_group = QButtonGroup(self)
        axis_layout = QHBoxLayout()

        for axis in Axis:
            radio = QRadioButton(f"{axis.value} axis")
            radio.setChecked(axis == Axis.Z)  # Z axis selected by default
            radio.toggled.connect(lambda checked, a=axis:
                                  self._on_axis_toggled(a) if checked else None)
            axis_group.addButton(radio)
            axis_layout.addWidget(radio)

        layout.addLayout(axis_layout)

        # Axis parameter info panel
        self._info_panel = AxisInfoPanel(self)
        layout.addWidget(self._info_panel)

        # Update display
        self._update_info()

    def _on_axis_toggled(self, axis: Axis):
        self._current_axis = axis
        self._update_info()
        self.axis_changed.emit(axis)

    def _update_info(self):
        config = AXIS_CONFIGS[self._current_axis]
        self._info_panel.update_config(config)

    def get_current_axis(self) -> Axis:
        return self._current_axis

    def set_current_axis(self, axis: Axis):
        self._current_axis = axis
        # Update UI state...
```

### 6.4 Status Panel Design

```python
class StatusPanel(QWidget):
    """
    Status display panel

    Displays motor state machine status, enable status, fault status, position, velocity, torque, etc.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QGridLayout(self)

        # State machine status
        layout.addWidget(QLabel("State machine:"), 0, 0)
        self._state_label = QLabel("--")
        self._state_label.setStyleSheet("font-weight: bold;")
        layout.addWidget(self._state_label, 0, 1)

        # Enable status LED
        layout.addWidget(QLabel("Enable:"), 0, 2)
        self._enable_led = LEDIndicator()
        layout.addWidget(self._enable_led, 0, 3)

        # Fault status LED
        layout.addWidget(QLabel("Fault:"), 0, 4)
        self._fault_led = LEDIndicator()
        layout.addWidget(self._fault_led, 0, 5)

        # Separator line
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        layout.addWidget(line, 1, 0, 1, 6)

        # Position display
        layout.addWidget(QLabel("Current position:"), 2, 0)
        self._position_value = QLabel("0")
        self._position_value.setProperty("class", "value-large")
        layout.addWidget(self._position_value, 2, 1)
        layout.addWidget(QLabel("mm"), 2, 2)

        # Velocity display
        layout.addWidget(QLabel("Current velocity:"), 3, 0)
        self._velocity_value = QLabel("0")
        self._velocity_value.setProperty("class", "value")
        layout.addWidget(self._velocity_value, 3, 1)
        layout.addWidget(QLabel("mm/s"), 3, 2)

        # Torque display
        layout.addWidget(QLabel("Current torque:"), 4, 0)
        self._torque_value = QLabel("0")
        self._torque_value.setProperty("class", "value")
        layout.addWidget(self._torque_value, 4, 1)
        layout.addWidget(QLabel("%"), 4, 2)

        # Temperature and voltage
        layout.addWidget(QLabel("Temperature:"), 2, 3)
        self._temp_value = QLabel("--")
        layout.addWidget(self._temp_value, 2, 4)
        layout.addWidget(QLabel("°C"), 2, 5)

        layout.addWidget(QLabel("Voltage:"), 3, 3)
        self._voltage_value = QLabel("--")
        layout.addWidget(self._voltage_value, 3, 4)
        layout.addWidget(QLabel("V"), 3, 5)

    def update_status(self, status: MotorStatus):
        """Update the status display"""
        # State machine status
        state_text = self._get_state_text(status.state_machine)
        self._state_label.setText(state_text)

        # LED indicators
        self._enable_led.set_state(status.enabled)
        self._fault_led.set_state(status.fault, color='red' if status.fault else 'gray')

        # Numeric display
        self._position_value.setText(f"{status.position:.2f}")
        self._velocity_value.setText(f"{status.velocity:.1f}")
        self._torque_value.setText(f"{status.torque / 10:.1f}")

    def _get_state_text(self, state: int) -> str:
        """Get the state machine status text"""
        state_texts = {
            0x00: "Initializing",
            0x40: "Waiting for power-on",
            0x21: "Ready",
            0x23: "Powered on",
            0x27: "Running",
            0x07: "Quick stop",
            0x08: "Fault",
        }
        return state_texts.get(state & 0x6F, f"Unknown (0x{state:04X})")
```

### 6.5 UI Signal Flow

```
User interface interaction signal flow:

┌─────────────────┐
│   User clicks   │
│ [Enable] button │
└────────┬────────┘
         │
         ▼ clicked signal
┌─────────────────┐
│  JogPanel.      │
│  _on_enable_    │
│  clicked()      │
└────────┬────────┘
         │
         ▼ emit enable_requested signal
┌─────────────────┐
│ MotorControl    │
│ ViewController  │
│ .on_enable_     │
│ requested()     │
└────────┬────────┘
         │
         ▼ call
┌─────────────────┐
│   Motor.        │
│   enable()      │
└────────┬────────┘
         │
         ▼ state change
┌─────────────────┐
│  StatusMonitor  │
│ detects change  │
└────────┬────────┘
         │
         ▼ emit status_changed signal
┌─────────────────┐
│ StatusPanel.    │
│ update_status() │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  UI update      │
│  LED turns green│
│  status text    │
└─────────────────┘
```

---

## 7. Data Structure Design

### 7.1 Core Data Classes

```python
from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import Optional, List, Callable


class Axis(Enum):
    """Axis type"""
    X = "X"
    Y = "Y"
    Z = "Z"


class CiA402State(IntEnum):
    """CiA402 state machine states"""
    NOT_READY_TO_SWITCH_ON = 0x00
    SWITCH_ON_DISABLED = 0x40
    READY_TO_SWITCH_ON = 0x21
    SWITCHED_ON = 0x23
    OPERATION_ENABLED = 0x27
    QUICK_STOP_ACTIVE = 0x07
    FAULT_REACTION_ACTIVE = 0x0F
    FAULT = 0x08


class OperationMode(IntEnum):
    """Operation modes"""
    NO_MODE = 0x00
    PROFILE_POSITION = 0x01
    VELOCITY_MODE = 0x02
    PROFILE_VELOCITY = 0x03
    PROFILE_TORQUE = 0x04
    HOMING = 0x06
    INTERPOLATION = 0x07
    CSP = 0x08
    CSV = 0x09
    CST = 0x0A


class DIFunction(IntEnum):
    """Digital input functions"""
    UNDEFINED = 0
    MOTOR_ENABLE = 1
    ALARM_RESET = 2
    POSITIVE_LIMIT = 14
    NEGATIVE_LIMIT = 15
    HOME_SWITCH = 31


class HomingMethod(IntEnum):
    """Homing methods"""
    NEGATIVE_LIMIT = 17
    POSITIVE_LIMIT = 18
    NEGATIVE_LIMIT_INDEX = 19
    POSITIVE_LIMIT_INDEX = 20
    NEGATIVE_INDEX = 33
    POSITIVE_INDEX = 34
    CURRENT_POSITION = 35
    STALL = 37


@dataclass
class MotorStatus:
    """Motor status"""
    enabled: bool              # Enable status
    fault: bool                # Fault status
    running: bool              # Running status
    in_position: bool          # In-position status
    homing_done: bool          # Homing complete
    position: float            # Current position (mm)
    velocity: float            # Current velocity (mm/s)
    torque: int                # Current torque (0.1%)
    state_machine: int         # State machine status value
    fault_code: int            # Fault code
    temperature: int           # Temperature (°C)
    bus_voltage: float         # Bus voltage (V)
    axis: Axis                 # Owning axis


@dataclass
class CommunicationStatistics:
    """Communication statistics"""
    tx_count: int = 0          # Number of frames sent
    rx_count: int = 0          # Number of frames received
    error_count: int = 0       # Number of errors
    timeout_count: int = 0     # Number of timeouts
    crc_error_count: int = 0   # Number of CRC errors

    @property
    def success_rate(self) -> float:
        """Success rate"""
        total = self.tx_count
        if total == 0:
            return 0.0
        success = self.rx_count - self.error_count
        return success / total * 100


@dataclass
class FaultInfo:
    """Fault information"""
    code: int                  # Fault code
    name: str                  # Fault name
    description: str           # Fault description
    severity: str              # Severity (warning/error/critical)
    auto_recover: bool         # Whether it can auto-recover
    suggestion: str            # Handling suggestion


@dataclass
class ModbusLogEntry:
    """Modbus log entry"""
    timestamp: float           # Timestamp
    direction: str             # Direction (TX/RX/ERR/TIMEOUT)
    slave_id: int              # Slave address
    function_code: int         # Function code
    raw_data: bytes            # Raw data
    parsed_info: str           # Parsed information
```

### 7.2 Fault Code Definitions

```python
FAULT_DEFINITIONS: Dict[int, FaultInfo] = {
    0x0000: FaultInfo(
        code=0x0000,
        name="No error",
        description="No fault",
        severity="info",
        auto_recover=True,
        suggestion=""
    ),
    0x2300: FaultInfo(
        code=0x2300,
        name="Overcurrent",
        description="Motor overcurrent",
        severity="critical",
        auto_recover=False,
        suggestion="Check whether the load is too heavy and whether the mechanics are jammed"
    ),
    0x3110: FaultInfo(
        code=0x3110,
        name="DC link overvoltage",
        description="Bus overvoltage",
        severity="critical",
        auto_recover=True,
        suggestion="Check the supply voltage, reduce deceleration, add a braking resistor"
    ),
    0x3120: FaultInfo(
        code=0x3120,
        name="DC link undervoltage",
        description="Bus undervoltage",
        severity="critical",
        auto_recover=True,
        suggestion="Check the supply voltage, power supply capacity, and wiring"
    ),
    0x4210: FaultInfo(
        code=0x4210,
        name="Over temperature drive",
        description="Drive over-temperature",
        severity="critical",
        auto_recover=True,
        suggestion="Improve cooling conditions and reduce the operating load"
    ),
    0x7310: FaultInfo(
        code=0x7310,
        name="Overspeed",
        description="Motor overspeed",
        severity="critical",
        auto_recover=True,
        suggestion="Check the load and speed settings, reduce the operating speed"
    ),
    0x8611: FaultInfo(
        code=0x8611,
        name="Following error",
        description="Position following error too large",
        severity="critical",
        auto_recover=False,
        suggestion="Reduce the operating speed, adjust gain parameters, check the mechanical load"
    ),
    0x8612: FaultInfo(
        code=0x8612,
        name="Homing error",
        description="Homing error",
        severity="error",
        auto_recover=False,
        suggestion="Check the limit switch configuration and homing parameters"
    ),
    # ... other fault codes
}

def get_fault_info(fault_code: int) -> FaultInfo:
    """Get fault information"""
    return FAULT_DEFINITIONS.get(fault_code, FaultInfo(
        code=fault_code,
        name="Unknown",
        description=f"Unknown fault (0x{fault_code:04X})",
        severity="error",
        auto_recover=False,
        suggestion="Please consult the manual or contact the manufacturer"
    ))
```

---

## 8. State Machine Design

### 8.1 CiA402 State Machine

```
                              ┌─────────────────────────────────────┐
                              │                                     │
                              ▼                                     │
┌─────────────────┐    ┌─────────────────┐                         │
│  Start          │───▶│ Not Ready to    │                         │
│                 │    │ Switch On       │                         │
└─────────────────┘    │ (Initializing)  │                         │
                       └────────┬────────┘                         │
                                │ auto                              │
                                ▼                                   │
                       ┌─────────────────┐                         │
                       │ Switch On       │◀────────────────────────┤
                       │ Disabled        │                         │
                       │ (Await power)   │                         │
                       └────────┬────────┘                         │
                                │ Shutdown (0x0006)                │
                                ▼                                   │
                       ┌─────────────────┐                         │
            ┌─────────▶│ Ready to        │                         │
            │          │ Switch On       │                         │
            │          │ (Ready)         │                         │
            │          └────────┬────────┘                         │
            │                   │ Switch On (0x0007)               │
            │                   ▼                                   │
            │          ┌─────────────────┐                         │
            │ Disable  │ Switched On     │                         │
            │ Voltage  │ (Powered on)    │                         │
            │ (0x0000) └────────┬────────┘                         │
            │                   │ Enable Operation (0x000F)        │
            │                   ▼                                   │
            │          ┌─────────────────┐     Quick Stop          │
            └──────────│ Operation       │────────────────────┐    │
                       │ Enabled         │                    │    │
                       │ (Running)       │                    │    │
                       └────────┬────────┘                    │    │
                                │                             ▼    │
                                │                    ┌──────────────┤
                                │                    │ Quick Stop   │
                                │                    │ Active       │
                                │                    │ (Quick stop) │
                                │                    └──────────────┘
                                │ Fault
                                ▼
                       ┌─────────────────┐
                       │ Fault           │─────────────────────────┘
                       │ (Fault)         │    Fault Reset (Bit7 rising edge)
                       └─────────────────┘
```

### 8.2 State Transition Control Words

```python
class ControlWordBits:
    """Control word bit definitions"""
    SWITCH_ON = 0x0001           # Bit 0
    ENABLE_VOLTAGE = 0x0002      # Bit 1
    QUICK_STOP = 0x0004          # Bit 2 (active low)
    ENABLE_OPERATION = 0x0008    # Bit 3
    NEW_SET_POINT = 0x0010       # Bit 4 (position mode)
    CHANGE_IMMEDIATELY = 0x0020  # Bit 5 (position mode)
    ABS_REL = 0x0040             # Bit 6 (0=absolute, 1=relative)
    FAULT_RESET = 0x0080         # Bit 7
    HALT = 0x0100                # Bit 8


class ControlWordCommands:
    """Control word commands"""
    SHUTDOWN = 0x0006            # Enter Ready to Switch On
    SWITCH_ON = 0x0007           # Enter Switched On
    ENABLE_OPERATION = 0x000F    # Enter Operation Enabled
    DISABLE_VOLTAGE = 0x0000     # Enter Switch On Disabled
    QUICK_STOP = 0x0002          # Enter Quick Stop Active
    DISABLE_OPERATION = 0x0007   # Return to Switched On
    FAULT_RESET = 0x0080         # Fault reset (rising edge)


class StatusWordBits:
    """Status word bit definitions"""
    READY_TO_SWITCH_ON = 0x0001  # Bit 0
    SWITCHED_ON = 0x0002         # Bit 1
    OPERATION_ENABLED = 0x0004   # Bit 2
    FAULT = 0x0008               # Bit 3
    VOLTAGE_ENABLED = 0x0010     # Bit 4
    QUICK_STOP = 0x0020          # Bit 5 (active low)
    SWITCH_ON_DISABLED = 0x0040  # Bit 6
    WARNING = 0x0080             # Bit 7
    REMOTE = 0x0200              # Bit 9
    TARGET_REACHED = 0x0400      # Bit 10
    INTERNAL_LIMIT = 0x0800      # Bit 11
    SET_POINT_ACK = 0x1000       # Bit 12 (position mode)
    FOLLOWING_ERROR = 0x2000     # Bit 13 (position mode)
```

### 8.3 State Machine Implementation

```python
class StateMachine:
    """CiA402 state machine management"""

    def __init__(self, controller: 'MotorController'):
        self._controller = controller
        self._current_state = CiA402State.SWITCH_ON_DISABLED

    def get_current_state(self) -> CiA402State:
        """Get the current state"""
        status = self._controller.read_status_word()
        return self._parse_status_word(status)

    def _parse_status_word(self, status: int) -> CiA402State:
        """Parse the status word to get the state machine state"""
        # Extract the state-related bits
        state_bits = status & 0x006F

        if state_bits == 0x0000:
            return CiA402State.NOT_READY_TO_SWITCH_ON
        elif state_bits == 0x0040:
            return CiA402State.SWITCH_ON_DISABLED
        elif state_bits == 0x0021:
            return CiA402State.READY_TO_SWITCH_ON
        elif state_bits == 0x0023:
            return CiA402State.SWITCHED_ON
        elif state_bits == 0x0027:
            return CiA402State.OPERATION_ENABLED
        elif state_bits == 0x0007:
            return CiA402State.QUICK_STOP_ACTIVE
        elif status & 0x0008:  # Fault bit
            return CiA402State.FAULT
        else:
            return CiA402State.SWITCH_ON_DISABLED

    def transition_to_enabled(self) -> bool:
        """
        Transition to the enabled state

        Returns:
            True on success
        """
        current = self.get_current_state()

        # If already enabled, return immediately
        if current == CiA402State.OPERATION_ENABLED:
            return True

        # If there is a fault, reset it first
        if current == CiA402State.FAULT:
            if not self.fault_reset():
                return False
            current = self.get_current_state()

        # State transition sequence
        transitions = [
            (CiA402State.SWITCH_ON_DISABLED, ControlWordCommands.SHUTDOWN),
            (CiA402State.READY_TO_SWITCH_ON, ControlWordCommands.SWITCH_ON),
            (CiA402State.SWITCHED_ON, ControlWordCommands.ENABLE_OPERATION),
        ]

        for expected_state, command in transitions:
            current = self.get_current_state()
            if current == CiA402State.OPERATION_ENABLED:
                return True

            self._controller.write_control_word(command)
            time.sleep(0.01)  # Wait for state transition

            # Verify the transition
            new_state = self.get_current_state()
            if new_state == CiA402State.FAULT:
                return False

        return self.get_current_state() == CiA402State.OPERATION_ENABLED

    def fault_reset(self) -> bool:
        """Fault reset"""
        # Write Bit7 low
        self._controller.write_control_word(0x0000)
        time.sleep(0.01)

        # Write Bit7 high (rising-edge trigger)
        self._controller.write_control_word(ControlWordCommands.FAULT_RESET)
        time.sleep(0.05)

        # Write Bit7 low
        self._controller.write_control_word(0x0000)
        time.sleep(0.01)

        return self.get_current_state() != CiA402State.FAULT
```

---

## 9. Error Handling Design

### 9.1 Exception Hierarchy

```
Exception
└── ServoMotorError (base class)
    ├── CommunicationError (communication layer error)
    │   ├── SerialPortError (serial port error)
    │   │   ├── PortNotFoundError
    │   │   ├── PortOpenError
    │   │   └── PortAccessError
    │   └── ModbusError (Modbus error)
    │       ├── ModbusTimeoutError
    │       ├── ModbusCRCError
    │       └── ModbusExceptionError
    │           ├── IllegalFunctionError
    │           ├── IllegalAddressError
    │           └── IllegalDataError
    ├── MotorError (motor control layer error)
    │   ├── MotorFaultError
    │   ├── MotorNotEnabledError
    │   ├── MotorBusyError
    │   └── StateMachineError
    ├── MotionError (motion control error)
    │   ├── PositionOutOfRangeError
    │   ├── VelocityExceededError
    │   ├── HomingError
    │   └── LimitSwitchError
    └── ConfigurationError (configuration error)
        ├── InvalidParameterError
        └── AxisNotFoundError
```

### 9.2 Exception Definitions

```python
class ServoMotorError(Exception):
    """Base exception for the servo motor control system"""

    def __init__(self, message: str, code: int = 0, details: dict = None):
        super().__init__(message)
        self.code = code
        self.details = details or {}
        self.timestamp = time.time()


class CommunicationError(ServoMotorError):
    """Communication layer error"""
    pass


class SerialPortError(CommunicationError):
    """Serial port error"""
    pass


class ModbusTimeoutError(CommunicationError):
    """Modbus communication timeout"""

    def __init__(self, slave_id: int, function_code: int, timeout: float):
        super().__init__(
            f"Modbus timeout: slave={slave_id}, func=0x{function_code:02X}, "
            f"timeout={timeout}s",
            code=0x1001,
            details={
                'slave_id': slave_id,
                'function_code': function_code,
                'timeout': timeout
            }
        )


class MotorFaultError(ServoMotorError):
    """Motor fault"""

    def __init__(self, fault_code: int, axis: Axis = None):
        fault_info = get_fault_info(fault_code)
        super().__init__(
            f"Motor fault: {fault_info.name} - {fault_info.description}",
            code=fault_code,
            details={
                'axis': axis.value if axis else None,
                'fault_info': fault_info
            }
        )
        self.fault_info = fault_info


class PositionOutOfRangeError(ServoMotorError):
    """Position out of range"""

    def __init__(self, position: float, axis_config: AxisConfig):
        super().__init__(
            f"Position {position}mm out of range "
            f"[{axis_config.stroke_min}, {axis_config.stroke_max}]mm",
            code=0x3001,
            details={
                'position': position,
                'min': axis_config.stroke_min,
                'max': axis_config.stroke_max,
                'axis': axis_config.axis.value
            }
        )
```

### 9.3 Error Handling Strategy

```python
class ErrorHandler:
    """Error handler"""

    def __init__(self):
        self._error_callbacks: List[Callable[[ServoMotorError], None]] = []
        self._error_history: List[ServoMotorError] = []
        self._max_history = 100

    def register_callback(self, callback: Callable[[ServoMotorError], None]):
        """Register an error callback"""
        self._error_callbacks.append(callback)

    def handle_error(self, error: ServoMotorError):
        """Handle an error"""
        # Record the error
        self._error_history.append(error)
        if len(self._error_history) > self._max_history:
            self._error_history.pop(0)

        # Log it
        logging.error(f"Error: {error}", exc_info=True)

        # Notify callbacks
        for callback in self._error_callbacks:
            try:
                callback(error)
            except Exception as e:
                logging.error(f"Error callback failed: {e}")

        # Decide whether to re-raise based on error type
        if isinstance(error, (MotorFaultError, PositionOutOfRangeError)):
            raise error


def with_error_handling(func):
    """Error handling decorator"""
    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        try:
            return func(self, *args, **kwargs)
        except ServoMotorError:
            raise
        except serial.SerialException as e:
            raise SerialPortError(str(e))
        except Exception as e:
            raise ServoMotorError(f"Unexpected error: {e}")
    return wrapper
```

### 9.4 Retry Mechanism

```python
class RetryPolicy:
    """Retry policy"""

    def __init__(self,
                 max_retries: int = 3,
                 retry_delay: float = 0.1,
                 backoff_factor: float = 2.0,
                 retry_exceptions: tuple = (ModbusTimeoutError,)):
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.backoff_factor = backoff_factor
        self.retry_exceptions = retry_exceptions


def with_retry(policy: RetryPolicy = None):
    """Retry decorator"""
    if policy is None:
        policy = RetryPolicy()

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_error = None
            delay = policy.retry_delay

            for attempt in range(policy.max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except policy.retry_exceptions as e:
                    last_error = e
                    if attempt < policy.max_retries:
                        logging.warning(
                            f"Retry {attempt + 1}/{policy.max_retries}: {e}"
                        )
                        time.sleep(delay)
                        delay *= policy.backoff_factor
                    else:
                        raise

            raise last_error
        return wrapper
    return decorator
```

---

## 10. Thread Model Design

### 10.1 Thread Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          Main Thread (UI Thread)                          │
│  ┌─────────────────────────────────────────────────────────────────────┐│
│  │                         PyQt5 Event Loop                            ││
│  │  - UI rendering                                                    ││
│  │  - User event handling                                            ││
│  │  - Signal/slot invocation                                         ││
│  └─────────────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────────────┘
         │                    │                    │
         │ signals            │ signals            │ signals
         ▼                    ▼                    ▼
┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐
│ Status monitor  │  │ Comm worker     │  │ Plot updater    │
│   thread        │  │   thread        │  │   thread        │
│ StatusMonitor   │  │ CommunicationW  │  │   PlotUpdater   │
│                 │  │     orker       │  │                 │
│ - Periodic read │  │ - Execute Modbus│  │ - Update plot   │
│ - Emit signals  │  │   requests      │  │ - 50ms refresh  │
│ - 100ms cycle   │  │ - Queue process │  │                 │
└─────────────────┘  └─────────────────┘  └─────────────────┘
         │                    │
         └────────────────────┘
                   │
                   ▼ shared
         ┌─────────────────┐
         │   SerialPort    │
         │ (lock-protected)│
         └─────────────────┘
```

### 10.2 Status Monitor Thread

```python
class StatusMonitor(QThread):
    """
    Status monitor thread

    Periodically reads motor status and emits signals
    """

    # Signal definitions
    status_updated = pyqtSignal(MotorStatus)
    fault_detected = pyqtSignal(int)  # Fault code
    connection_lost = pyqtSignal()

    def __init__(self, motor: Motor, interval_ms: int = 100):
        super().__init__()
        self._motor = motor
        self._interval = interval_ms / 1000.0
        self._running = False
        self._last_fault_code = 0

    def run(self):
        self._running = True
        error_count = 0

        while self._running:
            try:
                # Read status
                status = self._motor.get_status()

                # Emit status update signal
                self.status_updated.emit(status)

                # Check for faults
                if status.fault and status.fault_code != self._last_fault_code:
                    self.fault_detected.emit(status.fault_code)
                    self._last_fault_code = status.fault_code
                elif not status.fault:
                    self._last_fault_code = 0

                error_count = 0

            except CommunicationError as e:
                error_count += 1
                if error_count >= 3:
                    self.connection_lost.emit()
                    self._running = False

            time.sleep(self._interval)

    def stop(self):
        self._running = False
        self.wait()
```

### 10.3 Communication Worker Thread

```python
class CommunicationWorker(QThread):
    """
    Communication worker thread

    Handles asynchronous Modbus requests
    """

    # Signal definitions
    request_completed = pyqtSignal(int, object)  # request_id, result
    request_failed = pyqtSignal(int, str)        # request_id, error

    def __init__(self, modbus: ModbusClient):
        super().__init__()
        self._modbus = modbus
        self._request_queue: Queue = Queue()
        self._running = False
        self._request_id = 0

    def submit_request(self, request_type: str, **kwargs) -> int:
        """Submit a request"""
        self._request_id += 1
        self._request_queue.put({
            'id': self._request_id,
            'type': request_type,
            'kwargs': kwargs
        })
        return self._request_id

    def run(self):
        self._running = True

        while self._running:
            try:
                request = self._request_queue.get(timeout=0.1)
            except Empty:
                continue

            try:
                result = self._execute_request(request)
                self.request_completed.emit(request['id'], result)
            except Exception as e:
                self.request_failed.emit(request['id'], str(e))

    def _execute_request(self, request: dict) -> object:
        """Execute a request"""
        request_type = request['type']
        kwargs = request['kwargs']

        if request_type == 'read_holding':
            return self._modbus.read_holding_registers(**kwargs)
        elif request_type == 'write_single':
            return self._modbus.write_single_register(**kwargs)
        elif request_type == 'write_multiple':
            return self._modbus.write_multiple_registers(**kwargs)
        else:
            raise ValueError(f"Unknown request type: {request_type}")

    def stop(self):
        self._running = False
        self.wait()
```

### 10.4 Thread Safety Design

```python
class ThreadSafeModbusClient:
    """Thread-safe Modbus client wrapper"""

    def __init__(self, modbus: ModbusClient):
        self._modbus = modbus
        self._lock = threading.RLock()

    def read_holding_registers(self, slave_id: int, address: int,
                                count: int) -> List[int]:
        with self._lock:
            return self._modbus.read_holding_registers(slave_id, address, count)

    def write_single_register(self, slave_id: int, address: int,
                               value: int) -> bool:
        with self._lock:
            return self._modbus.write_single_register(slave_id, address, value)

    def write_multiple_registers(self, slave_id: int, address: int,
                                   values: List[int]) -> bool:
        with self._lock:
            return self._modbus.write_multiple_registers(slave_id, address, values)
```

---

## 11. Configuration Management Design

### 11.1 Configuration File Structure

```yaml
# config.yaml

# Application configuration
app:
  language: "zh_CN"
  theme: "default"
  window:
    width: 1280
    height: 800
    remember_position: true

# Communication configuration
communication:
  default_port: ""  # Auto-detect
  baudrate: 115200
  timeout: 0.1
  retries: 3

# Axis configuration
axes:
  default_axis: "Z"
  x:
    slave_id: 1
    max_velocity: 1000  # mm/s
    stroke_min: 50      # mm
    stroke_max: 1100    # mm
  y:
    slave_id: 2
    max_velocity: 500
    stroke_min: 100
    stroke_max: 500
  z:
    slave_id: 3
    max_velocity: 500
    stroke_min: 50
    stroke_max: 100

# Control parameters
control:
  jog_velocity: 100       # mm/s
  position_velocity: 200  # mm/s
  acceleration: 500       # mm/s²
  deceleration: 500       # mm/s²
  homing_velocity_high: 50
  homing_velocity_low: 10

# Monitoring configuration
monitor:
  status_interval: 100    # ms
  plot_interval: 50       # ms
  plot_history: 10        # seconds

# Logging configuration
logging:
  level: "INFO"
  file: "logs/servo_motor.log"
  max_size: 10485760      # 10MB
  backup_count: 5
```

### 11.2 Configuration Manager Class

```python
class ConfigManager:
    """Configuration manager"""

    DEFAULT_CONFIG_PATH = "config.yaml"

    def __init__(self, config_path: str = None):
        self._config_path = config_path or self.DEFAULT_CONFIG_PATH
        self._config: Dict = {}
        self._load_defaults()

    def _load_defaults(self):
        """Load default configuration"""
        self._config = {
            'app': {
                'language': 'zh_CN',
                'theme': 'default',
            },
            'communication': {
                'baudrate': 115200,
                'timeout': 0.1,
                'retries': 3,
            },
            'axes': {
                'default_axis': 'Z',
            },
            'control': {
                'jog_velocity': 100,
                'position_velocity': 200,
                'acceleration': 500,
            },
            'monitor': {
                'status_interval': 100,
                'plot_interval': 50,
            },
        }

    def load(self) -> bool:
        """Load the configuration file"""
        try:
            if os.path.exists(self._config_path):
                with open(self._config_path, 'r', encoding='utf-8') as f:
                    loaded = yaml.safe_load(f)
                    self._merge_config(loaded)
            return True
        except Exception as e:
            logging.error(f"Failed to load config: {e}")
            return False

    def save(self) -> bool:
        """Save the configuration file"""
        try:
            os.makedirs(os.path.dirname(self._config_path), exist_ok=True)
            with open(self._config_path, 'w', encoding='utf-8') as f:
                yaml.dump(self._config, f, allow_unicode=True, default_flow_style=False)
            return True
        except Exception as e:
            logging.error(f"Failed to save config: {e}")
            return False

    def get(self, key: str, default=None):
        """Get a configuration value (supports dotted paths)"""
        keys = key.split('.')
        value = self._config
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        return value

    def set(self, key: str, value):
        """Set a configuration value"""
        keys = key.split('.')
        config = self._config
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        config[keys[-1]] = value

    def _merge_config(self, loaded: Dict):
        """Merge the loaded configuration"""
        def merge(base: Dict, update: Dict):
            for key, value in update.items():
                if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                    merge(base[key], value)
                else:
                    base[key] = value
        merge(self._config, loaded)


# Global configuration instance
config = ConfigManager()
```

---

## 12. Appendix

### 12.1 File List

```
servo_motor_control/
├── servo_service/                    # Service module
│   ├── __init__.py
│   ├── service.py                    # Unified service interface
│   ├── serial_comm/                  # Layer 1
│   │   ├── __init__.py
│   │   ├── serial_port.py
│   │   ├── port_scanner.py
│   │   └── exceptions.py
│   ├── modbus_rtu/                   # Layer 2
│   │   ├── __init__.py
│   │   ├── modbus_client.py
│   │   ├── frame_builder.py
│   │   ├── frame_parser.py
│   │   ├── crc.py
│   │   ├── exceptions.py
│   │   └── constants.py
│   ├── motor_control/                # Layer 3
│   │   ├── __init__.py
│   │   ├── motor_controller.py
│   │   ├── state_machine.py
│   │   ├── registers.py
│   │   ├── constants.py
│   │   └── exceptions.py
│   └── high_level_api/               # Layer 4
│       ├── __init__.py
│       ├── motor.py
│       ├── axis_config.py
│       ├── motion.py
│       ├── homing.py
│       ├── io_control.py
│       ├── limits.py
│       ├── brake.py
│       ├── parameters.py
│       ├── events.py
│       └── exceptions.py
├── app/                              # Layer 5
│   ├── __init__.py
│   ├── main.py
│   ├── main_window.py
│   ├── views/
│   ├── widgets/
│   ├── controllers/
│   ├── models/
│   ├── resources/
│   └── utils/
├── tests/
├── docs/
├── examples/
├── config.yaml
├── requirements.txt
├── setup.py
└── README.md
```

### 12.2 Implementation Status (2026-01-12)

#### Implemented Features

| Functional Module | Status | Notes |
|----------|------|------|
| Serial communication (Layer 1) | ✅ Complete | SerialPort, PortScanner |
| Modbus RTU (Layer 2) | ✅ Complete | ModbusClient, CRC, Frame |
| Motor control (Layer 3) | ✅ Complete | Motor, StateMachine, Registers |
| High-level API (Layer 4) | ✅ Complete | ServoService, AxisConfig |
| GUI (Layer 5) | ✅ Complete | Basic control interface |

#### Z-Axis Special Configuration

Because of its physical mounting orientation, the Z axis requires special configuration:

| Parameter | Value | Notes |
|------|-----|------|
| `homing_method` | 17 | Homing on negative limit switch |
| `velocity_polarity` | -1 | Velocity direction inverted |
| DI2 function | 15 (negative limit) | Actual wiring is negative limit |
| DI3 function | 14 (positive limit) | Actual wiring is positive limit |

#### Motion Control Implementation Details

**Jog implementation**:
- Uses PP mode (Profile Position) to simulate continuous motion
- Sets a very far target position to achieve continuous motion
- Speed is controlled via the Profile Velocity register
- Direction is controlled by the sign of the target position

**Stop implementation**:
1. Read the current position
2. Set the target position to the current position
3. Set the Halt bit (control word bit 8)
4. Wait for velocity to drop to 0
5. Update the target position to the final position
6. Clear the Halt bit

**Homing implementation**:
1. Set the operation mode to HOMING (0x06)
2. Set the homing method (Z axis uses method 17)
3. Re-run the enable sequence (Shutdown → Switch On → Enable)
4. Trigger homing (set the New Setpoint bit)
5. Wait for homing to complete

#### Known Issues

| Issue | Status | Notes |
|------|------|------|
| Jog direction sometimes incorrect | 🔄 To fix | velocity_polarity needs further debugging |
| Delay when jog stops | 🔄 To optimize | Halt deceleration time can be adjusted |
| Modbus debug interface | ❌ Not implemented | Present in requirements, not yet developed |

### 12.3 Revision History

| Version | Date | Revision Content | Author |
|------|------|----------|------|
| 1.0 | 2026-01-09 | Initial version | - |
| 1.1 | 2026-01-12 | Added implementation status chapter; documented Z-axis special configuration and motion control details | Claude |

---

*End of document*
