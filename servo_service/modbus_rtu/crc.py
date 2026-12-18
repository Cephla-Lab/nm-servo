"""
Modbus CRC-16 checksum module

Implements the CRC-16 checksum algorithm used by the Modbus RTU protocol.
"""

from typing import List, Union


def _build_table() -> List[int]:
    """The CRC-16 Modbus lookup table (reflected polynomial 0xA001), one entry per byte value"""
    table = []
    for byte in range(256):
        crc = byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
        table.append(crc)
    return table


CRC16_TABLE = _build_table()


def calculate_crc(data: Union[bytes, bytearray]) -> int:
    """
    Calculate the Modbus CRC-16 checksum value

    Computes CRC-16 using a lookup table; the polynomial is 0xA001 (the reversed 0x8005).

    Args:
        data: Data to compute the checksum over

    Returns:
        16-bit CRC value
    """
    crc = 0xFFFF

    for byte in data:
        crc = (crc >> 8) ^ CRC16_TABLE[(crc ^ byte) & 0xFF]

    return crc


def calculate_crc_bytes(data: Union[bytes, bytearray]) -> bytes:
    """
    Calculate the Modbus CRC-16 checksum value and return it as a byte sequence

    Args:
        data: Data to compute the checksum over

    Returns:
        2-byte CRC value (low byte first)
    """
    crc = calculate_crc(data)
    return bytes([crc & 0xFF, (crc >> 8) & 0xFF])


def verify_crc(data: Union[bytes, bytearray]) -> bool:
    """
    Verify data that includes a CRC

    Assumes the CRC is the last 2 bytes of the data (low byte first).

    Args:
        data: Complete data including the CRC

    Returns:
        Whether the CRC is correct
    """
    if len(data) < 3:
        return False

    # Extract the payload and the CRC
    payload = data[:-2]
    received_crc = data[-2] | (data[-1] << 8)

    # Calculate and compare
    calculated_crc = calculate_crc(payload)

    return calculated_crc == received_crc


def append_crc(data: Union[bytes, bytearray]) -> bytes:
    """
    Append a CRC to the end of the data

    Args:
        data: Original data

    Returns:
        Data with the CRC appended
    """
    crc_bytes = calculate_crc_bytes(data)
    return bytes(data) + crc_bytes
