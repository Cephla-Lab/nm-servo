# Changelog

What a caller of `servo_service` sees change. Where an argument restores the
old behaviour, the line names it.

## 0.3.0

The distribution is now named `nm-servo` (was `servo-motor-control`); the
import packages are still `servo_service` and `servo_gui`. One version covers
both: `servo_service.__version__`.

### Stopping

- A stop is never lost. A `stop()` or `quick_stop()` that lands while a move,
  a jog or a homing run is starting cancels it: the command raises
  `MotionInterruptedError`, also when it was called with `wait=False`.
- A stop goes ahead of the requests queued on the bus, and no longer waits
  for the retries to an axis that has stopped answering.
- One request attempt waits 0.1 s for its reply and is retried twice (was
  0.5 s and three times). `ServoService(timeout=..., retries=...)` sets both.
- A blocking move's default timeout follows the move: 1.5 times the profile's
  duration plus 5 s (was 30 s whatever the move). `move_to` and `move_by` take
  `timeout=`. `Motor(motion_timeout=...)` now only bounds homing.
- An axis whose wait ran out, or whose bus stayed silent for more than 2 s
  during a wait, is halted before the error is raised.
- `disconnect()` halts the enabled axes that have answered before it closes
  the port, and leaves them enabled. `disconnect(halt=False)` sends nothing.
- `enable()` is refused while `save_parameters()` is running on that axis.

### Commands are checked

- A speed is checked before anything is sent: `move_to`, `move_by`, `jog` and
  `set_velocity` raise `ValueError` for a speed that is zero or negative,
  above the axis' `max_velocity` (a jog is clamped to it instead), or less
  than one count per second. A negative speed used to reach the drive as a
  huge unsigned number.
- A move that names no speed runs at the axis' default speed
  (`default_velocity`, or what `set_velocity()` last set). It used to run at
  the speed of the move before.
- Millimetres become counts by rounding, not truncation, and the stroke is
  checked in counts. `stroke_min` and `stroke_max` themselves are inside the
  stroke, and `move_by(0)` at either end is accepted. A target can differ
  from the earlier one by one count.
- `ModbusClient.write_register_32bit` raises `ValueError` for a value that
  does not fit the register.
