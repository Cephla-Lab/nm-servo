"""
Motor class tests (Modbus client mocked)
"""

from unittest.mock import MagicMock

from servo_service.motor_control.motor import Motor


class TestSignedReads:
    """16-bit registers that hold signed values"""

    def test_torque_is_signed(self) -> None:
        client = MagicMock()
        client.read_register.return_value = 0xFFF6  # -10 => -1.0 % rated torque
        assert Motor(client, slave_id=4).read_torque() == -10

    def test_positive_torque_unchanged(self) -> None:
        client = MagicMock()
        client.read_register.return_value = 250
        assert Motor(client, slave_id=4).read_torque() == 250

    def test_operation_mode_display_is_signed(self) -> None:
        client = MagicMock()
        client.read_register.return_value = 0xFFFF  # NiMotion position mode (-1)
        assert Motor(client, slave_id=4).read_operation_mode() == -1
