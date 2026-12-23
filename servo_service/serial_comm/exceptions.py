"""
Serial communication exception definitions module

Defines the various exceptions that can occur during serial communication.
"""

from typing import Optional

from ..errors import ServoError


class SerialPortError(ServoError):
    """Base class for serial port errors"""

    def __init__(self, message: str, port_name: Optional[str] = None):
        super().__init__(message)
        self.message = message
        self.port_name = port_name

    def __str__(self) -> str:
        return self.message


class PortOpenError(SerialPortError):
    """The port could not be opened: not there, held by another program, or refused"""

    def __init__(self, port_name: str, reason: str = ""):
        msg = f"Cannot open serial port '{port_name}'"
        if reason:
            msg += f": {reason}"
        super().__init__(msg, port_name)
        self.reason = reason


class PortDisconnectedError(SerialPortError):
    """
    The port was lost while in use (the USB adapter unplugged, say). The port
    has been closed: nothing more can be sent, and no axis can be stopped.
    """

    def __init__(self, port_name: Optional[str], cause: Optional[str] = None):
        msg = f"Serial port '{port_name}' was lost and has been closed"
        if cause:
            msg += f": {cause}"
        super().__init__(msg, port_name)


class PortNotOpenError(SerialPortError):
    """Serial port not open error"""

    def __init__(self, port_name: Optional[str] = None):
        msg = "Serial port not open"
        if port_name:
            msg = f"Serial port '{port_name}' not open"
        super().__init__(msg, port_name)


class ReadTimeoutError(SerialPortError):
    """Read timeout error"""

    def __init__(self, timeout: float, expected_bytes: int = 0, received_bytes: int = 0):
        msg = f"Read timeout ({timeout}s)"
        if expected_bytes > 0:
            msg += f", expected {expected_bytes} bytes, received {received_bytes} bytes"
        super().__init__(msg)
        self.timeout = timeout
        self.expected_bytes = expected_bytes
        self.received_bytes = received_bytes


class WriteError(SerialPortError):
    """Write error"""

    def __init__(self, message: str = "Write failed", bytes_to_write: int = 0):
        super().__init__(message)
        self.bytes_to_write = bytes_to_write
