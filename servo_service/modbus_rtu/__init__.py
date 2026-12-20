"""
Modbus RTU protocol module

Modbus RTU communication: frame building, CRC checking, and the client.
"""

from .client import ModbusClient
from .crc import append_crc, calculate_crc, calculate_crc_bytes, verify_crc
from .exceptions import (
    FrameError,
    ModbusError,
    ModbusExceptionResponse,
    NoResponseError,
)
from .frame import (
    FrameBuilder,
    FunctionCode,
    ModbusRequest,
    ModbusResponse,
    calculate_response_length,
)

__all__ = [
    # Client
    "ModbusClient",
    # CRC
    "calculate_crc",
    "calculate_crc_bytes",
    "verify_crc",
    "append_crc",
    # Frame
    "FunctionCode",
    "ModbusRequest",
    "ModbusResponse",
    "FrameBuilder",
    "calculate_response_length",
    # Exceptions
    "ModbusError",
    "ModbusExceptionResponse",
    "FrameError",
    "NoResponseError",
]
