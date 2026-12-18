"""
Everything the library raises on purpose is a ServoError, so a caller needs one
except clause. The errors that used to be a plain ValueError or RuntimeError
still are one as well, so older except clauses keep catching them.
"""

import inspect

import pytest

import servo_service
from servo_service import (
    AxisName,
    ConnectError,
    ModbusError,
    MotorError,
    SerialCommError,
    ServoError,
    ServoService,
    ServoValueError,
    high_level_api,
    modbus_rtu,
    motor_control,
    serial_comm,
)
from servo_service.modbus_rtu import ModbusTimeoutError
from servo_service.serial_comm import SerialPort
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

Y2 = AxisName.Y2
PACKAGES = (servo_service, high_level_api, motor_control, modbus_rtu, serial_comm)


def exported_exceptions():
    found = {}
    for package in PACKAGES:
        for name in package.__all__:
            thing = getattr(package, name)
            if inspect.isclass(thing) and issubclass(thing, BaseException):
                found[f"{package.__name__}.{name}"] = thing
    return sorted(found.items())


@pytest.mark.parametrize("name, error", exported_exceptions())
def test_every_public_exception_is_a_servo_error(name, error):
    assert issubclass(error, ServoError), name


def test_there_are_exceptions_to_check():
    names = [name for name, _ in exported_exceptions()]
    assert len(names) > 25
    for expected in ("MotorError", "ModbusError", "SerialCommError", "NotHomedError"):
        assert any(name.endswith("." + expected) for name in names)


def test_the_three_families_share_the_base():
    for family in (MotorError, ModbusError, SerialCommError):
        assert issubclass(family, ServoError)
    assert issubclass(ServoValueError, ValueError) and issubclass(ServoValueError, ServoError)
    assert issubclass(ConnectError, RuntimeError) and issubclass(ConnectError, ServoError)


def test_old_except_clauses_still_catch(make_service):
    service, bus = make_service()

    with pytest.raises(ValueError) as stroke:  # as callers caught it before
        service.move_to(1000.0)
    assert isinstance(stroke.value, ServoError)

    silent = ServoService(port=service._port, axis_configs={Y2: service.get_axis_config(Y2)})
    service.disconnect()
    bus.set_online(2, False)
    with pytest.raises(RuntimeError) as connect:
        silent.connect()
    assert isinstance(connect.value, ConnectError)


def test_a_bad_argument_is_a_servo_error(make_service):
    service, _ = make_service()

    for call in (
        lambda: service.move_to(10.0, velocity_mm_s=-1.0),
        lambda: service.get_motor(AxisName.Z4),  # not configured
        lambda: ServoService().connect(),  # no port
    ):
        with pytest.raises(ServoValueError):
            call()


def test_port_errors_are_servo_errors():
    port = SerialPort(port="sim://errors")
    install_bus("sim://errors", SimulatedBus())
    try:
        with pytest.raises(ServoError):
            port.write(b"\x01")  # never opened
    finally:
        reset_buses()


def test_the_modbus_timeout_no_longer_shadows_the_builtin():
    assert ModbusTimeoutError.__name__ == "ModbusTimeoutError"
    assert not issubclass(ModbusTimeoutError, TimeoutError)  # the builtin
    assert modbus_rtu.TimeoutError is ModbusTimeoutError  # the old name still resolves
    assert "TimeoutError" not in modbus_rtu.__all__
    assert "ModbusTimeoutError" in modbus_rtu.__all__
