"""
The bus is shared by every axis: a stop goes ahead of queued requests, and is
not held up by the retries to an axis that has stopped answering
"""

import threading
import time

import pytest

from servo_service import AxisName
from servo_service.modbus_rtu import NoResponseError
from servo_service.modbus_rtu import client as client_module
from servo_service.motor_control.registers import Registers as R

X1, Y2 = AxisName.X1, AxisName.Y2
STATUS = R.STATUS_WORD.address


def in_thread(fn):
    thread = threading.Thread(target=fn, daemon=True)
    thread.start()
    return thread


def test_urgent_goes_before_queued_requests():
    lock = client_module._BusLock()
    lock.acquire()
    order = []

    def waiter(name, urgent):
        lock.acquire(urgent=urgent)
        order.append(name)
        lock.release()

    waiters = [in_thread(lambda i=i: waiter(f"normal {i}", False)) for i in range(3)]
    time.sleep(0.1)  # the three are queued
    waiters.append(in_thread(lambda: waiter("urgent", True)))
    time.sleep(0.1)
    lock.release()
    for thread in waiters:
        thread.join(5.0)

    assert order[0] == "urgent"
    assert sorted(order[1:]) == ["normal 0", "normal 1", "normal 2"]


def test_stop_does_not_wait_behind_a_silent_axis(make_service):
    service, bus = make_service(axes=(X1, Y2), time_scale=1.0)
    service.enable(X1)
    bus.set_online(2, False)  # Y2 unplugged
    polling = threading.Event()

    def poll_y2():
        while not polling.is_set():
            try:
                service.get_axis_status(Y2)
            except Exception:
                pass

    poller = in_thread(poll_y2)
    try:
        service.jog(20.0, axis=X1)
        time.sleep(0.3)

        start = time.monotonic()
        service.stop(axis=X1, wait=False)
        took = time.monotonic() - start

        time.sleep(0.5)
        first = bus.drive(1).position()
        time.sleep(0.2)
        at_rest = bus.drive(1).position() == first
    finally:
        polling.set()
        poller.join(10.0)

    assert took < 0.35
    assert at_rest


def test_retry_releases_the_bus(make_service):
    service, bus = make_service(axes=(X1, Y2), time_scale=1.0)
    client = service.get_modbus_client()
    bus.set_online(2, False)
    errors = []

    def read_silent():
        try:
            client.read_register(2, STATUS)
        except NoResponseError as e:
            errors.append(e)

    retrying = in_thread(read_silent)
    time.sleep(0.02)  # its first attempt is on the bus

    start = time.monotonic()
    with client.urgent():
        client.read_register(1, STATUS)
    took = time.monotonic() - start
    still_retrying = retrying.is_alive()
    retrying.join(10.0)

    assert took < 0.25
    assert still_retrying  # the urgent read went in between its attempts
    assert len(errors) == 1


def test_attempts_limits_the_tries(make_service):
    service, bus = make_service(axes=(X1, Y2), time_scale=1.0)
    client = service.get_modbus_client()
    bus.set_online(2, False)

    start = time.monotonic()
    with client.attempts(1):
        with pytest.raises(NoResponseError):
            client.read_register(2, STATUS)

    assert time.monotonic() - start < 0.2


def test_no_sleep_per_request(make_service, monkeypatch):
    service, _ = make_service()
    client = service.get_modbus_client()
    sleep = time.sleep
    slept = []

    def recording(seconds):
        slept.append(seconds)
        sleep(seconds)

    # On Windows a sleep lasts until the next 15.6 ms timer tick
    monkeypatch.setattr(client_module.time, "sleep", recording)

    for _ in range(100):
        client.read_register(2, STATUS)

    assert slept == []


def test_frames_keep_the_silent_interval(make_service, monkeypatch):
    service, bus = make_service()
    client = service.get_modbus_client()
    handle_frame = bus.handle_frame
    began, ended = [], []

    def timed(frame):
        began.append(time.perf_counter())
        response = handle_frame(frame)
        ended.append(time.perf_counter())
        return response

    monkeypatch.setattr(bus, "handle_frame", timed)

    for _ in range(20):
        client.read_register(2, STATUS)

    gaps = [start - end for start, end in zip(began[1:], ended)]
    # Modbus over serial line 2.5.1.1: 1.75 ms of silence between frames above 19200 baud
    assert min(gaps) >= 0.00175


def test_the_bus_goes_to_the_thread_that_waited(make_service):
    lock = client_module._BusLock()
    order = []
    lock.acquire()

    def waiter():
        lock.acquire()
        order.append("the waiter")
        lock.release()

    waiting = in_thread(waiter)
    time.sleep(0.1)  # it is queued

    # Give the bus up and ask for it again at once, as back-to-back requests do
    lock.release()
    lock.acquire()
    order.append("the thread that had it")
    lock.release()
    waiting.join(5.0)

    assert order == ["the waiter", "the thread that had it"]


def test_a_thread_reading_back_to_back_does_not_keep_the_bus(make_service):
    service, _ = make_service(axes=(X1, Y2))
    client = service.get_modbus_client()
    done = threading.Event()
    counts = {"busy": 0, "other": 0}

    def read(name, slave):
        while not done.is_set():
            client.read_register(slave, STATUS)
            counts[name] += 1

    busy = in_thread(lambda: read("busy", 1))
    time.sleep(0.05)
    other = in_thread(lambda: read("other", 2))
    time.sleep(0.5)
    done.set()
    busy.join(5.0)
    other.join(5.0)

    assert counts["other"] >= counts["busy"] / 4


def test_an_urgent_request_queues_while_another_reply_is_awaited(make_service, monkeypatch):
    service, bus = make_service(axes=(X1, Y2), time_scale=1.0)
    client = service.get_modbus_client()
    bus.set_online(2, False)
    acquire = client._bus.acquire
    asked = []

    def recording(urgent=False):
        if urgent:
            asked.append(time.monotonic())
        acquire(urgent)

    monkeypatch.setattr(client._bus, "acquire", recording)

    def read_silent():
        with pytest.raises(NoResponseError):
            client.read_register(2, STATUS)

    silent = in_thread(read_silent)
    time.sleep(0.02)  # its first attempt waits 0.1 s for a reply, holding the port

    start = time.monotonic()
    with client.urgent():
        client.read_register(1, STATUS)
    silent.join(10.0)

    # It asked for the bus at once: it did not first wait for the port to be free
    assert asked[0] - start < 0.05
