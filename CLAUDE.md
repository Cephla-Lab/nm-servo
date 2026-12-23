# CLAUDE.md

Guidance for Claude Code (claude.ai/code) in this repository.

## Project

Python library (`servo_service/`) and PyQt5 GUI (`servo_gui/`) for NiMotion integrated
low-voltage servo motors (motor + drive in one unit) over Modbus RTU / RS-485,
using the CiA402 state machine. It drives the Z4 axis of the ISS OPS
liquid-handling instrument and the XYG321-A 3-axis stage. It continues
[veerwang/ServoMotor](https://github.com/veerwang/ServoMotor); see README "Origin".

Verify behaviour against the manual (B06) rather than trusting an older
comment: several register addresses and units in the first version were wrong.

## Commands

```bash
pip install -e ".[dev]"
python -m servo_gui                    # GUI
python -m servo_gui --simulate         # GUI on simulated drives (port "sim://")
python -m servo_gui.stage              # 3-axis stage window (X1, Y2, Z3 at once)
python -m servo_gui.tilt               # T5 tilt bring-up window (STM2851 stepper); --simulate for sim://
python examples/stage_demo.py          # three simulated axes: home, move without waiting, poll
pytest                                 # unit tests; never touches hardware
black . && isort .                     # format
flake8 servo_service servo_gui tests bench  # lint
mypy servo_service servo_gui           # type check
```

`bench/` holds scripts a person runs at a rig. They are **read-only** (no write,
no enable, no motion; a test checks it) and need `--port` and `--axis`:
`reply_time.py`, `limit_switches.py`, `alarm_history.py`, `monitor.py`. Never run
one on a real port unless the user asks for it. The scripts that moved motors
(`tests/integration/`) were deleted; git has them.

`tools/set_encoder_resolution.py --port COM11 --axis X1` saves a drive's 608Fh
(encoder resolution) to its flash, with a power cycle before and after so the
save stores nothing else. It writes drive settings: run it only when asked.

## Architecture

Five layers; each depends only on the ones below it:

```
servo_gui/                      PyQt5 GUI: DriveController + views (motion, registers, console);
                                stage_window / StageController: 3 axes at once, one runner per axis
                                tilt_window / TiltController / tilt_model: T5 tilt bring-up (read-only connect, Apply lock)
servo_service/high_level_api/   ServoService: multi-axis, mm <-> pulse conversion, AxisConfig
servo_service/motor_control/    Motor (CiA402 commands, PP moves, homing), StateMachine, registers
                                one command lock per Motor: every control-word write is inside it
servo_service/modbus_rtu/       ModbusClient: frames, CRC-16, retries; the bus is locked per attempt,
                                and urgent requests (stops) go before queued ones
servo_service/serial_comm/      SerialPort (pyserial wrapper), PortScanner
servo_service/simulation/       simulated drives behind the port "sim://" (Modbus RTU frames)
```

- `ServoService` is the entry point; it is a context manager.
- Rig data has one way in: `ServoService(axis_configs=...)`. The numbers of the
  stages the library knows are in `servo_service/rigs.py`, one table per stage
  (`ISS_AXES`, `XYG321A_AXES`, `TILTER_AXES`); `DEFAULT_AXIS_CONFIGS` is the first
  two together. `AxisConfig` is frozen. A rig that differs passes its own copy
  (`dataclasses.replace(XYG321A_AXES[axis], stroke_max=...)`); it does not edit the
  table. The library reads no config file: the application owns where its numbers
  come from (Squid-Fluidics: its `config.yaml`).
- `connect()` sets up and verifies every axis of a service built with
  `axis_configs` (only the current axis for one built on the default table, with a
  `DeprecationWarning`). It refuses a drive whose 608Fh differs from the
  configuration (`AxisConfigMismatchError`, nothing written; `overwrite_scaling=True`
  writes it). A drive that is powered (enabled, or holding in Quick Stop) gets
  nothing but the motion profile, and that only while it stands still. Any failure
  closes the port. `connected_axes` lists the axes set up; the `*_all` helpers act
  on those.
- `move_to` needs a homed axis (`NotHomedError`); unhomed, `move_by` and `jog` only
  creep (at most `homing_velocity_high`). `require_homed=False` on each call is the
  caller vouching for the position; the tilt window does, because T5 has no homing
  run. Homed is lost on a fault, on a drive found switched off and on, on a whole
  request's worth of attempts in a row unanswered, on a set-up that wrote more than
  the profile, when a homing run starts (until it ends well), and on disconnect
  (`ServoService.is_homed` asks `Motor.is_homed`: the motor object keeps the flag,
  sets it where a homing run ends well and drops it on those events).
  It cannot see a power cycle of a drive that is disabled and not being talked to.
- A command on an axis `connect()` was not given is refused (`MotorStateError`); stop,
  quick stop, disable, fault reset and every read never are.
- 32-bit registers are big-endian on this drive (high word at the lower address).
- A blocking wait and a polling caller share one set of rules: `Motor._poll_move` /
  `_poll_homing` look at a run once (`motor_control/tracking.py` holds the run's state),
  the blocking waits loop around them, and `ServoService.motion_state` /
  `homing_state` expose them. Change a completion rule there, never in one path only.
- Every error raised on purpose is a `ServoError` (`servo_service/errors.py`): `MotorError`,
  `ModbusError` and `SerialPortError` derive from it. Raise `ServoValueError` for a refused
  argument, never a bare `ValueError` (it is still a `ValueError` for older callers).
- The ISS instrument imports `servo_service.high_level_api.servo_service.ServoService`
  and `servo_service.high_level_api.axis_config.AxisName`, and calls
  `connect`, `enable`, `home`, `move_to(position_mm, velocity_mm_s=..., axis=...)`
  and `disconnect` on Z4. Keep that API stable.
- GUI: `DriveController` (`servo_gui/controller.py`) is the only code that talks to the
  drive. It runs every call on a `DriveRunner` lane (command / urgent / poll / debug
  threads); views call its non-blocking methods and react to its signals. Never call
  ServoService from a view or on the GUI thread.
- GUI strings go through `servo_gui/i18n.py` (`tr(key)`); the GUI is English only.
  tests/gui checks that no key is missing.

## Reference material

- `docs/nimotion_register_reference.md` — register map, operating modes, DI/DO,
  object dictionary, XYG321-A stage data (transcribed from manual revision A).
- `documents/README.md` — the vendor manuals by revision and SHA-256. The PDFs are
  not in the repository (not ours to distribute); a local copy goes in `documents/`,
  which ignores `*.pdf`. The Modbus manual **B06** (Chinese) is the newest and
  authoritative; check register questions against it.
- `CHANGELOG.md` — what changes for a caller, version by version. Add to it with
  every change a caller can see.
- `docs/bench-checklist.md` — what a rig must show the first time it runs a new
  version: the things the simulator cannot.

## Axes

| Axis | Slave ID | Model | Encoder | Lead | Stroke | Brake | Homing | Polarity |
|------|----------|-------|---------|------|--------|-------|--------|----------|
| **Z4** | **4** | PMMP4010D-485-OHEB-D04 | 131072 (17-bit) | 10mm | 0-65mm | Yes (DO1) | Method 18 | **0x80** |
| Y2 | 2 | CFG5 | 131072 (17-bit) | 10mm | 0.5-109mm | No | Method 18 | **0x80** |
| Z3 | 3 | CFG4 | 131072 (17-bit) | 10mm | 0.5-58.5mm | No | Method 18 | **0x80** |
| X1 | 1 | PSMP (48 V, 200 W) | 131072 (motor: 10000/rev) | 20mm | 0.5-200mm | No | Method 18 | **0x80** |
| T5 | 5 | STM2851 stepper | 131072 (17-bit, provisional) | direct drive, 360°/rev | −80…+5° | No | none (zero: method 35) | 0x00 (bench 2026-10-16) |

**Polarity (607Eh):** All four axes use 0x80 (position inverted) with homing method 18 onto the origin-end switch (the positive limit; DI3 on Z4/Y2/Z3, DI2 on X1), so the origin reads 0 and positions increase toward the far end. Homing is not affected by polarity (B06 §4.3), and neither is the actual-velocity reading 606Ch: with 0x80 it reads in the motor's direction, so `AxisConfig.rpm_to_mm_s` flips its sign. Y2 previously used method 17 with 0xC0, which per B06 homes onto the far switch with this wiring.

**Y stage (measured 2026-10-11 on the bench, drive then at slave 1):** origin switch DI3 at 0, far switch DI2 at +110.2 mm, both active low; 10 mm lead, 17-bit motor. The drive's saved 608Fh is 131072: connecting with a different value makes the drive rescale the position reading, which corrupted it, and changing it back raised encoder fault 0x7306 (cleared only by a power cycle). Re-measured 2026-10-12 at slave 2: after homing the origin switch closes at -0.012 mm and the far switch at +110.20 mm (within 10 µm over 2-3 slow approaches), so the stroke is 0.5-109 mm, kept clear of both switches as on X1. Before that homing the axis read +115.25 mm while resting on the far switch: an unhomed position is not a measurement.

**Z3 (measured 2026-10-12, drive then at slave 1):** vertical, no brake; the lead screw holds the load when unpowered (holding torque about 0). Upper switch DI3, lower switch DI2, 60.18 mm apart, both active low. 17-bit motor, 131072 saved in 608Fh. Configured like Z4: home on the upper switch, 0 at the top, positive downward; after homing the lower switch closes at +59.7 mm, so the stroke ends at 58.5 mm. The upper switch stops the axis at -0.018 to 0.000 mm after homing (measured 2026-10-12; a slow approach ends at its edge with "target reached" and no 8614h), so the stroke starts at 0.5 mm, as on X1 and Y2.

**X1 (measured 2026-10-12, slave 1):** PSMP-type drive, 48 V / 200 W; horizontal, no brake. The motor has a 14-bit encoder and 10000 pulses per revolution (the PSMP manual lists 17-bit and the drive's 2000h:19h reads 18; neither matches this motor). With the 20 mm lead that is 2 µm per pulse, X1's resolution. The drive tracks position in those pulses whatever 608Fh is: 6063h only takes multiples of 608Fh/10000 (checked at 10000, 131072 and 262144, saved and power-cycled, and on 2026-10-15 with the carriage pushed by hand, drive disabled). 608Fh only scales the units. The registers NiMotion's 608Fh guide covers hold its values (608Fh 131072/1, 6091h 1/1).

608Fh was saved as the factory 10000, at which slow moves ran at the wrong speed (1 mm/s as 2.0, 3.5 as 3.96, 7 as 8.0). Every slow-speed result fits the drive rounding the profile velocity to the nearest 1000 units/s (the library writes the exact value). That step is 2 mm/s at 10000 and 0.153 mm/s at 131072. At 131072, 1 mm/s runs as 1.06 (7000 units/s), a 2 mm move at 0.2 mm/s covered 1.68 mm in 11 s (1000 units/s = 0.153 mm/s), and 0.02 mm/s does not move at all (rounds to 0). This has not been tested directly; 1.0, 1.1 and 1.2 mm/s should all run at about 1.07. 131072 was saved on 2026-10-12 for these finer speed steps (262144 before it, with the same effect), the same value as Y2, Z3 and Z4; with the 20 mm lead it gives 6553.6 units/mm. The speed ripple (standard deviation of the measured speed) fell only at 1 mm/s: 0.36 mm/s at 10000, 0.10-0.14 in three runs since. At 2-7 mm/s it varied as much between runs as between settings (7 mm/s: 1.29 at 10000, 0.87-1.50 since). Each 608Fh change shifts the position reading, so re-home after one; `tools/set_encoder_resolution.py` does the save the way it was done here.

X1's limit switches are normally closed on isolated inputs that need the external 24 V switch supply (DIx+ to +24 V); a pressed switch, or the supply off, reads 0, so with the supply off both limits read active and the drive will not move. Origin switch DI2, far switch DI1. Ball screw lead 20 mm (Y and Z: 10 mm); 10.29 revolutions between the switches. After homing: origin switch closes at -0.1 mm, far switch at +205.8 mm; stroke 0.5-200 mm. The origin switch input was later seen active at -0.024 mm (a jog to 0 overshot by 24 µm), so stroke_min keeps moves 0.5 mm clear of it; homing leaves the axis at +0.1 to +0.3 mm, and a jog toward an end the axis is already past only halts. The drive stopped by itself on the origin switch every time, but on the far switch only after the first approach of a session: on the first approach it raised 8614h and kept moving (stopped by the test's Halt 1.4-1.8 mm past the switch; later approaches stopped 0.24-0.28 mm late at 4 mm/s). Not explained; treat the far limit as unreliable until the switch and DI1 wiring are checked. Its drive also kept the B06 factory limits 60C5h / 60C6h = 500000 and 607Fh = 1000000 (Y2 and Z3: 2147483647 and 9000000) and capped the profile at them: every stop, including the limit stops above, decelerated at 38 mm/s², and speed was capped at 76 mm/s (found 2026-10-12 running PR #1's checklist). Connect now writes these limits before the profile and reads every value back.

**T5 (plate tilter tilt, STM2851 closed-loop stepper, added 2026-10-12):** same
register map as the servos (manual B03 in documents/). Axis unit degrees
(`AxisConfig.unit`, lead 360). No switches: `homing_method` is None, `home()`
refuses, the zero is set once with `set_home_position()` (607Ch cleared first;
refused while the DI1 home-switch function reads active). DI1 = 31 only so the
drive accepts homing mode. Ships at address 1 like X1; commissioned to 5 with
`python -m servo_gui.tilt`, which connects read-only and locks motion until
Apply reads back. Alarms 0x8613/0x8614 pause and lock without Fault:
`Motor.reset_alarm()`. Tilting reads negative, and 607Eh 0x80 does not mirror
the angle on this drive (it shifted it by about 4.5°; bench 2026-10-16), so T5
keeps 0x00 with stroke −80…+5° and drive limits −82…+7°; the plate-tilter app
shows the negative (−5…+80°). Open bench questions and the RP2040 register sequence:
`docs/t5-tilt-bringup.md`.

**Source of truth:** the tables in `servo_service/rigs.py` (`DEFAULT_AXIS_CONFIGS` is the ISS and XYG321-A tables together). `connect()` makes sure every axis it was given holds it (read first, written only where it differs, read back; see `ServoService._planned_writes`); selecting an axis writes nothing. The motion limits (607Fh from `max_velocity`, 60C5h / 60C6h from `max_acceleration`) and the profile (6081h, 6083h-6085h) are read back after writing; a drive that keeps a different value fails connect with a MotorError.

## Z4 (ISS instrument)

PMMP4010D-485-OHEB-D04: 100 W, holding brake, single-turn absolute 17-bit
encoder (13107.2 pulses/mm with the 10 mm lead). Verified 2026-01-14; the ISS
changes came after.

- Brake on DO1, released by a high level. The drive switches it with the enable
  state (`brake_auto_control`); a move waits `brake_release_delay_ms` (500) after
  the release.
- Limit switches, both active low: DI2 = function 15 (negative limit, the lower
  switch), DI3 = function 14 (positive limit, the upper switch). The wiring is the
  opposite of what was first assumed; the configuration follows the wiring.
- Homing: method 18, upward onto the upper switch (17 before the ISS change);
  search 20 mm/s, approach 4 mm/s, 100 mm/s², timeout 60 s.
- Stroke: 61 mm measured. The configuration allows 0 to 65 mm because the ISS
  `z_down` position needs it; the lower limit switch is the physical protection.
- Speed (2026-01-12, 50 mm strokes between 5 and 55 mm, 500 mm/s commanded),
  average over the stroke, forward / reverse:

  | Acceleration | Forward | Reverse | |
  |---|---|---|---|
  | 500 mm/s² | about 62 mm/s | about 67 mm/s | stable |
  | 2000 mm/s² | 81.1 mm/s | 103.0 mm/s | stable |
  | 3000 mm/s² | 110.6 mm/s | 113.1 mm/s | stable, the best |
  | 4000 mm/s² | | | fault |

  A 50 mm stroke is too short to reach 500 mm/s (at 3000 mm/s² that takes
  83.3 mm), so these profiles were triangular. The configuration still allows
  500 mm/s and 5000 mm/s² (the `AxisConfig` default): more than has run without
  a fault.

## The drive, as verified on hardware

Where one of these differs from the manual, the hardware is right.

- **Addresses.** No formula leads from a CiA402 index to its Modbus address (not
  `(index - 0x6000) * 0x10`, nor any other): each comes from the manual's object
  dictionary. `servo_service/motor_control/registers.py` is the table, and
  `tests/test_motor_control/test_registers.py` checks it against B06.
- **32-bit registers are big-endian:** the high word is at the lower address,
  whatever the manual says (2026-01-10). Read both words in one request and
  combine `(values[0] << 16) | values[1]`; write `[high, low]`. The other way
  round gives a velocity like 130000000, a large negative position, or a write
  that does not read back.
- **Units.** Target and actual position (607Ah, 6064h) are user units: encoder
  pulses at the 608Fh scaling. Profile velocity 6081h and target velocity 60FFh
  are user units/s, **not rpm**; 6083h and 6084h are user units/s². Actual
  velocity 606Ch reads in **rpm** (`rpm = units/s × 60 / encoder resolution`).
- **Notation.** The manual's values are decimal unless suffixed `h`; objects are
  written `<index>:<sub-index>` (1003h:02h).
- **Saving.** Writing "save" (0x65766173) to 0026h stores the parameters in the
  drive's flash; they take effect after a power cycle.
- **Control words** verified: 0x0006 Shutdown, 0x0007 Switch On, 0x000F Enable
  Operation; 0x001F starts an absolute PP move, 0x005F a relative one; 0x010F is
  Halt. Early tests (2026-01-10): PP moves ended within ±4 pulses of the target,
  and a Halt stopped the axis within 0.69 s.
- **Digital inputs.** The wired levels are at 200Bh:05h = 0x01E2 (bit 0 = DI1,
  bit 1 = DI2, bit 2 = DI3). 0x01E3 is the output monitor (200Bh:06h, bit 0 =
  DO1), not the inputs. Function and logic of DI1 to DI3 are 2003h:03h to 08h =
  0x00D5 to 0x00DA (function then logic, per input). Functions: 0 none, 1 motor
  enable (NiMotion mode), 2 alarm reset, 14 positive limit, 15 negative limit,
  31 home switch (`DIFunction`). Logic: 0 active low, 1 active high, 2 rising
  edge, 3 falling edge.
- **Limit switches** on Z4, Y2 and Z3 are normally open and active low: a pressed
  switch reads 0 in 0x01E2. X1's are normally closed (see X1 above).
- **60FDh (0x044C)** is what the drive makes of its inputs. B06 does not give its
  bit layout. "Bit 0 negative limit, bit 1 positive limit, bit 2 home switch"
  was observed reading 0x0447, which is not 60FDh. Check it with
  `bench/limit_switches.py --watch` before relying on it.
- **Homing methods:** 17 negative limit switch, 18 positive limit switch, 35 sets
  zero where the axis stands, 37 and 38 run against a hard stop (positive and
  negative direction; 38 was run on Z in 2026-01).
- **When homing is done** (measured on Y2, Z3 and X1, 2026-10-12): status bit 12
  (homing attained) comes on at the switch edge while the axis is still
  decelerating (50-90 µm to go), and bit 10 stays set through the whole run, so
  neither marks the end. A homing run therefore also waits until the position
  stays within 6067h for 0.3 s (5 s cap; `Timing`). Y2 and Z3 settle within about
  1 s; X1 creeps for about 4 s.
- **A homing run that fails at once:** 60FDh already shows a limit as triggered,
  or the DI logic does not match the wiring. Alarm 0x8610 is the homing timeout:
  check that the switches are connected.
- **A motor that does not move while its status looks right:** the main power is
  off, or the encoder is not configured.
- **Z4 on the single-axis rig** (2026-12-22, this library on Linux through an
  FTDI adapter; nothing else was on the bus):
  - 605Ah (quick stop option, 0x03BF) reads 2: a quick stop ends in Switch On
    Disabled and the brake engages. The axis held within 0.5 µm.
  - A block read of three registers at 0x037F (error code, control word,
    status word) answers, with the values the single reads give.
  - Homing, method 18: "homing attained" read clear about 0.16 s after the
    mode write on every run, the first after connecting and one straight
    after method 35 included. The bit comes on at the switch, the axis then
    creeps for 2 to 2.5 s before it is at rest, and it rests 0.12 to 0.16 mm
    from home. 607Ch holds 0.
  - Method 35 never shows the bit clear, although it was showing from the run
    before; the position reads 0 (1 count) afterwards. `set_home_position()`
    takes 1.3 s.
  - After a Halt at 20 mm/s the axis is within 7.6 µm of its rest position in
    0.16 s and within the position window (10 counts, 0.76 µm) after 0.87 s,
    so `stop(wait=True)` returns after about 1.4 s (0.5 s from 4 mm/s).
  - Moves at 5 to 100 mm/s end within 1 µm of the target. 0 mm and 65 mm are
    reached without a limit switch.
  - A request takes 16 ms with the adapter as found (its latency timer is
    16 ms) and 6 ms with the timer at 1 ms: 10,000 status reads, no error.
  - A power cycle brings back the values the drive has saved: polarity 0
    (connect writes 0x80), quick stop deceleration 38 mm/s² (connect: 1000),
    the saved limits and ramps. The inputs and the brake output are saved on
    this drive and stay. The position is kept: it read the same 31.8 mm,
    with the other sign.
