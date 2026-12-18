"""
Modbus RTU client module

Provides Modbus RTU master communication functionality.
"""

import logging
import threading
import time
from collections import deque
from contextlib import contextmanager
from typing import Deque, Dict, Iterator, List, Optional

from ..errors import ServoValueError
from ..serial_comm import ReadTimeoutError, SerialPort
from .exceptions import (
    CRCError,
    FrameError,
    FunctionCodeMismatchError,
    ModbusError,
    ModbusTimeoutError,
    NoResponseError,
    ResponseError,
    SlaveIdMismatchError,
)
from .frame import (
    FrameBuilder,
    FunctionCode,
    ModbusRequest,
    ModbusResponse,
    calculate_response_length,
)

logger = logging.getLogger(__name__)


class _BusLock:
    """
    The bus, for one request attempt at a time

    Every axis shares it. On release it is handed straight to the caller that
    has waited longest, urgent callers (stops) before all others. A thread
    that gives the bus up and asks for it again at once therefore goes to the
    back of the queue: without the hand-over it would win the race for its
    own release every time, and a thread making back-to-back requests would
    keep everyone else, a stop included, waiting for as long as it went on.
    Not reentrant.
    """

    def __init__(self) -> None:
        self._mutex = threading.Lock()
        self._held = False
        self._urgent: Deque[threading.Event] = deque()
        self._normal: Deque[threading.Event] = deque()

    def acquire(self, urgent: bool = False) -> None:
        with self._mutex:
            if not self._held:  # then nobody is queued either: release() hands over
                self._held = True
                return
            turn = threading.Event()
            (self._urgent if urgent else self._normal).append(turn)
        try:
            turn.wait()
        except BaseException:
            # Interrupted while queued (Ctrl-C): leave the queue, or pass on the
            # bus if it was handed over in the meantime, so that it is not lost
            with self._mutex:
                queue = self._urgent if urgent else self._normal
                if turn in queue:
                    queue.remove(turn)
                    raise
            self.release()
            raise

    def release(self) -> None:
        with self._mutex:
            queue = self._urgent or self._normal
            if queue:
                queue.popleft().set()  # handed over: the bus stays held
            else:
                self._held = False


class ModbusClient:
    """
    Modbus RTU client

    Provides thread-safe Modbus RTU communication functionality.
    """

    # Default configuration
    # One attempt waits this long for the reply. It is also the longest one
    # urgent request waits behind a request to an axis that does not answer (a
    # stop makes two: it reads the state, then writes the Halt), so it is kept
    # short; the drives reply within a few milliseconds.
    DEFAULT_TIMEOUT = 0.1  # 100ms
    DEFAULT_RETRIES = 2
    # Silence between two frames: 1.75 ms above 19200 baud (Modbus over serial
    # line, 2.5.1.1). Waited out by spinning, see _wait_frame_interval.
    DEFAULT_FRAME_INTERVAL = 0.00175

    def __init__(
        self,
        serial_port: Optional[SerialPort] = None,
        timeout: float = DEFAULT_TIMEOUT,
        retries: int = DEFAULT_RETRIES,
        frame_interval: float = DEFAULT_FRAME_INTERVAL,
    ) -> None:
        """
        Initialize the Modbus client

        Args:
            serial_port: Serial port instance (can be set later via connect)
            timeout: Response timeout of one attempt (seconds)
            retries: Number of retries
            frame_interval: Silence kept between two frames (seconds)
        """
        self._serial = serial_port
        self._timeout = timeout
        self._retries = retries
        self._frame_interval = frame_interval
        # Held for one request/response exchange (one attempt). SerialPort only
        # locks individual reads and writes, so without this two threads can
        # flush or consume each other's responses. It is given up between the
        # attempts of a request, so that an urgent request does not wait for
        # all the retries to an axis that has stopped answering.
        self._bus = _BusLock()
        self._last_frame_end = 0.0  # time.perf_counter() when the bus last went quiet
        self._local = threading.local()  # per thread: urgent, attempts
        # Per slave: attempts in a row without any reply, and how many times
        # that run has reached a whole request's worth (see no_response_count)
        self._silent_run: Dict[int, int] = {}
        self._unanswered: Dict[int, int] = {}

    @property
    def is_connected(self) -> bool:
        """Whether connected"""
        return self._serial is not None and self._serial.is_open

    @property
    def timeout(self) -> float:
        """Get the timeout setting"""
        return self._timeout

    @timeout.setter
    def timeout(self, value: float) -> None:
        """Set the timeout"""
        self._timeout = value

    @property
    def retries(self) -> int:
        """Get the number of retries"""
        return self._retries

    @retries.setter
    def retries(self, value: int) -> None:
        """Set the number of retries"""
        self._retries = max(0, value)

    def connect(
        self,
        port: Optional[str] = None,
        baudrate: int = 115200,
        serial_port: Optional[SerialPort] = None,
    ) -> None:
        """
        Connect to the slave

        Args:
            port: Serial port name
            baudrate: Baud rate
            serial_port: Existing serial port instance (if provided, port and baudrate are ignored)
        """
        if serial_port is not None:
            self._serial = serial_port
        else:
            self._serial = SerialPort(
                port=port,
                baudrate=baudrate,
                timeout=self._timeout,
            )

        if not self._serial.is_open:
            self._serial.open()

        logger.info(f"Modbus client connected: {self._serial.port_name}")

    def disconnect(self) -> None:
        """Disconnect"""
        if self._serial is not None:
            self._serial.close()
            logger.info("Modbus client disconnected")

    @contextmanager
    def urgent(self) -> Iterator[None]:
        """
        Requests made by this thread inside the block go before requests that
        other threads have queued (see _BusLock). For stops.
        """
        previous = getattr(self._local, "urgent", False)
        self._local.urgent = True
        try:
            yield
        finally:
            self._local.urgent = previous

    @contextmanager
    def attempts(self, count: int) -> Iterator[None]:
        """
        Requests made by this thread inside the block are tried `count` times
        in total, whatever the client's retries. For probing an axis that may
        not be there without waiting for every retry.
        """
        if count < 1:
            raise ServoValueError("attempts must be at least 1")
        previous = getattr(self._local, "attempts", None)
        self._local.attempts = count
        try:
            yield
        finally:
            self._local.attempts = previous

    def send_request(
        self,
        request: ModbusRequest,
        expected_length: Optional[int] = None,
    ) -> ModbusResponse:
        """
        Send a request and receive the response

        Args:
            request: Modbus request
            expected_length: Expected response length (None to compute automatically)

        Returns:
            ModbusResponse

        Raises:
            ModbusError: Communication error
        """
        # Nothing touches the port before the bus is ours. Even is_connected
        # waits for the port's own lock, which another thread's attempt holds
        # while it reads: an urgent request has to be in the queue by the time
        # that attempt ends, not still waiting to ask.
        urgent = getattr(self._local, "urgent", False)

        # Broadcast requests do not require a response
        if request.is_broadcast:
            self._bus.acquire(urgent)
            try:
                if not self.is_connected:
                    raise ModbusError("Not connected to slave")
                self._wait_frame_interval()
                self._send_frame(request.to_bytes())
            finally:
                self._last_frame_end = time.perf_counter()
                self._bus.release()
            return ModbusResponse(
                slave_id=0,
                function_code=request.function_code,
                data=b"",
            )

        tries = getattr(self._local, "attempts", None) or self._retries + 1
        last_error: Optional[Exception] = None

        for attempt in range(tries):
            self._bus.acquire(urgent)
            try:
                response = self._exchange(request, expected_length)
                self._silent_run[request.slave_id] = 0
                return response
            except (
                ReadTimeoutError,
                ModbusTimeoutError,
                CRCError,
                FrameError,
                ResponseError,  # a reply that is not this request's: it came late
            ) as e:
                last_error = e
                if isinstance(e, (ReadTimeoutError, ModbusTimeoutError)):
                    self._note_silence(request.slave_id)
                else:
                    self._silent_run[request.slave_id] = 0  # it answered, if badly
                logger.warning(f"Modbus request failed (attempt {attempt + 1}/{tries}): {e}")
            finally:
                self._last_frame_end = time.perf_counter()
                self._bus.release()
            # Without the bus: an urgent request goes in between two attempts
            if attempt < tries - 1:
                time.sleep(self._frame_interval * 2)

        # All attempts failed
        if last_error is None or isinstance(last_error, (ReadTimeoutError, ModbusTimeoutError)):
            raise NoResponseError(request.slave_id, tries - 1)
        raise last_error

    def _note_silence(self, slave_id: int) -> None:
        """One attempt got no reply. Called with the bus held."""
        run = self._silent_run.get(slave_id, 0) + 1
        if run >= self._retries + 1:
            self._unanswered[slave_id] = self._unanswered.get(slave_id, 0) + 1
            run = 0
        self._silent_run[slave_id] = run

    def no_response_count(self, slave_id: int) -> int:
        """
        How many times a slave has left a whole request's worth of attempts
        (the retries plus one) in a row without any reply, on this connection.
        A drive that was switched off looks like that, and the position it
        reports afterwards is not the one it had.

        The attempts are counted wherever they come from: three single-attempt
        polls that all go unanswered count like one request with two retries,
        and one lost reply among answered ones counts for nothing.
        """
        return self._unanswered.get(slave_id, 0)

    def _exchange(
        self,
        request: ModbusRequest,
        expected_length: Optional[int],
    ) -> ModbusResponse:
        """One attempt: send the request and read its response. The caller holds the bus."""
        if not self.is_connected:
            raise ModbusError("Not connected to slave")

        self._wait_frame_interval()
        # Clear the receive buffer after the gap, not before it: the tail of
        # a late reply can still arrive while the bus is kept silent
        self._serial.flush_input()  # type: ignore
        self._send_frame(request.to_bytes())

        response = self._receive_response(
            request.slave_id,
            request.function_code,
            expected_length,
        )
        self._check_echo(request, response)
        return response

    @staticmethod
    def _check_echo(request: ModbusRequest, response: ModbusResponse) -> None:
        """
        A write is answered with its own echo: the address and the value
        (function 0x06), or the address and the number of registers (0x10).
        A well-formed frame that echoes something else is the reply to another
        request, arriving late, and says nothing about this write.

        Raises:
            ResponseError: the reply is not this request's echo
        """
        if response.is_exception or request.function_code not in (
            FunctionCode.WRITE_SINGLE_REGISTER,
            FunctionCode.WRITE_MULTIPLE_REGISTERS,
        ):
            return
        sent, echoed = request.data[:4], response.data[:4]
        if echoed != sent:
            address = int.from_bytes(sent[:2], "big")
            raise ResponseError(
                f"Slave {request.slave_id} answered the write to 0x{address:04X} with the "
                f"echo of another request (sent {sent.hex()}, echoed {echoed.hex()})",
                expected_slave_id=request.slave_id,
                received_slave_id=response.slave_id,
                expected_fc=request.function_code,
                received_fc=response.function_code,
            )

    def _wait_frame_interval(self) -> None:
        """
        Keep the bus silent for the frame interval since the last frame ended

        Spins instead of sleeping: the wait is under 2 ms, and a sleep that
        short lasts until the next timer tick, 15.6 ms on Windows, on every
        request.
        """
        deadline = self._last_frame_end + self._frame_interval
        while time.perf_counter() < deadline:
            pass

    def _send_frame(self, frame: bytes) -> None:
        """Send a frame"""
        if self._serial is None:
            raise ModbusError("Serial port not initialized")

        logger.debug(f"Send: {frame.hex()}")
        self._serial.write(frame)

    def _receive_response(
        self,
        expected_slave_id: int,
        expected_fc: int,
        expected_length: Optional[int] = None,
    ) -> ModbusResponse:
        """
        Receive a response

        Args:
            expected_slave_id: Expected slave address
            expected_fc: Expected function code
            expected_length: Expected response length

        Returns:
            ModbusResponse
        """
        if self._serial is None:
            raise ModbusError("Serial port not initialized")

        # First read the header (slave_id + fc)
        header = self._serial.read_until(2, timeout=self._timeout)
        if len(header) < 2:
            raise ModbusTimeoutError(self._timeout, expected_slave_id)

        slave_id = header[0]
        function_code = header[1]

        # Check the slave address
        if slave_id != expected_slave_id:
            raise SlaveIdMismatchError(expected_slave_id, slave_id)

        # Check whether this is an exception response
        is_exception = (function_code & 0x80) != 0

        if is_exception:
            # Exception response: read 1 byte exception code + 2 bytes CRC
            remaining = self._serial.read_until(3, timeout=self._timeout)
            raw_data = header + remaining
        else:
            # Normal response
            if expected_length is not None:
                # Read the remaining data
                remaining_length = expected_length - 2
                remaining = self._serial.read_until(remaining_length, timeout=self._timeout)
                raw_data = header + remaining
            else:
                # Decide the read strategy based on the function code
                raw_data = self._read_response_by_fc(header, function_code)

        logger.debug(f"Receive: {raw_data.hex()}")

        # Parse the response
        response = ModbusResponse.from_bytes(raw_data, validate_crc=True)

        # Check the function code (ignoring the exception flag)
        if not is_exception and (function_code & 0x7F) != (expected_fc & 0x7F):
            raise FunctionCodeMismatchError(expected_fc, function_code, slave_id)

        return response

    def _read_response_by_fc(self, header: bytes, function_code: int) -> bytes:
        """Read a response based on the function code"""
        if self._serial is None:
            raise ModbusError("Serial port not initialized")

        if function_code in (
            FunctionCode.READ_HOLDING_REGISTERS,
            FunctionCode.READ_INPUT_REGISTERS,
        ):
            # Read the byte count
            byte_count_data = self._serial.read_until(1, timeout=self._timeout)
            if len(byte_count_data) < 1:
                raise ModbusTimeoutError(self._timeout)

            byte_count = byte_count_data[0]
            # Read the data + CRC
            remaining = self._serial.read_until(byte_count + 2, timeout=self._timeout)
            return header + byte_count_data + remaining

        elif function_code in (
            FunctionCode.WRITE_SINGLE_REGISTER,
            FunctionCode.WRITE_MULTIPLE_REGISTERS,
        ):
            # Fixed length: address(2) + value/quantity(2) + CRC(2)
            remaining = self._serial.read_until(6, timeout=self._timeout)
            return header + remaining

        else:
            # For other function codes, try reading the default length
            remaining = self._serial.read_until(6, timeout=self._timeout)
            return header + remaining

    # ==================== High-level API ====================

    def read_holding_registers(
        self,
        slave_id: int,
        start_address: int,
        quantity: int,
    ) -> List[int]:
        """
        Read holding registers (FC=0x03)

        Args:
            slave_id: Slave address
            start_address: Start address
            quantity: Number of registers to read

        Returns:
            List of register values
        """
        request = FrameBuilder.build_read_holding_registers(slave_id, start_address, quantity)
        expected_length = calculate_response_length(FunctionCode.READ_HOLDING_REGISTERS, quantity)
        response = self.send_request(request, expected_length)
        response.raise_for_exception()
        return response.get_registers()

    def read_input_registers(
        self,
        slave_id: int,
        start_address: int,
        quantity: int,
    ) -> List[int]:
        """
        Read input registers (FC=0x04)

        Args:
            slave_id: Slave address
            start_address: Start address
            quantity: Number of registers to read

        Returns:
            List of register values
        """
        request = FrameBuilder.build_read_input_registers(slave_id, start_address, quantity)
        expected_length = calculate_response_length(FunctionCode.READ_INPUT_REGISTERS, quantity)
        response = self.send_request(request, expected_length)
        response.raise_for_exception()
        return response.get_registers()

    def write_single_register(
        self,
        slave_id: int,
        address: int,
        value: int,
    ) -> None:
        """
        Write a single register (FC=0x06)

        Args:
            slave_id: Slave address
            address: Register address
            value: Register value
        """
        request = FrameBuilder.build_write_single_register(slave_id, address, value)
        expected_length = calculate_response_length(FunctionCode.WRITE_SINGLE_REGISTER)
        response = self.send_request(request, expected_length)
        response.raise_for_exception()

    def write_multiple_registers(
        self,
        slave_id: int,
        start_address: int,
        values: List[int],
    ) -> None:
        """
        Write multiple registers (FC=0x10)

        Args:
            slave_id: Slave address
            start_address: Start address
            values: List of register values
        """
        request = FrameBuilder.build_write_multiple_registers(slave_id, start_address, values)
        expected_length = calculate_response_length(FunctionCode.WRITE_MULTIPLE_REGISTERS)
        response = self.send_request(request, expected_length)
        response.raise_for_exception()

    def read_register(self, slave_id: int, address: int) -> int:
        """
        Read a single holding register

        Args:
            slave_id: Slave address
            address: Register address

        Returns:
            Register value
        """
        values = self.read_holding_registers(slave_id, address, 1)
        return values[0]

    def write_register(self, slave_id: int, address: int, value: int) -> None:
        """
        Write a single register

        Args:
            slave_id: Slave address
            address: Register address
            value: Register value
        """
        self.write_single_register(slave_id, address, value)

    def read_register_32bit(self, slave_id: int, address: int, signed: bool = False) -> int:
        """
        Read a 32-bit register (2 consecutive registers)

        Args:
            slave_id: Slave address
            address: Start register address
            signed: Whether the value is a signed integer

        Returns:
            32-bit value
        """
        values = self.read_holding_registers(slave_id, address, 2)
        # NiMotion actually uses big-endian: low address = high word, high address = low word
        value = (values[0] << 16) | values[1]

        if signed and value >= 0x80000000:
            value -= 0x100000000

        return value

    def write_register_32bit(
        self,
        slave_id: int,
        address: int,
        value: int,
        signed: bool = False,
    ) -> None:
        """
        Write a 32-bit register (2 consecutive registers)

        Args:
            slave_id: Slave address
            address: Start register address
            value: 32-bit value
            signed: Whether the value is a signed integer

        Raises:
            ValueError: the value does not fit: 0 to 2**32 - 1 unsigned,
                -2**31 to 2**31 - 1 signed
        """
        low_end, high_end = (-(2**31), 2**31 - 1) if signed else (0, 2**32 - 1)
        if not low_end <= value <= high_end:
            kind = "signed" if signed else "unsigned"
            raise ServoValueError(
                f"{value} does not fit a {kind} 32-bit register (address 0x{address:04X})"
            )
        if value < 0:
            value += 0x100000000

        high = (value >> 16) & 0xFFFF
        low = value & 0xFFFF

        # NiMotion actually uses big-endian: low address = high word, high address = low word
        self.write_multiple_registers(slave_id, address, [high, low])

    def __enter__(self) -> "ModbusClient":
        """Context manager entry"""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:  # type: ignore
        """Context manager exit"""
        self.disconnect()
