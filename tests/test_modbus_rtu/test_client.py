"""
Modbus client tests
"""

import threading
import time
from typing import List, Optional

import pytest

from servo_service.modbus_rtu import (
    CRCError,
    ModbusExceptionResponse,
    NoResponseError,
    ResponseError,
    SlaveIdMismatchError,
)
from servo_service.modbus_rtu.client import ModbusClient
from servo_service.modbus_rtu.crc import append_crc
from servo_service.serial_comm import ReadTimeoutError


class FakeSlavePort:
    """
    Stands in for SerialPort with a slave that answers FC 0x03 reads.

    Each register reads back as its own address, so a response that ends up
    with the wrong request is detectable.
    """

    port_name = "FAKE"

    def __init__(self) -> None:
        self.is_open = True
        self._rx = bytearray()
        self._buf_lock = threading.Lock()

    def flush_input(self) -> None:
        with self._buf_lock:
            self._rx.clear()

    def write(self, frame: bytes) -> int:
        slave_id, function_code = frame[0], frame[1]
        address = int.from_bytes(frame[2:4], "big")
        quantity = int.from_bytes(frame[4:6], "big")
        body = bytes([slave_id, function_code, 2 * quantity]) + b"".join(
            ((address + i) & 0xFFFF).to_bytes(2, "big") for i in range(quantity)
        )
        time.sleep(0.001)  # bus turnaround; lets another thread run in between
        with self._buf_lock:
            self._rx += append_crc(body)
        return len(frame)

    def read_until(self, expected_length: int, timeout: Optional[float] = None) -> bytes:
        deadline = time.time() + (timeout or 0.1)
        while time.time() < deadline:
            with self._buf_lock:
                if len(self._rx) >= expected_length:
                    data = bytes(self._rx[:expected_length])
                    del self._rx[:expected_length]
                    return data
            time.sleep(0.0005)
        raise ReadTimeoutError(timeout or 0.1, expected_length, 0)

    def close(self) -> None:
        self.is_open = False


class TestModbusClientThreadSafety:
    """Concurrent requests must not see each other's responses"""

    def test_concurrent_reads_get_their_own_response(self) -> None:
        client = ModbusClient(
            serial_port=FakeSlavePort(),  # type: ignore[arg-type]
            timeout=0.05,
            retries=0,
            frame_interval=0.0005,
        )
        errors: List[str] = []

        def worker(base_address: int) -> None:
            for i in range(50):
                address = base_address + i
                try:
                    value = client.read_register(1, address)
                except Exception as e:  # noqa: BLE001 - collect everything for the assert
                    errors.append(f"0x{address:04X}: {e!r}")
                    continue
                if value != address:
                    errors.append(f"0x{address:04X}: got 0x{value:04X}")

        threads = [threading.Thread(target=worker, args=(base,)) for base in (0x0100, 0x0300)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []


SILENCE = b""  # a scripted reply: the slave does not answer


class Raw:
    """A scripted reply sent as it is, with whatever CRC it carries"""

    def __init__(self, frame: bytes) -> None:
        self.frame = frame


class ScriptedPort(FakeSlavePort):
    """
    Answers each request with the next scripted reply (a frame body, without
    CRC). None, and every request after the script has run out, gets the
    correct answer to a write: its echo.
    """

    def __init__(self, replies) -> None:  # type: ignore[no-untyped-def]
        super().__init__()
        self.replies = list(replies)
        self.requests: List[bytes] = []
        self.flushes = 0

    def flush_input(self) -> None:
        self.flushes += 1
        super().flush_input()

    def write(self, frame: bytes) -> int:
        self.requests.append(bytes(frame))
        reply = self.replies.pop(0) if self.replies else None
        if reply is None:
            reply = bytes(frame[:6])  # slave, function, address, value or count
        if reply is SILENCE:
            return len(frame)  # the slave does not answer
        with self._buf_lock:
            self._rx += reply.frame if isinstance(reply, Raw) else append_crc(reply)
        return len(frame)


def scripted_client(replies, retries=2):  # type: ignore[no-untyped-def]
    port = ScriptedPort(replies)
    client = ModbusClient(
        serial_port=port,  # type: ignore[arg-type]
        timeout=0.05,
        retries=retries,
        frame_interval=0.0005,
    )
    return client, port


CONTROL_WORD, STATUS_WORD = 0x0380, 0x0381


class TestWriteEcho:
    """A write is answered with its own echo; anything else is not its answer"""

    def test_a_stale_echo_is_retried(self) -> None:
        # The echo of a write to another register: a late reply to an earlier request
        stale = bytes([1, 0x06]) + STATUS_WORD.to_bytes(2, "big") + (0x000F).to_bytes(2, "big")
        client, port = scripted_client([stale, None])

        client.write_register(1, CONTROL_WORD, 0x000F)  # was: accepted as written

        assert len(port.requests) == 2
        assert port.flushes >= 2  # the buffer is cleared before the second attempt

    def test_an_echo_with_another_value_is_retried(self) -> None:
        other = bytes([1, 0x06]) + CONTROL_WORD.to_bytes(2, "big") + (0x0006).to_bytes(2, "big")
        client, port = scripted_client([other, None])

        client.write_register(1, CONTROL_WORD, 0x000F)

        assert len(port.requests) == 2

    def test_a_multiple_write_echo_is_checked(self) -> None:
        # Function 0x10 echoes the address and the number of registers
        short = bytes([1, 0x10]) + (0x03E8).to_bytes(2, "big") + (1).to_bytes(2, "big")
        client, port = scripted_client([short, None])

        client.write_register_32bit(1, 0x03E8, 123456)

        assert len(port.requests) == 2

    def test_a_reply_from_the_wrong_slave_is_retried(self) -> None:
        wrong = bytes([2, 0x06]) + CONTROL_WORD.to_bytes(2, "big") + (0x000F).to_bytes(2, "big")
        client, port = scripted_client([wrong, None])

        client.write_register(1, CONTROL_WORD, 0x000F)  # was: SlaveIdMismatchError at once

        assert len(port.requests) == 2

    def test_a_persistent_mismatch_raises(self) -> None:
        wrong = bytes([2, 0x06]) + CONTROL_WORD.to_bytes(2, "big") + (0x000F).to_bytes(2, "big")
        client, port = scripted_client([wrong] * 5)

        with pytest.raises(SlaveIdMismatchError):
            client.write_register(1, CONTROL_WORD, 0x000F)

        assert len(port.requests) == 3  # every attempt was used

    def test_a_persistent_stale_echo_raises(self) -> None:
        stale = bytes([1, 0x06]) + STATUS_WORD.to_bytes(2, "big") + (0x000F).to_bytes(2, "big")
        client, port = scripted_client([stale] * 5)

        with pytest.raises(ResponseError, match="0380"):
            client.write_register(1, CONTROL_WORD, 0x000F)

        assert len(port.requests) == 3

    def test_an_exception_reply_to_a_write_is_not_an_echo_error(self) -> None:
        refused = bytes([1, 0x86, 0x03])  # illegal data value
        client, port = scripted_client([refused])

        with pytest.raises(ModbusExceptionResponse):
            client.write_register(1, CONTROL_WORD, 0x000F)

        assert len(port.requests) == 1  # the drive answered: nothing to retry

    def test_bytes_that_arrive_during_the_frame_gap_are_dropped(  # type: ignore[no-untyped-def]
        self, monkeypatch
    ) -> None:
        client, port = scripted_client([None], retries=0)
        wait = client._wait_frame_interval

        def late_bytes_arrive() -> None:
            wait()
            with port._buf_lock:
                port._rx += b"\x07\x07\x07"  # the tail of a reply nobody waits for

        monkeypatch.setattr(client, "_wait_frame_interval", late_bytes_arrive)

        client.write_register(1, CONTROL_WORD, 0x000F)  # was: read as the header of the reply


def read_reply(value: int, slave: int = 1) -> bytes:
    """The body of the reply to a one-register read"""
    return bytes([slave, 0x03, 2]) + value.to_bytes(2, "big")


class TestRetries:
    """What the client does with a reply that is missing, damaged or a refusal"""

    def test_retry_then_success(self) -> None:
        client, port = scripted_client([SILENCE, read_reply(0x1234)])

        assert client.read_register(1, STATUS_WORD) == 0x1234
        assert len(port.requests) == 2
        assert client.no_response_count(1) == 0  # an answer came in the end

    def test_no_response_raises_after_all_attempts(self) -> None:
        client, port = scripted_client([SILENCE] * 5)

        with pytest.raises(NoResponseError) as failure:
            client.read_register(1, STATUS_WORD)

        assert len(port.requests) == 3  # one attempt and two retries
        assert failure.value.slave_id == 1
        assert client.no_response_count(1) == 1 and client.no_response_count(2) == 0

    def test_crc_error_is_retried(self) -> None:
        damaged = bytearray(append_crc(read_reply(0x1234)))
        damaged[3] ^= 0x01  # one bit, on the wire
        client, port = scripted_client([Raw(bytes(damaged)), read_reply(0x1234)])

        assert client.read_register(1, STATUS_WORD) == 0x1234
        assert len(port.requests) == 2

    def test_a_reply_damaged_every_time_is_a_crc_error(self) -> None:
        damaged = bytearray(append_crc(read_reply(0x1234)))
        damaged[3] ^= 0x01
        client, port = scripted_client([Raw(bytes(damaged))] * 5)

        with pytest.raises(CRCError):
            client.read_register(1, STATUS_WORD)

        assert len(port.requests) == 3
        assert client.no_response_count(1) == 0  # the slave did answer

    def test_exception_reply_carries_its_code(self) -> None:
        client, port = scripted_client([bytes([1, 0x83, 0x02])])  # illegal data address

        with pytest.raises(ModbusExceptionResponse) as failure:
            client.read_register(1, 0x7FFF)

        assert failure.value.exception_code == 0x02
        assert failure.value.slave_id == 1
        assert len(port.requests) == 1  # a refusal is an answer: not retried
