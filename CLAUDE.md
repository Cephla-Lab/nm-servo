# CLAUDE.md

Guidance for Claude Code (claude.ai/code) in this repository.

## Project

Python library (`servo_service/`) and PyQt5 GUI (`servo_gui/`) for NiMotion integrated
low-voltage servo motors (motor + drive in one unit) over Modbus RTU / RS-485,
using the CiA402 state machine. It drives the Z4 axis of the ISS OPS
liquid-handling instrument and the XYG321-A 3-axis stage. It continues
[veerwang/ServoMotor](https://github.com/veerwang/ServoMotor); see README "Origin".

The original code was written by a less experienced developer: expect
inconsistencies, and verify behavior against the manual rather than trusting
comments.

## Commands

```bash
pip install -e ".[dev]"
python -m servo_gui                    # GUI
python -m servo_gui --simulate         # GUI on simulated drives (port "sim://")
python -m servo_gui.stage              # 3-axis stage window (X1, Y2, Z3 at once)
python -m servo_gui.tilt               # T5 tilt bring-up window (STM2851 stepper); --simulate for sim://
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
  writes it), and writes only the motion profile to an enabled drive. Any failure
  closes the port. `connected_axes` lists the axes set up; the `*_all` helpers act
  on those.
- `move_to` needs a homed axis (`NotHomedError`); unhomed, `move_by` and `jog` only
  creep (at most `homing_velocity_high`). `require_homed=False` on each call is the
  caller vouching for the position; the tilt window does, because T5 has no homing
  run. Homed is lost on a fault, a fault reset, a request that got no reply, a
  set-up that changed the drive, and disconnect (`ServoService.is_homed`).
- 32-bit registers are big-endian on this drive (high word at the lower address).
- A blocking wait and a polling caller share one set of rules: `Motor._poll_move` /
  `_poll_homing` look at a run once (`motor_control/tracking.py` holds the run's state),
  the blocking waits loop around them, and `ServoService.motion_state` /
  `homing_state` expose them. Change a completion rule there, never in one path only.
- Every error raised on purpose is a `ServoError` (`servo_service/errors.py`): `MotorError`,
  `ModbusError` and `SerialCommError` derive from it. Raise `ServoValueError` for a refused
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
- `documents/` — vendor PDFs. The Modbus manual **B06** (Chinese) is the newest
  and authoritative; check register questions against it.

## Current Axis Configuration (Updated 2026-01-15)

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

**Source of truth:** the tables in `servo_service/rigs.py` (`DEFAULT_AXIS_CONFIGS` is the ISS and XYG321-A tables together). `connect()` makes sure every axis it was given holds it (read first, written only where it differs, read back; see `ServoService._planned_writes`); selecting an axis writes nothing. The motion limits (607Fh from `max_velocity`, 60C5h / 60C6h from `max_acceleration`) and the profile (6081h, 6083h-6085h) are read back after writing; a drive that keeps a different value fails connect / the axis switch with a MotorError.

## Z4 Axis (verified 2026-01-14, ISS changes since)

### Specifications

| Parameter | Value | Notes |
|-----------|-------|-------|
| Motor Model | PMMP4010D-485-OHEB-D04 | NiMotion integrated servo |
| Slave Address | 4 | Modbus RTU address |
| Motor Power | 100W | With holding brake |
| Encoder Type | Single-turn Absolute | 17-bit resolution |
| Encoder Resolution | 131072 pulses/rev | 2^17 |
| Ball Screw Lead | 10mm | 1 rev = 10mm linear |
| **Pulses per mm** | **13107.2** | 131072 / 10 |
| Stroke | 0 - 65mm | 61 mm measured; config allows 65 because the ISS `z_down` position needs it. The lower limit switch is the physical protection. |
| Max Speed | 500 mm/s | |
| Positioning Accuracy | ±0.01mm | |

### Brake Configuration

| Parameter | Value | Notes |
|-----------|-------|-------|
| DO Port | DO1 | Digital output 1 |
| Logic | High = Release | 1 = brake released |
| Release Delay | 500ms | Wait after release before motion |
| Control Mode | Automatic | Follows motor enable state |

### DI Configuration (Limit Switches)

| DI | Function | Logic | Description |
|----|----------|-------|-------------|
| DI2 | 15 (Negative Limit) | 0 (Active Low) | Lower limit switch |
| DI3 | 14 (Positive Limit) | 0 (Active Low) | Upper limit switch |

### Homing Configuration

| Parameter | Value | Notes |
|-----------|-------|-------|
| Homing Method | 18 | Positive (upper) limit switch — homes upward. Was 17 (negative limit) before the ISS change. |
| Homing High Speed | 20 mm/s | Search speed |
| Homing Low Speed | 4 mm/s | Final approach speed |
| Homing Acceleration | 100 mm/s² | |
| Homing Timeout | 60000 ms | 60 seconds |

### Unit Conversion

```python
# Position
pulses = mm * 13107.2
mm = pulses / 13107.2

# Velocity
pulses_per_sec = mm_per_sec * 13107.2
mm_per_sec = pulses_per_sec / 13107.2

# Example: Move to 30mm
target_pulses = 30 * 13107.2 = 393216 pulses
```

## Development Notes

- All numerical values in documentation are decimal unless suffixed with 'h' (hexadecimal)
- Object notation: `<index>:<sub-index>` (e.g., 1003h:02h)
- CRC uses Modbus RTU standard (CRC-16)
- Save parameters to EEPROM: Write "save" (0x65766173) to register 0026h
- Parameters take effect after power cycle or reboot

## Important: CiA402 Object Index to Modbus Address Mapping

### About the Address Mapping

The mapping from CiA402 object indexes to Modbus addresses in the NiMotion drive **has no simple calculation formula**. Each register address must be confirmed against the NiMotion manual.

**Common mistake**: Assuming the address mapping follows a linear rule (e.g., `Modbus address = (object index - 0x6000) * 0x10`). This is wrong.

### Verified Register Address Mapping Table

The following addresses were verified on hardware and/or against the B06 object dictionary. Rows for 603Fh, 60FDh, 60FEh, 6091h and the 6099h:02 type were wrong in the original table and were corrected to match B06 on 2026-10-11.

#### Control and Status Registers

| Register | CiA402 Index | Modbus Address | Type | Access |
|--------|-------------|-------------|------|------|
| Control Word | 6040h | 0380h | UINT16 | RW |
| Status Word | 6041h | 0381h | UINT16 | RO |
| Error Code | 603Fh | **037Fh** | UINT16 | RO |
| Operation Mode Set | 6060h | **03C2h** | INT8 | RW |
| Operation Mode Display | 6061h | **03C3h** | INT8 | RO |

#### Position Control Registers

| Register | CiA402 Index | Modbus Address | Type | Access |
|--------|-------------|-------------|------|------|
| Actual Position | 6064h | **03C8h** | INT32 | RO |
| Target Position | 607Ah | **03E7h** | INT32 | RW |
| Following Error | 60F4h | **0440h** | INT32 | RO |

#### Velocity Control Registers

| Register | CiA402 Index | Modbus Address | Type | Access |
|--------|-------------|-------------|------|------|
| Actual Velocity | 606Ch | **03D5h** | INT32 | RO |
| Target Velocity | 60FFh | **0448h** | INT32 | RW |
| Profile Velocity | 6081h | **03F8h** | UINT32 | RW |

#### Acceleration/Deceleration Registers

| Register | CiA402 Index | Modbus Address | Type | Access |
|--------|-------------|-------------|------|------|
| Profile Acceleration | 6083h | **03FCh** | UINT32 | RW |
| Profile Deceleration | 6084h | **03FEh** | UINT32 | RW |
| Quick Stop Deceleration | 6085h | **0400h** | UINT32 | RW |

#### Torque Control Registers

| Register | CiA402 Index | Modbus Address | Type | Access |
|--------|-------------|-------------|------|------|
| Target Torque | 6071h | **03DBh** | INT16 | RW |
| Actual Torque | 6077h | **03E3h** | INT16 | RO |

#### Homing Control Registers

| Register | CiA402 Index | Modbus Address | Type | Access |
|--------|-------------|-------------|------|------|
| Homing Method | 6098h | **0416h** | INT8 | RW |
| Homing High Speed | 6099h:01 | **0417h** | UINT32 | RW |
| Homing Low Speed | 6099h:02 | **0419h** | INT32 | RW |
| Homing Acceleration | 609Ah | **041Bh** | UINT32 | RW |

#### Digital IO Registers

| Register | CiA402 Index | Modbus Address | Type | Access |
|--------|-------------|-------------|------|------|
| Digital Inputs | 60FDh | **044Ch** | UINT32 | RO |
| Physical Outputs | 60FEh:01 | **044Eh** | UINT32 | RO |
| Physical Output Enable | 60FEh:02 | **0450h** | UINT32 | RO |

#### Encoder / Gear Ratio Registers

| Register | CiA402 Index | Modbus Address | Type | Access |
|--------|-------------|-------------|------|------|
| Encoder Resolution - Numerator | 608Fh:01 | **0406h** | UINT32 | RW |
| Encoder Resolution - Denominator | 608Fh:02 | **0408h** | UINT32 | RW |
| Gear Ratio - Numerator | 6091h:01 | **040Eh** | UINT32 | RW |
| Gear Ratio - Denominator | 6091h:02 | **0410h** | UINT32 | RW |

### Notes on Reading/Writing 32-bit Registers

**Important**: Verified on actual hardware (2026-01-10), the NiMotion drive uses **Big Endian**:
- High Word: base address (lower address)
- Low Word: base address + 1 (higher address)

Read example (reading actual position 6064h):
```python
high = read_register(slave, 0x03C8)  # High word at lower address
low = read_register(slave, 0x03C9)   # Low word at higher address
value = (high << 16) | low
```

Write example (writing target position 607Ah):
```python
write_register(slave, 0x03E7, (target >> 16) & 0xFFFF)  # High word at lower address
write_register(slave, 0x03E8, target & 0xFFFF)          # Low word at higher address
```

Writing with write_multiple_registers:
```python
high = (value >> 16) & 0xFFFF
low = value & 0xFFFF
write_multiple_registers(slave, address, [high, low])  # Big endian: high word first
```

## Summary of Practical Testing Experience (2026-01-10)

This section records important findings verified through actual hardware testing. These may differ from the official manual.

### 1. 32-bit Register Byte Order

**Key finding**: The NiMotion drive uses **Big Endian**, not the little endian described in the manual.

| Address | Content |
|------|------|
| Base address | High Word |
| Base address + 1 | Low Word |

```python
# Correct read approach (big endian)
values = read_holding_registers(slave, address, 2)
value = (values[0] << 16) | values[1]

# Correct write approach (big endian)
high = (value >> 16) & 0xFFFF
low = value & 0xFFFF
write_multiple_registers(slave, address, [high, low])
```

**Incorrect example** (causes abnormal read values):
```python
# Incorrect little-endian read
value = (values[1] << 16) | values[0]  # Produces the wrong value!
```

### 2. Motion Mode Units

#### PP Mode (Profile Position)

| Parameter | Register | Unit | Notes |
|------|--------|------|------|
| Target Position | 607Ah (0x03E7) | user units | Encoder pulses |
| Actual Position | 6064h (0x03C8) | user units | Encoder pulses |
| Profile Velocity | 6081h (0x03F8) | user units/s | **Not RPM!** |
| Profile Acceleration | 6083h (0x03FC) | user units/s² | |
| Profile Deceleration | 6084h (0x03FE) | user units/s² | |

#### PV Mode (Profile Velocity)

| Parameter | Register | Unit | Notes |
|------|--------|------|------|
| Target Velocity | 60FFh (0x0448) | user units/s | **Not RPM!** |
| Actual Velocity | 606Ch (0x03D5) | RPM | Actual velocity is in RPM |
| Profile Acceleration | 6083h (0x03FC) | user units/s² | |
| Profile Deceleration | 6084h (0x03FE) | user units/s² | |

### 3. Unit Conversion Formulas

Assuming encoder_resolution = 10000 (pulses/rev):

```
# Velocity conversion
RPM = velocity_user_units × 60 / encoder_resolution
velocity_user_units = RPM × encoder_resolution / 60

# Example
50000 user units/s = 50000 × 60 / 10000 = 300 RPM
300 RPM = 300 × 10000 / 60 = 50000 user units/s
```

### 4. CiA402 State Machine Verification Results

State transition command sequence (verified):

```python
# Enable sequence
SHUTDOWN = 0x0006       # → Ready to switch on
SWITCH_ON = 0x0007      # → Switched on
ENABLE_OPERATION = 0x000F  # → Operation enabled

# PP mode motion trigger
START_ABSOLUTE = 0x001F    # Absolute position move
START_RELATIVE = 0x005F    # Relative position move

# PV mode Halt stop
HALT = 0x010F              # Enable + Halt bit
```

### 5. Verified Features

| Test | Result | Notes |
|------|------|------|
| PP mode position motion | 7/7 passed | Position error ±4 pulses |
| PV mode velocity motion | 8/8 passed | Velocity accuracy < 1% |
| CiA402 state machine | Passed | All state transitions correct |
| Halt stop function | Passed | Stops within 0.69 seconds |
| 32-bit register read/write | Passed | Using big endian |

### 6. Common Errors and Solutions

| Issue | Cause | Solution |
|------|------|---------|
| Abnormally large velocity read value (e.g., 130000000) | 32-bit byte order error | Read using big endian |
| Position value negative and very large | 32-bit byte order error | Read using big endian |
| Read-back does not match after writing parameter | 32-bit byte order error | Write using big endian |
| Motor does not move but status is correct | Hardware not powered or encoder not configured | Check main power and encoder |

### 8. DI (Digital Input) Configuration Experience

#### Important Register Addresses

| Function | Register | Modbus Address | Notes |
|------|--------|-------------|------|
| DI physical state monitor | 200Bh:05h | **0x01E2** | bit0=DI1, bit1=DI2, bit2=DI3 |
| DO physical state monitor | 200Bh:06h | 0x01E3 | bit0=DO1 |
| DI1 function | 2003h:03h | 0x00D5 | |
| DI1 logic | 2003h:04h | 0x00D6 | |
| DI2 function | 2003h:05h | 0x00D7 | |
| DI2 logic | 2003h:06h | 0x00D8 | |
| DI3 function | 2003h:07h | 0x00D9 | |
| DI3 logic | 2003h:08h | 0x00DA | |

**Note**: The DI monitor register is 0x01E2, not 0x01E3!

#### DI Function Numbers

| Function Number | Description |
|----------|------|
| 0 | Undefined |
| 1 | Motor enable (NiMotion mode) |
| 2 | Alarm reset |
| 14 | **Positive limit switch** |
| 15 | **Negative limit switch** |
| 31 | **Home switch** |

#### DI Logic Options

| Value | Description |
|----|------|
| 0 | Active low (commonly used for NO-type limit switches) |
| 1 | Active high |
| 2 | Rising edge |
| 3 | Falling edge |

#### Z Axis Limit Switch Configuration (verified 2026-01-12)

**Note**: The actual hardware wiring differs from what was expected; corrected via software configuration.

```python
# DI2 configured as negative limit (lower limit) - actual hardware wiring
write_register(0x03, 0x00D7, 15)  # function = 15 (negative limit)
write_register(0x03, 0x00D8, 0)   # logic = 0 (active low)

# DI3 configured as positive limit (upper limit) - actual hardware wiring
write_register(0x03, 0x00D9, 14)  # function = 14 (positive limit)
write_register(0x03, 0x00DA, 0)   # logic = 0 (active low)
```

#### Determining Limit Switch State

Limit switches are normally open (NO) type:
- **When triggered**: switch closes → DI low → corresponding bit = 0
- **When not triggered**: switch opens → DI high → corresponding bit = 1

```python
# Read DI state
di_state = read_register(0x03, 0x01E2)
di1 = bool(di_state & 0x0001)  # DI1 state
di2 = bool(di_state & 0x0002)  # DI2 state (negative limit)
di3 = bool(di_state & 0x0004)  # DI3 state (positive limit)

# Determine limit state (active low)
at_negative_limit = not di2  # DI2=0 means at negative limit
at_positive_limit = not di3  # DI3=0 means at positive limit
```

### 10. Homing Notes

#### CiA402 Digital Input Register (60FDh)

| Bit | Description |
|----|------|
| Bit 0 | Negative limit switch (1=triggered) |
| Bit 1 | Positive limit switch (1=triggered) |
| Bit 2 | Home switch (1=triggered) |

**Important**: 60FDh shows the logical state recognized by the drive and must be cross-checked against the physical DI state (0x01E2).

**Caution:** B06 does not document this bit layout, and the observations above were made reading 0x0447, which is not 60FDh (60FDh is at 0x044C). Re-check on hardware before relying on it.

#### Homing Methods

| Method | Description | Required Switch |
|------|------|-----------|
| 17 | Negative limit homing | Negative limit switch (DI function 15) |
| 18 | Positive limit homing | Positive limit switch (DI function 14) |
| 37 | Positive-direction blocking | None |
| 38 | Negative-direction blocking | None |

#### When Homing Is Done

Measured on Y2, Z3 and X1 (2026-10-12): status bit 12 (homing attained) comes on at the switch edge while the axis is still decelerating (50-90 µm to go), and bit 10 stays set through the whole run, so neither marks the end. `Motor.home(wait=True)` therefore also waits until the position stays within 6067h for 0.3 s (5 s cap). Y2/Z3 settle within about 1 s; X1 creeps for about 4 s.

#### Troubleshooting Homing Failures

1. **Check 60FDh state**: If it shows a limit already triggered, the homing operation fails immediately
2. **Verify DI logic**: The physical state and logic configuration must match
3. **Alarm code 0x8610**: Homing timeout; check that the limit switches are correctly connected

### 11. Z Axis Maximum Average Speed Test (2026-01-12)

#### Test Conditions

| Parameter | Value |
|------|------|
| Test stroke | 50mm (5mm ↔ 55mm) |
| Set maximum speed | 500 mm/s |
| Actual effective stroke | 61mm (0mm ~ 61mm) |

#### Test Results

| Acceleration | Forward Avg Speed | Reverse Avg Speed | Status |
|--------|-------------|-------------|------|
| 500 mm/s² | ~62 mm/s | ~67 mm/s | Stable |
| 2000 mm/s² | 81.1 mm/s | 103.0 mm/s | Stable |
| **3000 mm/s²** | **110.6 mm/s** | **113.1 mm/s** | **Best** |
| 4000 mm/s² | - | - | Fault |

#### Conclusions

- The **maximum stable average speed of the Z axis over a 50mm stroke is about 110-113 mm/s**
- Using **acceleration 3000 mm/s²** is recommended for best performance
- 4000 mm/s² exceeds the motor's stable operating range and causes a fault
- The forward/reverse speed difference is about 2.2%, very balanced

#### Theoretical Analysis

- The 50mm stroke is not enough for the motor to accelerate to the maximum speed of 500 mm/s
- Reaching 500 mm/s requires a stroke of at least 83.3mm:
  - Acceleration distance = v²/(2a) = 500²/(2×3000) = 41.67mm
  - Deceleration distance = 41.67mm
  - Total = 83.3mm
- The current motion is a triangular velocity profile (no constant-speed segment)

## Project Update History

### 2026-10-11

**Standalone repository and cleanup** (see git history for details)
- History starts from upstream `8f27ca3`; the ISS vendored changes are one commit on top.
- Register map checked against manual B06: fixed 603Fh (037Fh), 60FDh (044Ch), 60FEh (044Eh, RO),
  6091h (040Eh/0410h), the HomingMethod enum (17-30, 35, 37, 38), and the same constants in the
  hardware scripts.
- Fixed: Modbus transactions not thread-safe; Stop/jog enabling a disabled drive; GUI Clear Fault
  writing Disable Voltage; Stop/E-stop hitting the selected rather than the moving axis; actual
  velocity treated as pulses/s (it is rpm).
- Removed unused config.yaml, numpy/pyqtgraph/PyYAML, empty packages; added CI.
- Open (needs hardware): PP set-point handshake / Halt-resume behavior behind the jog bugs
  (TODO.md), accel/decel never written on connect, 2002h:01h (00B1h) never set to CiA402 mode.

### 2026-01-15

**Axis rename: Z1 → Z4**
- Renamed the Z1 axis to Z4 (Slave ID = 4 unchanged)
- Updated all related code, configuration, and documentation
- Affected files:
  - `servo_service/high_level_api/axis_config.py` - AxisName enum and configuration
  - `servo_service/high_level_api/servo_service.py` - Default axis setting
  - `servo_service/__init__.py` - Example code
  - `config.yaml` - Axis configuration
  - `app/i18n.py` - Internationalization strings
  - `app/widgets/axis_panel.py` - Comments
  - `tests/integration/test_z4_connection.py` - Renamed from test_z1_connection.py
  - `tests/integration/test_z4_motion.py` - Renamed from test_z1_motion.py
  - `README.md`, `CLAUDE.md` - Documentation

### 2026-01-14

**Y2 axis homing direction correction**
- Added `driver_polarity` configuration option to AxisConfig
- Set drive polarity 0xC0 for the Y2 axis (both position and velocity inverted)
- Corrected the Y2 axis homing direction issue

**Axis naming standardization**
- Renamed the Y axis to Y2 (Slave ID: 2)
- Renamed the Z axis to Z3 (Slave ID: 3)
- Updated all related code and documentation

### 2026-01-12

**Z axis limit switch configuration**
- Verified DI2 = negative limit, DI3 = positive limit (opposite of expected wiring)
- Updated DI configuration to match actual hardware wiring
- Maximum average speed test: reaches ~110 mm/s at acceleration 3000 mm/s²

### 2026-01-10

**Z axis homing function verification**
- Corrected the homing timeout parameter (default 0ms → 60000ms)
- Verified blocking homing (Method 38) function
- Confirmed 32-bit registers use big endian
