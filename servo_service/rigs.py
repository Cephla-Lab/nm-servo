"""
The stages this library knows, one table each

These are the numbers of the hardware: where the switches sit, what the screw
and the encoder are, how fast the stage has been run. The comments record how
each was measured.

A rig that differs in some number does not edit this file. It makes its own
copy with the field replaced and hands it to ServoService:

    import dataclasses
    from servo_service import AxisName, ServoService
    from servo_service.rigs import XYG321A_AXES

    axes = dict(XYG321A_AXES)
    axes[AxisName.Z3] = dataclasses.replace(axes[AxisName.Z3], stroke_max=52.0)
    service = ServoService(port="COM11", axis_configs=axes)

A field name that does not exist raises TypeError naming it.
"""

from typing import Dict

from .high_level_api.axis_config import AxisConfig, AxisName
from .motor_control.registers import DIFunction

# The Z axis of the ISS OPS liquid-handling instrument
ISS_AXES: Dict[AxisName, AxisConfig] = {
    AxisName.Z4: AxisConfig(
        name=AxisName.Z4,
        slave_id=4,
        model="PMMP4010D-485-OHEB-D04",
        motor_power=100,
        has_brake=True,
        brake_do_number=1,
        brake_do_logic=1,  # release on high level
        brake_release_delay_ms=500,
        brake_auto_control=True,
        ball_screw_lead=10.0,
        max_velocity=500.0,
        stroke_min=0.0,
        # ISS z_down needs 65 mm (61 mm measured); the lower limit switch is the physical protection
        stroke_max=65.0,
        positioning_accuracy=0.01,
        repeat_accuracy=0.005,
        max_payload_horizontal=20.0,
        max_payload_vertical=10.0,
        encoder_resolution=131072,  # 17-bit absolute encoder
        default_velocity=100.0,
        default_acceleration=500.0,
        default_deceleration=500.0,
        homing_velocity_high=20.0,
        homing_velocity_low=4.0,
        homing_acceleration=100.0,
        homing_method=18,  # POSITIVE_LIMIT_SWITCH: homes upward to the upper limit
        homing_timeout=60000,
        # Position polarity reversed, velocity normal: top = 0, position increases
        # downward; homing still moves up
        driver_polarity=0x80,
        # DI configuration
        di2_function=DIFunction.NEGATIVE_LIMIT,  # DI2 = negative limit switch
        di2_logic=0,  # active low
        di3_function=DIFunction.POSITIVE_LIMIT,  # DI3 = positive limit switch
        di3_logic=0,  # active low
        # Stall homing parameters
        blocking_torque=300,  # 30%
        blocking_time=500,  # 500ms
    ),
}

# The XYG321-A three-axis ball-screw stage
XYG321A_AXES: Dict[AxisName, AxisConfig] = {
    AxisName.X1: AxisConfig(
        name=AxisName.X1,
        home_order=1,  # after Z3 has lifted clear
        slave_id=1,
        model="PSMP (48 V, 200 W)",
        motor_power=200,
        has_brake=False,
        ball_screw_lead=20.0,  # 20 mm ball screw lead (Y and Z: 10 mm)
        max_velocity=500.0,
        # The origin switch reads active from about -0.02 mm (0 is its edge), so
        # a move to 0 that overshoots a little ended on the switch (LimitSwitchError).
        # Homing leaves the axis at +0.1 to +0.3 mm, below this.
        stroke_min=0.5,
        stroke_max=200.0,  # far switch closes at +205.8 mm after homing; see CLAUDE.md
        positioning_accuracy=0.01,
        repeat_accuracy=0.005,
        max_payload_horizontal=30.0,
        max_payload_vertical=15.0,
        # Saved in the drive (2026-10-12). Not the motor's resolution: the motor has
        # 10000 pulses/rev (2 µm with the 20 mm lead), and 608Fh only scales the
        # units. The drive appears to round speeds to 1000 units/s, so the factory
        # 10000 ran 1 mm/s as 2 mm/s; 131072 (6553.6 units/mm) gives 0.15 mm/s
        # steps. Matches the drive, so connecting never changes 608Fh (a change
        # rescales and corrupts the position reading).
        encoder_resolution=131072,
        driver_polarity=0x80,  # position reversed: 0 at the origin, positive toward the far end
        default_velocity=100.0,
        default_acceleration=500.0,
        default_deceleration=500.0,
        # 10 mm/s: the search overruns the origin switch by v^2 / 2a = 0.5 mm
        homing_velocity_high=10.0,
        homing_velocity_low=5.0,
        homing_acceleration=100.0,
        homing_method=18,  # POSITIVE_LIMIT_SWITCH: home on the origin switch (DI2)
        homing_timeout=60000,  # 60-second homing timeout
        # Limit switches: normally closed, on isolated inputs powered from an
        # external 24 V supply; a pressed switch (or no supply) reads 0
        di1_function=DIFunction.NEGATIVE_LIMIT,  # DI1 = negative limit switch (far end)
        di1_logic=0,  # active low
        di2_function=DIFunction.POSITIVE_LIMIT,  # DI2 = positive limit switch (origin end)
        di2_logic=0,  # active low
        # Stall homing parameters
        blocking_torque=300,  # 30%
        blocking_time=500,  # 500ms
    ),
    AxisName.Y2: AxisConfig(
        name=AxisName.Y2,
        home_order=1,  # after Z3 has lifted clear
        slave_id=2,
        model="CFG5",
        motor_power=100,
        has_brake=False,
        ball_screw_lead=10.0,
        max_velocity=500.0,
        # Measured 2026-10-12: the origin switch closes at -0.012 mm (0 is its edge,
        # as on X1) and the far switch at +110.20 mm after homing. Homing leaves
        # the axis at about +0.18 mm, below stroke_min.
        stroke_min=0.5,
        stroke_max=109.0,
        positioning_accuracy=0.015,
        repeat_accuracy=0.005,
        max_payload_horizontal=30.0,
        max_payload_vertical=15.0,
        # 17-bit motor; matches the value saved in the drive, so connecting does
        # not change 608Fh (changing it rescales and corrupts the position reading)
        encoder_resolution=131072,
        default_velocity=100.0,
        default_acceleration=500.0,
        default_deceleration=500.0,
        # 10 mm/s: the search overruns the origin switch by v^2 / 2a = 0.5 mm before
        # reversing (30 mm/s overran ~4.5 mm, with ~4.8 mm of room past the switch)
        homing_velocity_high=10.0,
        homing_velocity_low=5.0,
        homing_acceleration=100.0,
        homing_method=18,  # POSITIVE_LIMIT_SWITCH: home on the origin switch (DI3)
        homing_timeout=60000,  # 60-second homing timeout
        driver_polarity=0x80,  # position reversed: 0 at the origin, positive toward the far end
        # DI configuration (Y-axis limit switches)
        di2_function=DIFunction.NEGATIVE_LIMIT,  # DI2 = negative limit switch
        di2_logic=0,  # active low
        di3_function=DIFunction.POSITIVE_LIMIT,  # DI3 = positive limit switch
        di3_logic=0,  # active low
        # Stall homing parameters
        blocking_torque=300,  # 30%
        blocking_time=500,  # 500ms
    ),
    AxisName.Z3: AxisConfig(
        name=AxisName.Z3,
        home_order=0,  # first: it lifts clear before X and Y move
        slave_id=3,
        model="CFG4",
        motor_power=100,
        has_brake=False,  # vertical, held by lead-screw friction when unpowered
        ball_screw_lead=10.0,
        max_velocity=500.0,
        # The upper switch stops the axis at -0.018 to 0.000 mm after homing
        # (measured 2026-10-12): 0 is its edge, as on X1 and Y2. Homing leaves the
        # axis at +0.01 to +0.24 mm, below this.
        stroke_min=0.5,
        stroke_max=58.5,  # lower switch closes at +59.7 mm after homing; stay clear of it
        positioning_accuracy=0.01,
        repeat_accuracy=0.005,
        max_payload_horizontal=20.0,
        max_payload_vertical=10.0,
        # 17-bit motor; matches the value saved in the drive, so connecting does
        # not change 608Fh (changing it rescales and corrupts the position reading)
        encoder_resolution=131072,
        driver_polarity=0x80,  # position reversed: 0 at the top, positive downward
        default_velocity=100.0,
        default_acceleration=500.0,
        default_deceleration=500.0,
        # 10 mm/s: the search overruns the upper switch by v^2 / 2a = 0.5 mm
        homing_velocity_high=10.0,
        homing_velocity_low=5.0,
        homing_acceleration=100.0,
        homing_method=18,  # POSITIVE_LIMIT_SWITCH: home on the upper switch (DI3)
        homing_timeout=60000,  # 60-second homing timeout
        # DI configuration (Z-axis limit switches, verified 2026-01-12)
        di2_function=DIFunction.NEGATIVE_LIMIT,  # DI2 = negative limit switch (lower limit)
        di2_logic=0,  # active low
        di3_function=DIFunction.POSITIVE_LIMIT,  # DI3 = positive limit switch (upper limit)
        di3_logic=0,  # active low
        # Stall homing parameters
        blocking_torque=300,  # 30%
        blocking_time=500,  # 500ms
    ),
}

# The plate tilter's tilt motor. Provisional (see the comments): it is offered
# by the tilt bring-up window only, and is not in DEFAULT_AXIS_CONFIGS.
TILTER_AXES: Dict[AxisName, AxisConfig] = {
    AxisName.T5: AxisConfig(
        name=AxisName.T5,
        slave_id=5,  # set once on the bench: the STM28 ships at 1, the same as X1
        model="STM2851 closed-loop stepper (RS-485)",
        motor_power=24,  # 24 V x 1.0 A rated; NiMotion publishes no power rating
        has_brake=False,
        unit="°",
        ball_screw_lead=360.0,  # direct drive: one motor turn is 360° of tilt
        max_velocity=90.0,  # 15 rpm
        # Tilting toward the tilt side reads negative on this drive (bench
        # 2026-10-16): the plate tilter's -5 ... +80 deg is -80 ... +5 here
        stroke_min=-80.0,
        stroke_max=5.0,
        positioning_accuracy=0.05,  # placeholders, unmeasured
        repeat_accuracy=0.02,
        max_payload_horizontal=0.0,  # not a load-rated stage
        max_payload_vertical=0.0,
        # Provisional: 17-bit per the STM28 manual; read 2000h:19h on the motor first.
        # encoder_resolution and driver_polarity are written on every connect, so
        # changing either after the zero is set rescales or shifts the angle:
        # set the zero again after changing them.
        encoder_resolution=131072,
        # 0x80 does not reverse the angle on the STM2851: it shifted the reading
        # by about 4.5 deg, and a move under it ended in 0x8613 (bench 2026-10-16)
        driver_polarity=0x00,
        default_velocity=20.0,
        default_acceleration=100.0,
        default_deceleration=100.0,
        quick_stop_deceleration=400.0,
        # 60C5h / 60C6h: connect writes and reads back the drive's acceleration
        # limits (PR #12); the profile above stays below them
        max_acceleration=1000.0,
        homing_method=None,  # no switch: the zero is set once with set_home_position()
        homing_velocity_high=5.0,  # unused unless a method is passed explicitly
        homing_velocity_low=1.0,
        homing_acceleration=50.0,
        # Homing mode needs a home or limit switch function on some input (manual
        # B03 5.7.3, 8.4); B03 does not say whether method 35 is exempt. DI1 is
        # unwired and pulled up inside the motor, so active low it never reads
        # active. Provisional until checked on the bench (spec Q10).
        di1_function=DIFunction.HOME_SWITCH,
        di1_logic=0,
        di2_function=DIFunction.UNDEFINED,  # factory: alarm reset
        di2_logic=0,
        di3_function=DIFunction.UNDEFINED,  # factory: pause
        di3_logic=0,
        # Single-turn restore and its cut point are written once the bench has
        # settled the cut point's units (spec Q4); until then the drive keeps its own.
        position_restore_mode=None,
        restore_blocking_position=None,
        drive_limit_min=-82.0,  # 2° outside the stroke; subject to spec Q5
        drive_limit_max=7.0,
    ),
}
