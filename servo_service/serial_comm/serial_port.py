"""
Core serial communication module

Provides thread-safe serial port read/write operations.
"""

import logging
import os
import threading
import time
from typing import Optional, cast

import serial
from serial import SerialException, SerialTimeoutException

from .exceptions import (
    PortAccessError,
    PortDisconnectedError,
    PortNotFoundError,
    PortNotOpenError,
    PortOpenError,
    ReadTimeoutError,
    WriteError,
)

logger = logging.getLogger(__name__)


class SerialPort:
    """
    Serial communication class

    Provides thread-safe serial port operations, including open/close,
    read/write, and configuration.
    """

    # Default configuration
    DEFAULT_BAUDRATE = 115200
    DEFAULT_BYTESIZE = serial.EIGHTBITS
    DEFAULT_PARITY = serial.PARITY_NONE
    DEFAULT_STOPBITS = serial.STOPBITS_ONE
    DEFAULT_TIMEOUT = 0.1  # 100ms
    DEFAULT_WRITE_TIMEOUT = 0.1

    def __init__(
        self,
        port: Optional[str] = None,
        baudrate: int = DEFAULT_BAUDRATE,
        bytesize: int = DEFAULT_BYTESIZE,
        parity: str = DEFAULT_PARITY,
        stopbits: float = DEFAULT_STOPBITS,
        timeout: float = DEFAULT_TIMEOUT,
        write_timeout: float = DEFAULT_WRITE_TIMEOUT,
    ) -> None:
        """
        Initialize the serial port

        Args:
            port: Serial port name (e.g. /dev/ttyUSB0 or COM1)
            baudrate: Baud rate
            bytesize: Data bits
            parity: Parity
            stopbits: Stop bits
            timeout: Read timeout (seconds)
            write_timeout: Write timeout (seconds)
        """
        self._port_name = port
        self._baudrate = baudrate
        self._bytesize = bytesize
        self._parity = parity
        self._stopbits = stopbits
        self._timeout = timeout
        self._write_timeout = write_timeout

        self._serial: Optional[serial.Serial] = None
        self._lock = threading.RLock()
        self._is_open = False

    @property
    def port_name(self) -> Optional[str]:
        """Get the serial port name"""
        return self._port_name

    @property
    def baudrate(self) -> int:
        """Get the baud rate"""
        return self._baudrate

    @property
    def is_open(self) -> bool:
        """Check whether the serial port is open"""
        with self._lock:
            return self._is_open and self._serial is not None and self._serial.is_open

    @property
    def timeout(self) -> float:
        """Get the read timeout"""
        return self._timeout

    @timeout.setter
    def timeout(self, value: float) -> None:
        """Set the read timeout"""
        self._timeout = value
        with self._lock:
            if self._serial is not None and self._serial.is_open:
                self._serial.timeout = value

    def open(self, port: Optional[str] = None) -> None:
        """
        Open the serial port

        Args:
            port: Serial port name (if not specified, uses the setting from the constructor)

        Raises:
            PortNotFoundError: Serial port does not exist
            PortAccessError: No permission to access
            PortOpenError: Failed to open
        """
        if port is not None:
            self._port_name = port

        if not self._port_name:
            raise PortOpenError("", "No serial port name specified")

        with self._lock:
            if self._is_open:
                logger.warning(f"Serial port {self._port_name} is already open")
                return

            # Imported here: the simulator imports this package
            from ..simulation import SimulatedSerial, is_simulator_port

            if is_simulator_port(self._port_name):
                simulated = SimulatedSerial(
                    self._port_name, timeout=self._timeout, write_timeout=self._write_timeout
                )
                self._serial = cast(serial.Serial, simulated)  # duck-typed stand-in
                self._is_open = True
                logger.info(f"Simulated serial port {self._port_name} opened")
                return

            # One program per port: two on one RS-485 adapter corrupt each
            # other's frames. Windows opens a COM port exclusively anyway;
            # elsewhere pyserial has to be asked (and knows the option only there).
            options = {"exclusive": True} if os.name == "posix" else {}
            try:
                self._serial = serial.Serial(
                    port=self._port_name,
                    baudrate=self._baudrate,
                    bytesize=self._bytesize,
                    parity=self._parity,
                    stopbits=self._stopbits,
                    timeout=self._timeout,
                    write_timeout=self._write_timeout,
                    **options,
                )
                self._is_open = True
                logger.info(
                    f"Serial port {self._port_name} opened "
                    f"(baud rate: {self._baudrate}, timeout: {self._timeout}s)"
                )

            except SerialException as e:
                error_msg = str(e).lower()
                if "no such file" in error_msg or "filenotfounderror" in error_msg:
                    raise PortNotFoundError(self._port_name) from e
                elif "permission" in error_msg or "access" in error_msg or "lock" in error_msg:
                    # "lock": another program holds the port
                    raise PortAccessError(self._port_name) from e
                else:
                    raise PortOpenError(self._port_name, str(e)) from e
            except PermissionError as e:
                raise PortAccessError(self._port_name) from e
            except FileNotFoundError as e:
                raise PortNotFoundError(self._port_name) from e
            except Exception as e:
                raise PortOpenError(self._port_name, str(e)) from e

    def close(self) -> None:
        """Close the serial port"""
        with self._lock:
            if self._serial is not None:
                try:
                    if self._serial.is_open:
                        self._serial.close()
                        logger.info(f"Serial port {self._port_name} closed")
                except Exception as e:
                    logger.error(f"Error closing serial port: {e}")
                finally:
                    self._serial = None
                    self._is_open = False

    def write(self, data: bytes) -> int:
        """
        Write data

        Args:
            data: Data to write

        Returns:
            Number of bytes actually written

        Raises:
            PortNotOpenError: Serial port not open
            WriteError: The write timed out
            PortDisconnectedError: The port was lost; it has been closed
        """
        with self._lock:
            if not self.is_open:
                raise PortNotOpenError(self._port_name)

            try:
                bytes_written = self._serial.write(data)  # type: ignore
                self._serial.flush()  # type: ignore
                logger.debug(f"Wrote {bytes_written} bytes: {data.hex()}")
                return bytes_written or 0

            except SerialTimeoutException as e:
                raise WriteError(str(e), len(data)) from e  # the port is still there
            except Exception as e:
                raise self._lost(e) from e

    def read(self, size: int = 1) -> bytes:
        """
        Read the specified number of bytes

        Args:
            size: Number of bytes to read

        Returns:
            Data read

        Raises:
            PortNotOpenError: Serial port not open
        """
        with self._lock:
            if not self.is_open:
                raise PortNotOpenError(self._port_name)

            try:
                data = self._serial.read(size)  # type: ignore
                if data:
                    logger.debug(f"Read {len(data)} bytes: {data.hex()}")
                return data

            except Exception as e:
                raise self._lost(e) from e

    def read_until(
        self,
        expected_length: int,
        timeout: Optional[float] = None,
    ) -> bytes:
        """
        Read data until the specified length is reached or timeout occurs

        Args:
            expected_length: Number of bytes expected to read
            timeout: Timeout duration (seconds); None uses the default timeout

        Returns:
            Data read

        Raises:
            PortNotOpenError: Serial port not open
            ReadTimeoutError: Read timeout
        """
        with self._lock:
            if not self.is_open:
                raise PortNotOpenError(self._port_name)

            if timeout is None:
                timeout = self._timeout

            data = b""
            start_time = time.monotonic()
            # Port timeouts that passed without a byte. They are counted, not
            # only timed: on Windows the clock steps every 15.6 ms and a wait
            # may end a step early, so a read that had just timed out looked
            # like "not yet" and the same timeout was waited out again.
            silent_for = 0.0

            while len(data) < expected_length:
                elapsed = time.monotonic() - start_time
                if elapsed >= timeout or silent_for >= timeout:
                    raise ReadTimeoutError(
                        timeout=timeout,
                        expected_bytes=expected_length,
                        received_bytes=len(data),
                    )

                remaining = expected_length - len(data)
                # The port keeps the timeout it was opened with: assigning it
                # reconfigures the port, a system call per pass. A read blocks
                # for at most that long, so the deadline above can be overrun
                # by one port timeout.

                try:
                    chunk = self._serial.read(remaining)  # type: ignore
                    if chunk:
                        data += chunk
                    else:
                        silent_for += self._timeout
                except Exception as e:
                    raise self._lost(e) from e

            if data:
                logger.debug(f"Read {len(data)} bytes: {data.hex()}")

            return data

    def _lost(self, cause: Exception) -> PortDisconnectedError:
        """
        The port failed under a read or a write: close it, and return the
        error to raise. Called with the lock held (it is reentrant).

        A port that fails like this is gone (the adapter was unplugged). It
        used to be reported as a read of nothing, which the Modbus client
        retried and then called "no response from the slave".
        """
        logger.error(f"Serial port {self._port_name} was lost: {cause}")
        self.close()
        return PortDisconnectedError(self._port_name, str(cause))

    def flush_input(self) -> None:
        """Clear the input buffer"""
        with self._lock:
            if self._serial is not None and self._serial.is_open:
                try:
                    self._serial.reset_input_buffer()
                except Exception as e:
                    # On Linux this is the first call to fail on a port that is gone
                    raise self._lost(e) from e
                logger.debug("Input buffer cleared")

    def flush_output(self) -> None:
        """Clear the output buffer"""
        with self._lock:
            if self._serial is not None and self._serial.is_open:
                try:
                    self._serial.reset_output_buffer()
                except Exception as e:
                    raise self._lost(e) from e
                logger.debug("Output buffer cleared")

    def flush(self) -> None:
        """Clear all buffers"""
        self.flush_input()
        self.flush_output()

    @property
    def in_waiting(self) -> int:
        """Get the number of bytes waiting in the input buffer"""
        with self._lock:
            if self._serial is not None and self._serial.is_open:
                try:
                    return self._serial.in_waiting
                except Exception as e:
                    raise self._lost(e) from e
            return 0

    def __enter__(self) -> "SerialPort":
        """Context manager entry"""
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:  # type: ignore
        """Context manager exit"""
        self.close()

    def __repr__(self) -> str:
        status = "open" if self.is_open else "closed"
        return f"SerialPort({self._port_name}, {self._baudrate}, {status})"
