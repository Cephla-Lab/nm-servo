"""
Modbus RTU exception definitions module

Defines the various exceptions that can occur during Modbus communication.
"""

from typing import Optional

from ..errors import ServoError


class ModbusError(ServoError):
    """Base exception class for Modbus communication"""

    def __init__(self, message: str, slave_id: Optional[int] = None):
        super().__init__(message)
        self.message = message
        self.slave_id = slave_id

    def __str__(self) -> str:
        return self.message


class ModbusExceptionResponse(ModbusError):
    """Modbus exception response

    Raised when the slave returns an exception function code.
    """

    # Modbus standard exception codes
    EXCEPTION_CODES = {
        0x01: "Illegal function code",
        0x02: "Illegal data address",
        0x03: "Illegal data value",
        0x04: "Slave device failure",
        0x05: "Acknowledge (processing in progress)",
        0x06: "Slave device busy",
        0x08: "Memory parity error",
        0x0A: "Gateway path unavailable",
        0x0B: "Gateway target device failed to respond",
    }

    def __init__(
        self,
        function_code: int,
        exception_code: int,
        slave_id: Optional[int] = None,
    ):
        original_fc = function_code & 0x7F
        exception_name = self.EXCEPTION_CODES.get(
            exception_code, f"Unknown exception (0x{exception_code:02X})"
        )
        message = (
            f"Modbus exception response: FC=0x{original_fc:02X}, "
            f"exception code=0x{exception_code:02X} ({exception_name})"
        )

        super().__init__(message, slave_id)
        self.function_code = function_code
        self.original_function_code = original_fc
        self.exception_code = exception_code
        self.exception_name = exception_name


class FrameError(ModbusError):
    """
    The reply was not a valid answer to the request: a bad CRC, a malformed
    frame, another slave's address, another function code, or the echo of
    another write. The client tries again after one.
    """

    def __init__(
        self,
        message: str = "Invalid frame format",
        raw_data: Optional[bytes] = None,
        slave_id: Optional[int] = None,
    ):
        super().__init__(message, slave_id)
        self.raw_data = raw_data


class NoResponseError(ModbusError):
    """No-response error

    The slave did not respond to the request.
    """

    def __init__(self, slave_id: Optional[int] = None, retries: int = 0):
        message = "No response from slave"
        if slave_id is not None:
            message = f"No response from slave {slave_id}"
        if retries > 0:
            message += f" (retried {retries} times)"
        super().__init__(message, slave_id)
        self.retries = retries
