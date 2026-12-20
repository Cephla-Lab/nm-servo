"""
Serial communication module

Provides serial device discovery, connection, and read/write functionality.
"""

from .exceptions import (
    PortDisconnectedError,
    PortNotOpenError,
    PortOpenError,
    ReadTimeoutError,
    SerialPortError,
    WriteError,
)
from .port_scanner import PortInfo, PortScanner
from .serial_port import SerialPort

__all__ = [
    # Exception classes
    "SerialPortError",
    "SerialPortError",
    "PortOpenError",
    "PortDisconnectedError",
    "PortNotOpenError",
    "ReadTimeoutError",
    "WriteError",
    # Port scanning
    "PortInfo",
    "PortScanner",
    # Serial communication
    "SerialPort",
]
