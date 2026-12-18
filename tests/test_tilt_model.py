"""
Tilt bring-up model: drive scale, identity, Apply checks and the CSV log, on the simulator
"""

import dataclasses
import io
import itertools

import pytest

from servo_gui.i18n import tr
from servo_gui.tilt_model import (
    CSV_COLUMNS,
    T5,
    T5_ADDRESS,
    Scale,
    apply_checks,
    apply_refusal,
    identity_warnings,
    is_stationary,
    read_identity,
    read_reading,
    readback_mismatches,
    record_row,
    tilt_config,
    wait_for_standstill,
    write_csv,
)
from servo_service import ServoService
from servo_service.motor_control.registers import Registers as R
from servo_service.simulation import SimulatedBus, install_bus, reset_buses

_urls = itertools.count()


@pytest.fixture(autouse=True)
def _fresh_buses():
    yield
    reset_buses()


def connect(initialize=False):
    url = f"sim://tilt-model{next(_urls)}"
    bus = install_bus(url, SimulatedBus([tilt_config()], time_scale=20.0, commissioned=False))
    service = ServoService(port=url, axis_configs={T5: tilt_config()})
    service.current_axis = T5
    # A factory drive, as the bring-up window meets it: its Apply writes the scaling too
    service.connect(initialize=initialize, overwrite_scaling=True)
    return service, bus


def test_scale_turns_counts_into_degrees():
    scale = Scale((131072, 1), (1, 1), 0x00)
    assert scale.angle(131072) == pytest.approx(360.0)
    assert scale.angle(-364) == pytest.approx(-1.0, abs=0.01)
    assert Scale((10000, 1), (1, 1), 0).angle(2500) == pytest.approx(90.0)
    assert Scale((0, 1), (1, 1), 0).angle(5) is None
    assert scale.describe() == "131072/1"


def test_standstill_is_judged_by_position():
    service, _bus = connect(initialize=True)
    try:
        motor = service.get_motor()
        assert is_stationary(motor)
        motor.enable()
        per_degree = 131072 / 360
        target = motor.read_position() + round(5 * per_degree)
        motor.move_absolute(target, round(0.5 * per_degree), wait=False)  # 0.5 deg/s
        assert motor.read_velocity() == 0  # 0.08 rpm: 606Ch cannot see it
        assert not is_stationary(motor)
        service.stop(wait=False)
        assert wait_for_standstill(motor, timeout=3.0)
    finally:
        service.disconnect()


def test_identity_of_a_factory_drive():
    service, _bus = connect()
    try:
        identity = read_identity(service.get_motor())
        assert identity.address == T5_ADDRESS
        assert identity.scale.resolution == (10000, 1)
        assert identity.encoder_bits == 17
        assert identity.control_mode == 4
        assert identity.software_limits == (-65535, 65535)
        assert identity.inputs == ((0, 0), (0, 0), (0, 0))
        warnings = identity_warnings(identity, tilt_config())
        assert len(warnings) == 1 and "608Fh" in warnings[0]
    finally:
        service.disconnect()


def test_voltage_warnings():
    service, bus = connect()
    try:
        drive = bus.drive(T5_ADDRESS)
        drive.read_overrides[R.BUS_VOLTAGE.address] = 240  # 24.0 V against rated 48 V
        drive.read_overrides[R.UNDER_VOLTAGE_POINT.address] = 24
        warnings = identity_warnings(read_identity(service.get_motor()), tilt_config())
        assert any("Save" in w for w in warnings)
        assert any("Under-voltage" in w for w in warnings)
    finally:
        service.disconnect()


def test_apply_checks_cover_the_writes():
    names = {c.name for c in apply_checks(tilt_config())}
    assert {
        "CONTROL_MODE",
        "ENCODER_RESOLUTION_NUM",
        "POLARITY",
        "DI1_FUNCTION",
        "DI1_LOGIC",
        "PROFILE_VELOCITY",
        "QUICK_STOP_DECELERATION",
        "MAX_ACCELERATION",  # the motion limits come with expected_values() (PR #12)
        "SOFTWARE_LIMIT_MIN",
        "SOFTWARE_LIMIT_MAX",
    } <= names
    assert "POSITION_RESTORE_MODE" not in names  # waits for the bench
    assert "SOFTWARE_LIMIT_MIN" not in {
        c.name for c in apply_checks(tilt_config(), include_limits=False)
    }
    opened = {c.name: c.expected for c in apply_checks(tilt_config(open_limits=True))}
    assert (opened["SOFTWARE_LIMIT_MIN"], opened["SOFTWARE_LIMIT_MAX"]) == (-(2**31), 2**31 - 1)


def test_readback_passes_after_initialize_and_names_a_difference():
    service, bus = connect(initialize=True)
    try:
        motor = service.get_motor()
        checks = apply_checks(tilt_config())
        assert readback_mismatches(motor, checks) == []
        bus.drive(T5_ADDRESS).read_overrides[R.POLARITY.address] = 0x40
        found = readback_mismatches(motor, checks)
        assert len(found) == 1 and "POLARITY" in found[0]
    finally:
        service.disconnect()


def test_apply_refusal():
    service, _bus = connect()
    try:
        motor = service.get_motor()
        identity = read_identity(motor)
        reading = read_reading(motor)
        assert apply_refusal(reading, identity, tilt_config(open_limits=True)) is None
        # At the factory scale (10000/turn) the mid-stroke start reads -491.51 degrees
        refusal = apply_refusal(reading, identity, tilt_config())
        assert refusal is not None and "-491.51" in refusal
        moving = dataclasses.replace(reading, rpm=3)
        assert apply_refusal(moving, identity, tilt_config(open_limits=True)) == tr(
            "tilt.refuse_moving"
        )
        motor.enable()
        enabled = read_reading(motor)
        assert enabled.enabled
        assert apply_refusal(enabled, identity, tilt_config(open_limits=True)) == tr(
            "tilt.refuse_enabled"
        )
    finally:
        service.disconnect()


def test_record_row_and_csv():
    service, _bus = connect()
    try:
        motor = service.get_motor()
        row = record_row(
            "12:00:00", "step 1", T5_ADDRESS, read_identity(motor), read_reading(motor), None
        )
        assert row["6064h"] == -13653 and row["608Fh:01"] == 10000  # -37.5 degrees
        assert row["angle_deg"] == "-491.5080"
        assert row["applied"] == "no"
        stream = io.StringIO()
        write_csv([row], stream)
        header, values = stream.getvalue().splitlines()
        assert header.split(",") == list(CSV_COLUMNS)
        assert "step 1" in values
    finally:
        service.disconnect()
