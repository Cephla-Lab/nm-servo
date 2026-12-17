"""
ServoService tests (serial port and motors mocked)
"""

import dataclasses
import math
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS, AxisName
from servo_service.high_level_api.servo_service import ServoService
from servo_service.motor_control import HomingMethod, MotorError, MotorStateError, Registers
from servo_service.rigs import TILTER_AXES

ALL_AXES = {**DEFAULT_AXIS_CONFIGS, **TILTER_AXES}


class TestConnect:
    """connect() must not leave the port open when it fails"""

    def test_port_closed_when_parameter_init_fails(self) -> None:
        serial_port = MagicMock()
        with (
            patch(
                "servo_service.high_level_api.servo_service.SerialPort", return_value=serial_port
            ),
            patch.object(ServoService, "_verify_motor_communication"),
            patch.object(ServoService, "_require_scaling"),
            patch.object(
                ServoService,
                "initialize_motor_parameters",
                side_effect=RuntimeError("write failed"),
            ),
        ):
            service = ServoService(port="COM_TEST")
            with pytest.raises(RuntimeError, match="write failed"):
                service.connect()

        serial_port.close.assert_called()
        assert service.is_connected is False


class TestPlannedWrites:
    """What an axis' set-up makes sure of on connect, and in which order"""

    def _planned(self, axis: AxisName, **changes: object) -> list:
        config = dataclasses.replace(ALL_AXES[axis], **changes)  # type: ignore[arg-type]
        return ServoService._planned_writes(config)

    def test_zero_polarity_is_written(self) -> None:
        # Polarity 0x00 is still made sure of, so that a value left in the
        # drive by an earlier configuration is cleared.
        planned = self._planned(AxisName.Z3, driver_polarity=0x00)
        assert (Registers.POLARITY, 0x00) in planned

    def test_z4_polarity(self) -> None:
        assert (Registers.POLARITY, 0x80) in self._planned(AxisName.Z4)

    def test_servo_axes_write_no_stepper_registers(self) -> None:
        registers = [register for register, _ in self._planned(AxisName.X1)]
        for stepper_only in (
            Registers.POSITION_RESTORE_MODE,
            Registers.RESTORE_BLOCKING_POSITION,
            Registers.SOFTWARE_LIMIT_MIN,
            Registers.SOFTWARE_LIMIT_MAX,
        ):
            assert stepper_only not in registers

    def test_t5_writes_its_limits_after_the_inputs(self) -> None:
        planned = self._planned(AxisName.T5)
        registers = [register for register, _ in planned]
        assert (Registers.DI1_FUNCTION, 31) in planned and (Registers.DI1_LOGIC, 0) in planned
        assert (Registers.SOFTWARE_LIMIT_MIN, -29855) in planned
        assert (Registers.SOFTWARE_LIMIT_MAX, 2549) in planned
        assert Registers.POSITION_RESTORE_MODE not in registers  # waits for the bench
        assert registers.index(Registers.SOFTWARE_LIMIT_MIN) > registers.index(Registers.DI3_LOGIC)

    def test_restore_settings_are_written_in_order_when_set(self) -> None:
        planned = self._planned(
            AxisName.T5, position_restore_mode=1, restore_blocking_position=5278
        )
        registers = [register for register, _ in planned]
        assert (
            registers.index(Registers.POSITION_RESTORE_MODE)
            < registers.index(Registers.RESTORE_BLOCKING_POSITION)
            < registers.index(Registers.SOFTWARE_LIMIT_MIN)
        )
        assert (Registers.POSITION_RESTORE_MODE, 1) in planned
        assert (Registers.RESTORE_BLOCKING_POSITION, 5278) in planned

    def test_open_limits_are_the_int32_extremes(self) -> None:
        planned = self._planned(AxisName.T5, drive_limit_min=-math.inf, drive_limit_max=math.inf)
        assert (Registers.SOFTWARE_LIMIT_MIN, -(2**31)) in planned
        assert (Registers.SOFTWARE_LIMIT_MAX, 2**31 - 1) in planned

    def test_a_restore_mode_the_drive_does_not_have_is_refused(self) -> None:
        with pytest.raises(ValueError, match="0 or 1"):
            self._planned(AxisName.T5, position_restore_mode=2)

    def test_drive_limits_the_wrong_way_round_are_refused(self) -> None:
        with pytest.raises(ValueError, match="above the maximum"):
            self._planned(AxisName.T5, drive_limit_min=10.0, drive_limit_max=-10.0)

    def test_cia402_mode_and_motion_profile(self) -> None:
        planned = self._planned(AxisName.Z4)
        assert planned[0] == (Registers.CONTROL_MODE, 0)
        # Z4: 13107.2 pulses/mm. The limits first: the drive caps the profile at them.
        first = planned.index((Registers.MAX_PROFILE_VELOCITY, round(500.0 * 13107.2)))
        assert planned[first : first + 7] == [
            (Registers.MAX_PROFILE_VELOCITY, round(500.0 * 13107.2)),
            (Registers.MAX_ACCELERATION, round(5000.0 * 13107.2)),
            (Registers.MAX_DECELERATION, round(5000.0 * 13107.2)),
            (Registers.PROFILE_VELOCITY, round(100.0 * 13107.2)),
            (Registers.PROFILE_ACCELERATION, round(500.0 * 13107.2)),
            (Registers.PROFILE_DECELERATION, round(500.0 * 13107.2)),
            (Registers.QUICK_STOP_DECELERATION, round(1000.0 * 13107.2)),
        ]

    def test_the_brake_output_follows_the_configuration(self) -> None:
        automatic = self._planned(AxisName.Z4)
        assert (Registers.DO1_FUNCTION, 5) in automatic and (Registers.DO1_LOGIC, 1) in automatic
        manual = self._planned(AxisName.Z4, brake_auto_control=False)
        assert (Registers.DO1_FUNCTION, 1) in manual
        no_brake = [register for register, _ in self._planned(AxisName.Y2)]
        assert Registers.DO1_FUNCTION not in no_brake

    def test_every_planned_register_has_the_size_its_value_needs(self) -> None:
        for axis in AxisName:
            for register, value in self._planned(axis):
                bits = 16 * register.size
                low, high = (
                    (-(2 ** (bits - 1)), 2 ** (bits - 1) - 1)
                    if register.signed
                    else (
                        0,
                        2**bits - 1,
                    )
                )
                assert low <= value <= high, (axis, register.name, value)


class TestHomingAndZero:
    """Spec section 7, rules 1 and 5"""

    def _run(self, axis: AxisName, action: Any, motor: MagicMock, configs: Any = None) -> Any:
        service = ServoService(axis_configs=configs or dict(ALL_AXES))
        service.current_axis = axis
        service._connected_axes = list(service._axis_configs)  # as after connect()
        with (
            patch.object(
                ServoService, "is_connected", new_callable=lambda: property(lambda self: True)
            ),
            patch.object(service, "get_motor", return_value=motor),
        ):
            return action(service)

    def test_home_refuses_an_axis_without_a_method(self) -> None:
        motor = MagicMock()
        with pytest.raises(ValueError):
            self._run(AxisName.T5, lambda s: s.home(AxisName.T5), motor)
        motor.home.assert_not_called()

    def test_home_with_an_explicit_method_is_allowed(self) -> None:
        motor = MagicMock()
        method = HomingMethod.CURRENT_POSITION_AS_HOME
        self._run(AxisName.T5, lambda s: s.home(AxisName.T5, method=method), motor)
        motor.home.assert_called_once()

    def test_home_all_skips_axes_without_a_method(self) -> None:
        motor = MagicMock()
        configs = {a: ALL_AXES[a] for a in (AxisName.Y2, AxisName.T5)}
        self._run(AxisName.Y2, lambda s: s.home_all(), motor, configs)
        assert motor.home.call_count == 1  # Y2 only

    def test_set_zero_clears_the_home_offset_first(self) -> None:
        motor = MagicMock()
        motor.read_di_physical_state.return_value = 0b111  # DI1 high: inactive
        motor.read_home_offset.return_value = 0
        motor.read_position.return_value = 0  # the zero was set
        motor.read_register.return_value = 20  # the position window
        self._run(AxisName.T5, lambda s: s.set_home_position(AxisName.T5), motor)
        names = [c[0] for c in motor.mock_calls]
        assert (
            names.index("set_home_offset") < names.index("set_homing_method") < names.index("home")
        )
        motor.set_home_offset.assert_called_once_with(0)

    def test_set_zero_refuses_while_the_home_input_is_active(self) -> None:
        motor = MagicMock()
        motor.read_di_physical_state.return_value = 0b110  # DI1 low: active (logic 0)
        with pytest.raises(MotorStateError):
            self._run(AxisName.T5, lambda s: s.set_home_position(AxisName.T5), motor)
        motor.set_home_offset.assert_not_called()
        motor.home.assert_not_called()

    def test_set_zero_stops_when_the_offset_does_not_read_back(self) -> None:
        motor = MagicMock()
        motor.read_di_physical_state.return_value = 0b111
        motor.read_home_offset.return_value = 12
        with pytest.raises(MotorError):
            self._run(AxisName.T5, lambda s: s.set_home_position(AxisName.T5), motor)
        motor.home.assert_not_called()

    def test_servo_axes_do_not_read_the_inputs(self) -> None:
        motor = MagicMock()
        motor.read_home_offset.return_value = 0
        motor.read_position.return_value = 0  # the zero was set
        motor.read_register.return_value = 20  # the position window
        self._run(AxisName.Y2, lambda s: s.set_home_position(AxisName.Y2), motor)
        motor.read_di_physical_state.assert_not_called()

    def test_servo_axes_clear_the_home_offset_too(self) -> None:
        motor = MagicMock()
        motor.read_home_offset.return_value = 0
        motor.read_position.return_value = 0  # the zero was set
        motor.read_register.return_value = 20  # the position window
        self._run(AxisName.Y2, lambda s: s.set_home_position(AxisName.Y2), motor)
        motor.set_home_offset.assert_called_once_with(0)
        names = [c[0] for c in motor.mock_calls]
        assert (
            names.index("set_home_offset")
            < names.index("read_home_offset")
            < names.index("set_homing_method")
        )
