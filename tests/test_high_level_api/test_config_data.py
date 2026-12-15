"""
Rig data has one way in: ServoService(axis_configs=...). The library keeps a
table for each stage it knows; a rig that differs overrides fields in its own
copy, and nothing in the library has to be edited to change a number.
"""

import dataclasses
import itertools

import pytest

from servo_service import AxisConfig, AxisName, ServoService
from servo_service.high_level_api.axis_config import DEFAULT_AXIS_CONFIGS
from servo_service.motor_control.registers import DIFunction, DOFunction
from servo_service.motor_control.registers import Registers as R
from servo_service.rigs import ISS_AXES, TILTER_AXES, XYG321A_AXES
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

X1, Y2, Z3, Z4, T5 = AxisName.X1, AxisName.Y2, AxisName.Z3, AxisName.Z4, AxisName.T5

_urls = itertools.count()


@pytest.fixture(autouse=True)
def _fresh_buses():
    yield
    reset_buses()


@pytest.fixture
def connected():
    """connected(configs) -> (service, bus): a service on its own simulated bus"""
    services = []

    def make(configs):
        url = f"sim://config{next(_urls)}"
        bus = install_bus(url, SimulatedBus(configs.values(), time_scale=20.0))
        service = ServoService(port=url, axis_configs=configs)
        service.connect()
        services.append(service)
        return service, bus

    yield make
    for service in services:
        service.disconnect(halt=False)


def read32(bus, slave, register):
    high, low = bus.drive(slave).read(register.address, 2)
    return (high << 16) | low


def test_config_is_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        XYG321A_AXES[X1].stroke_max = 150.0


def test_a_rig_overrides_one_field():
    mine = dataclasses.replace(XYG321A_AXES[X1], stroke_max=150.0)

    assert mine.stroke_max == 150.0
    assert mine.stroke_min == XYG321A_AXES[X1].stroke_min
    assert XYG321A_AXES[X1].stroke_max == 200.0  # the library's table is untouched


def test_an_unknown_field_is_named():
    with pytest.raises(TypeError, match="strok_max"):
        dataclasses.replace(XYG321A_AXES[X1], strok_max=1)


def test_an_overridden_limit_is_the_one_enforced(connected):
    # What a rig does to narrow an axis: no edit in the library
    service, _ = connected({Y2: dataclasses.replace(XYG321A_AXES[Y2], stroke_max=60.0)})
    service.enable()

    with pytest.raises(ValueError, match="60"):
        service.move_to(80.0, require_homed=False)

    service.move_to(59.0, require_homed=False)
    assert service.get_position() == pytest.approx(59.0, abs=0.01)


def test_position_window_is_written(connected):
    _, bus = connected({Y2: dataclasses.replace(XYG321A_AXES[Y2], position_window=0.01)})

    assert read32(bus, 2, R.POSITION_WINDOW) == 131  # 0.01 mm at 13107.2 counts per mm


def test_position_window_is_left_alone_unless_given(connected):
    url = f"sim://config{next(_urls)}"
    bus = install_bus(url, SimulatedBus([XYG321A_AXES[Y2]], time_scale=20.0))
    before = read32(bus, 2, R.POSITION_WINDOW)
    service = ServoService(port=url, axis_configs={Y2: XYG321A_AXES[Y2]})
    service.connect()
    try:
        assert XYG321A_AXES[Y2].position_window is None
        assert read32(bus, 2, R.POSITION_WINDOW) == before
    finally:
        service.disconnect(halt=False)


def test_one_table_per_stage():
    assert list(ISS_AXES) == [Z4]
    assert list(XYG321A_AXES) == [X1, Y2, Z3]
    assert list(TILTER_AXES) == [T5]
    for table in (ISS_AXES, XYG321A_AXES, TILTER_AXES):
        for axis, config in table.items():
            assert config.name == axis


def test_default_table_has_no_tilter():
    # T5's values are still provisional: it is offered only by the tilt window
    assert set(DEFAULT_AXIS_CONFIGS) == {Z4, X1, Y2, Z3}
    assert next(iter(DEFAULT_AXIS_CONFIGS)) == Z4  # still the default current axis
    assert DEFAULT_AXIS_CONFIGS[Y2] is XYG321A_AXES[Y2]


def test_two_services_do_not_share_a_config(connected):
    changed, _ = connected({X1: dataclasses.replace(XYG321A_AXES[X1], stroke_max=150.0)})
    plain, _ = connected({X1: XYG321A_AXES[X1]})

    assert changed.get_axis_config(X1).stroke_max == 150.0
    assert plain.get_axis_config(X1).stroke_max == 200.0
    assert ServoService().get_axis_config(X1).stroke_max == 200.0


def test_tables_name_the_input_and_output_functions():
    y2 = XYG321A_AXES[Y2]
    assert y2.di2_function is DIFunction.NEGATIVE_LIMIT and y2.di2_function == 15
    assert y2.di3_function is DIFunction.POSITIVE_LIMIT and y2.di3_function == 14
    assert TILTER_AXES[T5].di1_function is DIFunction.HOME_SWITCH
    assert (DOFunction.GENERAL, DOFunction.BRAKE) == (1, 5)


def test_a_brake_on_another_output_is_refused_when_the_config_is_built():
    with pytest.raises(ValueError, match="DO1"):
        dataclasses.replace(ISS_AXES[Z4], brake_do_number=2)


def test_a_config_needs_only_what_moves_the_axis():
    # The datasheet figures (accuracy, payload) are optional: nothing uses them
    config = AxisConfig(
        name=Y2,
        slave_id=2,
        model="any",
        motor_power=100,
        has_brake=False,
        ball_screw_lead=10.0,
        max_velocity=100.0,
        stroke_min=0.0,
        stroke_max=50.0,
        encoder_resolution=131072,
    )

    assert config.positioning_accuracy is None and config.max_payload_vertical is None
    assert config.position_window is None
