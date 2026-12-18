"""
The base of every error this library raises on purpose

    try:
        service.move_to(30.0)
    except ServoError as e:
        ...

MotorError (motor_control), ModbusError (modbus_rtu) and SerialCommError
(serial_comm) all derive from ServoError. The two below are for what used to
be a plain ValueError or RuntimeError: they are still one, so an older
`except ValueError` keeps catching them.
"""


class ServoError(Exception):
    """Base of every error the library raises on purpose"""


class ServoValueError(ServoError, ValueError):
    """An argument or a configuration value the library refuses"""


class ConnectError(ServoError, RuntimeError):
    """The connection could not be made: an axis does not answer"""
