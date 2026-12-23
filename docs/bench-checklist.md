# Bench checklist

What only a real drive can show. Every test in `tests/` runs on the simulator,
which exercises the software and does not predict the rig: it homes toward the
low end whatever the method, and it does not apply polarity to the direction
of motion.

Work down this list the first time a rig (or the single-axis test rig) runs a
new version of the library. Keep a hand on the E-stop, and start with the
read-only scripts: they connect without writing anything and need `--port`
and `--axis`.

## Before anything moves (read-only)

| Check | How | Expect |
|---|---|---|
| The axis answers, and how fast | `python bench/reply_time.py --port COM11 --axis X1 --count 10000` | no errors; maximum under 50 ms; median a few ms. A median of 16 ms is an FTDI adapter's latency timer at its default: set it to 1 ms (Windows: the port's advanced settings in Device Manager). A median near 50 ms on Windows means pyserial's `flush()` is sleeping on every request. |
| The drive is commissioned | `python bench/limit_switches.py --port COM11 --axis X1` | each input's function equals the configured one. On a drive never set up they read 0. |
| Which input bit is which switch | the same with `--watch 30`, pressing each switch by hand | one line per press. Note which of 60FDh's bits 0 to 2 changes for each switch (the manual does not say). |
| No alarm is waiting | `python bench/alarm_history.py --port COM11 --axis X1` | error code 0x0000 |
| The quick stop option | read 605Ah (Modbus 0x03BF) in the GUI's register tab | note the value in `CLAUDE.md`. 5 to 8: the drive holds the axis after an E-stop until it is disabled. |

## First connect

| Check | Expect |
|---|---|
| `connect()` on the rig | no `AxisConfigMismatchError`. If it is raised, nothing was written: the drive's 608Fh differs from the table (see `tools/set_encoder_resolution.py`). |
| Connect a second time without power-cycling | the log says "already set up, nothing written" for each axis |
| Connect with one axis unpowered | the connect fails within a second, names that axis and its slave address, and the port is closed |

## Per axis, with the stage clear

| Check | Expect |
|---|---|
| Enable (Z4: listen for the brake) | Operation Enabled; Z4's brake releases, and the axis does not drop |
| Jog positive at the homing speed, before homing | the axis moves away from the origin switch. A faster jog is refused until the axis is homed. |
| Home | the axis goes to the switch the table says (see the README's axis table), backs off, and reads about 0. A warning in the log, "Homing ended ... counts from the home position", means it rests more than 1 mm from home (or 607Ch is not 0 on this drive). The axis is homed all the same: note the numbers, and set `homing_rest_distance` for that axis. |
| Home a second time, from mid-stroke, with logging at INFO | the axis runs to the switch again, and the log says `"Homing attained" is clear: the run is under way`. If that line is missing and the log says `Homing was not seen to run` although the axis ran, the bit does not clear at the start on this drive: report it (homing then also takes about a second longer). |
| Set the zero where the axis stands (`set_home_position()`, T5) | takes about a second; the position reads 0 afterwards. An error "did not start homing" on a drive that did set the zero means the position does not read 0 after homing method 35: report what it reads. |
| Move to mid-stroke, then to each end of the stroke | arrives; no `LimitSwitchError`; the position reads the target |
| Press each limit switch by hand during a slow move | the axis stops; the move raises `LimitSwitchError` |
| `stop(wait=True)` during a move | returns about 0.3 s after the axis comes to rest. If it takes 5 s, the position does not settle within the drive's position window: set `position_window` for that axis. |
| Disable (Z4) | the brake engages; the axis holds |

## The stop path

| Check | Expect |
|---|---|
| Stop pressed as a move starts, twenty times | the axis never runs on |
| Stop on one axis while another axis is unpowered | the moving axis halts within about 0.2 s |
| Unplug the USB adapter during a slow move | the program reports the port lost within a second. The axis runs to its target: nothing can reach it. Plug in, reconnect, home. |
| Close the GUI during a jog | the axis halts before the window goes |
| E-stop (Esc) with an error box on screen | every axis leaves Operation Enabled; the box stays up |

## What "homed" cannot see

The library drops an axis' homed flag when its drive reports a fault, stops
answering, or is found no longer enabled without having been disabled through
the library; `disable()` and `quick_stop()` look before they switch it off. It
cannot see a drive that is switched off and on **while it is disabled** and
nobody is talking to it: after that the axis still counts as homed.

A drive that is switched off and on also starts with the values it has saved:
what `connect()` wrote (polarity, limits, ramps) is gone. When the library has
seen the power go (the same three signs), `enable()` and the moves are refused
until the axis is set up again. After any power cycle: connect again, or call
`initialize_motor_parameters(axis)`, then home.

Worth trying once on the rig: home, cut the motor supply and restore it, then
press Stop or E-stop and enable again. Enable must be refused with "its drive
was switched off"; after `initialize_motor_parameters(axis)` it must work, and
the axis must ask to be homed.

## Still to be answered on a drive

- Does a block read of three registers at 0x037F (error code, control word,
  status word) answer on the STM28? On a servo drive it does (Z4,
  2026-12-22), so a status read can become one request there.
- The highest speed and acceleration each axis runs without a fault. The
  tables say 500 mm/s and 5000 mm/s² for every servo axis; the notes record
  Z4 at about 110 mm/s, and a fault at 4000 mm/s².
- `bench/alarm_history.py` on a drive that has an alarm recorded: its
  addresses (0x0000 to 0x0009) have not been checked.
