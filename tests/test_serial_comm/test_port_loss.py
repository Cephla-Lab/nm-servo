"""
A port that is lost (the USB adapter unplugged) is reported as lost, at once:
not as a drive that does not answer, after every retry has timed out
"""

import time
from unittest.mock import MagicMock, patch

import pytest
from serial import SerialException, SerialTimeoutException

from servo_service import AxisName, ServoError
from servo_service.serial_comm import (
    PortAccessError,
    PortDisconnectedError,
    PortNotOpenError,
    ReadTimeoutError,
    SerialPort,
    SerialPortError,
    WriteError,
)

Y2 = AxisName.Y2
GONE = SerialException("device reports readiness to read but returned no data")


def open_port(fake):
    port = SerialPort(port="/dev/ttyUSB7", timeout=0.05)
    with patch("serial.Serial", return_value=fake):
        port.open()
    return port


def fake_serial(**attributes):
    fake = MagicMock()
    fake.is_open = True
    fake.configure_mock(**attributes)
    return fake


@pytest.mark.parametrize("read", ["read", "read_all", "read_until"])
def test_a_read_error_closes_the_port_and_raises(read):
    fake = fake_serial(in_waiting=4)
    fake.read.side_effect = GONE
    port = open_port(fake)

    with pytest.raises(PortDisconnectedError) as failure:
        getattr(port, read)(4) if read != "read_all" else port.read_all()

    assert "/dev/ttyUSB7" in str(failure.value) and "returned no data" in str(failure.value)
    assert isinstance(failure.value, SerialPortError) and isinstance(failure.value, ServoError)
    assert not port.is_open  # was: still "open", and the read returned b""
    fake.close.assert_called_once()
    with pytest.raises(PortNotOpenError):
        port.read(1)


def test_a_write_error_closes_the_port_and_raises():
    fake = fake_serial()
    fake.write.side_effect = SerialException("write failed: [Errno 5] Input/output error")
    port = open_port(fake)

    with pytest.raises(PortDisconnectedError):
        port.write(b"\x01\x03")

    assert not port.is_open


def test_a_write_that_times_out_leaves_the_port_open():
    fake = fake_serial()
    fake.write.side_effect = SerialTimeoutException("Write timeout")
    port = open_port(fake)

    with pytest.raises(WriteError):
        port.write(b"\x01\x03")

    assert port.is_open


def test_unplug_during_a_blocking_move_ends_the_wait(make_service, monkeypatch):
    service, _ = make_service(time_scale=1.0)
    service.enable()
    serial = service._serial_port._serial
    read = serial.read
    reads = []

    def unplugged_after_a_while(size=1):
        reads.append(size)
        if len(reads) > 20:
            raise GONE
        return read(size)

    monkeypatch.setattr(serial, "read", unplugged_after_a_while)

    start = time.monotonic()
    with pytest.raises(PortDisconnectedError):
        service.move_to(service.get_position() + 40.0, velocity_mm_s=5.0)  # 8 s

    # was: NoResponseError, after three attempts of 0.1 s for every request
    assert time.monotonic() - start < 1.0
    assert not service.is_connected
    service.disconnect()  # returns, with nothing left to halt
    assert service._serial_port is None


def test_the_client_does_not_retry_a_lost_port(make_service, monkeypatch):
    service, _ = make_service()
    calls = []

    def gone(size=1):
        calls.append(size)
        raise GONE

    monkeypatch.setattr(service._serial_port._serial, "read", gone)

    with pytest.raises(PortDisconnectedError):
        service.get_position()

    assert len(calls) == 1


@pytest.mark.parametrize("name, exclusive", [("posix", True), ("nt", False)])
def test_open_is_exclusive_on_posix(monkeypatch, name, exclusive):
    # Two programs on one RS-485 adapter corrupt each other's frames
    monkeypatch.setattr("servo_service.serial_comm.serial_port.os.name", name)
    port = SerialPort(port="/dev/ttyUSB7")

    with patch("serial.Serial", return_value=fake_serial()) as serial_class:
        port.open()

    arguments = serial_class.call_args.kwargs
    assert ("exclusive" in arguments) == exclusive
    if exclusive:
        assert arguments["exclusive"] is True


def test_a_port_another_program_holds_is_an_access_error():
    port = SerialPort(port="/dev/ttyUSB7")
    refused = SerialException(
        "[Errno 11] Could not exclusively lock port /dev/ttyUSB7: "
        "[Errno 11] Resource temporarily unavailable"
    )

    with patch("serial.Serial", side_effect=refused):
        with pytest.raises(PortAccessError):
            port.open()


def test_open_passes_the_line_settings():
    port = SerialPort(port="/dev/ttyUSB7")

    with patch("serial.Serial", return_value=fake_serial()) as serial_class:
        port.open()

    arguments = serial_class.call_args.kwargs
    assert arguments["baudrate"] == 115200
    assert (arguments["bytesize"], arguments["parity"], arguments["stopbits"]) == (8, "N", 1)


def test_read_until_does_not_reconfigure_the_port():
    class CountingSerial:
        """One byte per read; counts assignments to timeout"""

        is_open = True
        assignments = 0

        def __init__(self):
            object.__setattr__(self, "_timeout", 0.05)

        @property
        def timeout(self):
            return self._timeout

        @timeout.setter
        def timeout(self, value):
            type(self).assignments += 1
            object.__setattr__(self, "_timeout", value)

        def read(self, size=1):
            return b"\x55"

        def close(self):
            pass

    port = open_port(CountingSerial())

    assert port.read_until(5) == b"\x55" * 5  # five passes

    # was: twice per pass, and each is a system call that reconfigures the port
    assert CountingSerial.assignments == 0


def test_read_until_still_times_out():
    fake = fake_serial()
    fake.read.return_value = b""
    port = open_port(fake)

    with pytest.raises(Exception) as failure:
        port.read_until(4, timeout=0.02)

    assert type(failure.value).__name__ == "ReadTimeoutError"
    assert port.is_open


# ---------------------------------------------------------------- found by review


@pytest.mark.parametrize("call", ["flush_input", "flush_output", "in_waiting"])
def test_a_lost_port_found_by_a_flush_is_a_lost_port(call):
    # On Linux the buffer flush before each request is the first call to fail
    # on an unplugged adapter, with termios.error (an OSError's cousin)
    fake = fake_serial()
    gone = OSError(5, "Input/output error")
    fake.reset_input_buffer.side_effect = gone
    fake.reset_output_buffer.side_effect = gone
    type(fake).in_waiting = property(lambda self: (_ for _ in ()).throw(gone))
    port = open_port(fake)

    with pytest.raises(PortDisconnectedError):
        getattr(port, call)() if call != "in_waiting" else port.in_waiting

    assert not port.is_open  # was: a raw OSError, and the port still "open"


def test_a_request_on_a_port_lost_at_the_flush_raises_a_servo_error(make_service, monkeypatch):
    service, _ = make_service()

    def gone():
        raise OSError(5, "Input/output error")

    monkeypatch.setattr(service._serial_port._serial, "reset_input_buffer", gone, raising=False)

    with pytest.raises(PortDisconnectedError):
        service.get_position()

    assert not service.is_connected
    service.disconnect()


def test_a_read_that_timed_out_is_not_waited_for_a_second_time(monkeypatch):
    # Windows: the clock a program can read steps every 15.6 ms, and a wait may
    # end a step early. A read that had just timed out then looked like "not
    # yet" and was waited for again: a silent drive cost 0.2 s, not 0.1 s.
    fake = fake_serial()
    fake.read.side_effect = [b"", AssertionError("the read was waited for a second time")]
    port = open_port(fake)  # timeout 0.05
    clock = [100.0]  # then 47 ms later, for good: one step short of the timeout
    monkeypatch.setattr(time, "monotonic", lambda: clock.pop() if clock else 100.047)

    with pytest.raises(ReadTimeoutError):
        port.read_until(2)

    assert fake.read.call_count == 1


def test_a_timeout_longer_than_the_ports_own_is_waited_out(monkeypatch):
    # The silence is counted in port timeouts (0.05 s each here), against the
    # timeout the caller asked for: a reply after two of them is still in time
    fake = fake_serial()
    fake.read.side_effect = [b"", b"", b"\x01\x02"]
    port = open_port(fake)
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)  # a clock that stands still

    assert port.read_until(2, timeout=0.2) == b"\x01\x02"
