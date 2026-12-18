# NiMotion Servo Motor Control

Python library and PyQt5 GUI for NiMotion integrated low-voltage servo motors
(motor + drive in one unit), driven over Modbus RTU / RS-485 using the CiA402
state machine. Used for the Z axis of the ISS OPS liquid-handling instrument
and for the XYG321-A 3-axis ball-screw stage.

- `servo_service/` — the library: serial port → Modbus RTU → CiA402 motor
  control → `ServoService` (multi-axis, mm-based API).
- `servo_gui/` — a desktop GUI: motion (jog, moves, homing, profile), a
  register editor that verifies the drive against the axis configuration, and a
  raw Modbus console.

## Origin

This repository continues [veerwang/ServoMotor](https://github.com/veerwang/ServoMotor)
(kevin.wang). History up to upstream commit `8f27ca3` (2026-01-15) is kept as is;
the next commit imports the modifications made while the code was vendored
into the ISS liquid-handling repository (English translation, Z4 axis settings,
a homing-completion fix), and later commits are cleanup. Upstream has three
newer commits that are not merged here (an X-axis placeholder, a GUI hardware
self-test panel, a dark-theme fix).

## Hardware

The library keeps one table per stage it knows, in
[`servo_service/rigs.py`](servo_service/rigs.py): `ISS_AXES` (Z4),
`XYG321A_AXES` (X1, Y2, Z3) and `TILTER_AXES` (T5, provisional).
`DEFAULT_AXIS_CONFIGS` is the first two together.

| Axis | Slave | Motor | Encoder | Lead | Stroke | Brake | Homing | Polarity (607Eh) |
|------|-------|-------|---------|------|--------|-------|--------|------------------|
| Z4 (ISS instrument) | 4 | PMMP4010D-485-OHEB-D04 | 131072 (17-bit) | 10 mm | 0–65 mm | DO1 | 18 (positive limit, homes up) | 0x80 |
| Y2 (XYG321-A) | 2 | CFG5 | 131072 (17-bit) | 10 mm | 0.5–109 mm | — | 18 (origin switch) | 0x80 |
| Z3 (XYG321-A) | 3 | CFG4 | 131072 (17-bit) | 10 mm | 0.5–58.5 mm | — | 18 (top switch) | 0x80 |
| X1 (XYG321-A) | 1 | PSMP (48 V, 200 W) | 131072 (motor: 10000/rev) | 20 mm | 0.5–200 mm | — | 18 (origin switch) | 0x80 |

Every axis reads 0 at its origin switch, with positions increasing away from it
(Z axes: 0 at the top, positive downward). Default bus settings:
115200 baud, 8N1. The vendor manuals are not in the repository;
[`documents/README.md`](documents/README.md) lists them.

Build the service with the axes the rig has. `connect()` then sets up and
verifies every one of them, and the first that fails ends the connect with the
port closed:

```python
from servo_service import ServoService
from servo_service.rigs import XYG321A_AXES

service = ServoService(port="COM11", axis_configs=XYG321A_AXES)
service.connect()
```

### A rig that differs

A number that is different on one rig (a shorter travel, a slower homing
search, a position window) is not edited in the library. The rig passes its
own copy of the axis with the field replaced:

```python
import dataclasses
from servo_service import AxisName, ServoService
from servo_service.rigs import XYG321A_AXES

axes = dict(XYG321A_AXES)
axes[AxisName.Z3] = dataclasses.replace(axes[AxisName.Z3], stroke_max=52.0)
service = ServoService(port="COM11", axis_configs=axes)
```

Every field of `AxisConfig` can be replaced this way, and a field name that
does not exist raises `TypeError` naming it. The library reads no
configuration file: where a rig keeps these numbers (a YAML file, say) is the
application's business.

### What connect does with them

`connect()` makes sure each drive holds its axis' values: it reads every
value, writes only what differs, and reads a written value back. It refuses a
drive whose encoder scaling (608Fh) differs from the table instead of
overwriting it, and it writes nothing but the motion profile to a drive that
is enabled.

A service built without `axis_configs` holds `DEFAULT_AXIS_CONFIGS` and sets
up only its current axis (Z4 unless another is selected), with a
`DeprecationWarning`.

## Install

Python 3.9+.

```bash
pip install -e .             # library only (headless; needs just pyserial)
pip install -e ".[gui]"      # + the PyQt5 GUI
pip install -e ".[dev]"      # + GUI, tests and lint tools
```

## Use

The library is headless: `servo_service` never imports Qt (a test checks this).

```python
from servo_service import AxisName, ServoService
from servo_service.rigs import ISS_AXES

with ServoService(port="COM3", axis_configs=ISS_AXES) as svc:   # connects and sets Z4 up
    svc.enable(AxisName.Z4)
    svc.home(AxisName.Z4)                # blocks until homing completes
    svc.move_to(30.0, velocity_mm_s=50, axis=AxisName.Z4)
    print(svc.get_position(AxisName.Z4))
```

A runnable version: `python examples/move_axis.py --port COM3 --axis Z4 --position 30`.
For three axes, moves started without waiting and a poll loop, see
`examples/stage_demo.py`; it runs on the simulator unless given a port.

Leaving the `with` block, or calling `disconnect()`, halts every enabled axis
before the port closes, also when an error is passing through: once the port
is closed nothing can stop a jog or a `wait=False` move. The axes are left
enabled and holding position, never disabled (a vertical axis without a brake
would drop); call `disable()` first to power one down. `disconnect(halt=False)`
closes the port without sending anything.

Positions are in mm, velocities in mm/s. `move_to` / `move_by` / `home` block
until done unless `wait=False`. A blocking move waits 1.5 times as long as the
move takes at its speed and acceleration, plus 5 s, or as long as `timeout=`
says; if that runs out, the axis is halted and `MotorTimeoutError` is raised.
Each Modbus request/response is serialized, so
status polling from another thread is safe. `stop`, `quick_stop` and `disable`
are safe from any thread at any moment: a move or homing run that has been
called raises `MotionInterruptedError` in its own thread, also when the stop
arrives while it is still preparing. A wait rides out a bus that stops
answering for up to 2 s; after that, and when a move's start-up fails once the
set-point was sent, the axis is halted before the error is raised. Other
commands (a move, homing, enable) on one axis do not interleave their
control-word writes, but command a given axis from one thread only: a second
move replaces the first.

GUI:

```bash
python -m servo_gui         # or `servo-motor-control` after pip install ".[gui]"
```

Tabs: Motion (Ctrl+1), Registers (Ctrl+2), Modbus Console (Ctrl+3). Space stops the
moving axis (except while typing in a field), Esc is E-stop. All drive I/O runs
in background threads, so the window stays responsive during moves and when a
drive stops answering.

3-axis stage window (X1, Y2, Z3 side by side, each usable at the same time):

```bash
python -m servo_gui.stage   # or `servo-stage`; add --simulate for simulated drives
```

Each axis panel shows position, speed and state, with Enable, Home, Go to, press-and-hold
Jog and Stop. Home all homes the Z axis first, then X and Y together. Space stops every
axis (except while typing in a field), Esc E-stops every axis. Axes that do not answer
on the bus are greyed out.

T5 plate-tilter bring-up window (STM2851 stepper, degrees; connects read-only, motion
unlocks only after Apply reads back; see `docs/t5-tilt-bringup.md`):

```bash
python -m servo_gui.tilt   # or `servo-tilt`; add --simulate for sim://
```

## Simulation

The port name `sim://` connects to simulated drives instead of hardware, for the
library and the GUI alike:

```bash
python -m servo_gui --simulate     # "Simulated drives" is the first port
python examples/move_axis.py --port sim:// --axis Z4 --position 30
python examples/stage_demo.py      # the XYG321-A stage, simulated unless given --port
```

The simulated drives answer real Modbus RTU frames, so everything above the serial
port runs unchanged: the CiA402 state machine, profile position / velocity and
homing modes, limit switches and end stops, following manual B06. The GUI's
Simulation menu injects a fault or takes the current axis off the bus. The
simulator exercises software; it does not predict the rig: homing always ends at
the low end of the stroke, and 607Eh polarity is not applied
(`servo_service/simulation/drive.py` lists what is modelled).

## Tests

```bash
pytest                       # unit tests, no hardware needed
```

Nothing under `tests/` touches hardware. On a rig:

- `examples/move_axis.py` moves one axis: `--port COM11 --axis Z4 --position 30`.
- `examples/stage_demo.py --port COM11` homes the XYG321-A stage and moves its three axes.
- `bench/` holds read-only checks (no write, no enable, no motion), each taking
  `--port` and `--axis`: `reply_time.py` (Modbus reply time), `limit_switches.py`
  (input configuration and levels; `--watch 30` prints every change while you
  press the switches), `alarm_history.py` (the drive's last alarms) and
  `monitor.py` (prints the axis' state as it changes).

Lint and format:

```bash
black . && isort .
flake8 servo_service servo_gui tests bench
mypy servo_service servo_gui
```

## Documentation

- [`CHANGELOG.md`](CHANGELOG.md) — what changes for a caller, version by version.
- [`docs/bench-checklist.md`](docs/bench-checklist.md) — what to check on a rig the first
  time it runs a new version: the things the simulator cannot show.
- [`CLAUDE.md`](CLAUDE.md) — working notes: verified hardware configuration,
  register-mapping gotchas, test findings.
- [`docs/nimotion_register_reference.md`](docs/nimotion_register_reference.md) —
  register map and operating-mode reference distilled from the NiMotion manual.
- [`documents/README.md`](documents/README.md) — the vendor manuals the code
  cites (NiMotion Modbus manuals B06, A and B03, the PSMP and STM28 hardware
  manuals, the XYG321-A datasheet), by revision and SHA-256. The files
  themselves are not in the repository.

## License

MIT, as declared by the original project.
