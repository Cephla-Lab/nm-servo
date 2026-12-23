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
- `quick_stop_all()` and the halt at `disconnect()` give every axis one
  attempt before any axis is retried: an axis that does not answer holds the
  others' stop back by 0.1 to 0.2 s, not by its own three attempts.
- New: `stop_all(axes=None)` halts several axes the same way, without waiting
  for rest. It and `quick_stop_all(axes=None)` take the axes in the order
  given (name the moving one first). `ServoService.answered_axes` lists the
  axes a stop can reach, without touching the port.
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
- `move_by()` on a homed axis sends the target it checked, as an absolute
  position: the distance counts from where the axis is when it is called. It
  used to send a relative set-point, which the drive adds to the move in
  progress: called during a move, a target that had passed the stroke check
  could lie beyond the stroke. An unhomed axis still gets a relative set-point
  (creep speed, no stroke check).
- `ModbusClient.write_register_32bit` raises `ValueError` for a value that
  does not fit the register.

### Connecting

- `connect()` sets up and verifies every axis of a service built with
  `axis_configs`, and fails on the first one that does not answer or does not
  keep a value, with the port closed and the axis named. It used to set up the
  current axis only. `connect(axes=[...])` names the axes; `axes=()` opens the
  port and touches no drive. A service built without `axis_configs` still sets
  up only its current axis, and now warns (`DeprecationWarning`).
- `connect()` refuses a drive whose encoder scaling (608Fh) differs from the
  configuration (`AxisConfigMismatchError`) before writing anything. It used
  to overwrite it, which rescales the position the drive reports.
  `connect(overwrite_scaling=True)` restores the old behaviour. Every axis is
  looked at (does it answer, is its scaling right) before any axis is
  written, so a refused connect leaves the whole bus as it found it.
- A value the drive already holds is not written. Reconnecting to a rig that
  was left set up sends reads only.
- A drive whose power stage is on (Operation Enabled, or holding in Quick
  Stop Active) is written no set-up value: if one differs, `connect()` raises
  `MotorStateError`. Its motion profile (6081h, 6083h-6085h) is written only
  if the axis stands still; on an axis that is moving it is left as it is.
- `connect()` on a service that is connected raises `ConnectError`. It used to
  open the port a second time.
- `enable`, `home`, `move_to`, `move_by`, `jog` and `set_home_position` raise
  `MotorStateError` for an axis that was not set up on this connection.
  `connect()` sets up the axes it is given; `initialize_motor_parameters(axis)`
  adds one. Stopping and reading are never refused.
- The same calls raise `MotorStateError` for an axis whose drive was found
  switched off without a fault, or stopped answering, since it was set up: a
  drive that was switched off and on starts with the values it has saved, and
  what `connect()` wrote (polarity, limits, ramps) is gone. On Z4 a move
  would then run mirrored, and a quick stop would brake at 38 mm/s² instead
  of 1000. `initialize_motor_parameters(axis)`, or connecting again, sets the
  axis up; then home it. Each of these calls now starts with one status read.
  Not seen: a drive switched off and on while it is disabled and nothing
  reads it.
- The default current axis is the first configured one (still Z4 for the
  default table).
- Selecting an axis (`current_axis = ...`, `switch_axis()`) only selects. Both
  used to write the axis' parameters; `initialize_motor_parameters(axis)` does
  that. `switch_axis()` no longer checks that the axis answers.
- `initialize_all_motors()` is removed: `connect()` does it, and stops at the
  first failure instead of logging and carrying on.
- `enable_all`, `disable_all`, `quick_stop_all` and `home_all` act on
  `connected_axes`, not on every configured axis.
- `AxisConfig.encoder_resolution` has no default (it was 10000).
- New: `Motor.ensure(register, value)`, `Motor.read_register(register)`,
  `ServoService.connected_axes`.
- Removed from `Motor`, because set-up no longer calls them and each wrote
  without reading back: `set_control_mode_cia402`, `set_quick_stop_deceleration`,
  `set_homing_timeout`, `set_blocking_parameters`, `set_di_config`,
  `set_encoder_resolution`, `set_gear_ratio`, `set_polarity`,
  `set_brake_auto_control`, `set_software_limits`,
  `set_position_restore_mode`, `set_restore_blocking_position`. Use
  `Motor.ensure(Registers.X, value)`. Its alias `write_checked` is gone too.

### Faults and disabling

- `enable()` on a drive in Fault raises `MotorFaultError` (a
  `MotorStateError`; `error_code` is the drive's 603Fh). It used to reset the
  fault and enable. `enable(reset_fault=True)` restores the old behaviour.
  `home()` and `set_home_position()` enable through the same call, so they
  no longer clear a fault either.
- `disable()` ends with the power stage off from every state. From Quick Stop
  Active, where it used to return with the drive still holding torque, it
  writes Disable Voltage and waits for Switch On Disabled. In Fault it returns
  without writing.

### Homing

- `move_to()` on an axis that has not been homed on this connection raises
  `NotHomedError` (a `MotorStateError`): before homing, a position and the
  stroke check mean nothing. `move_to(require_homed=False)` restores the old
  behaviour, for a caller that knows the drive's position is right.
- `move_by()` and `jog()` on an axis that is not homed may only creep: a
  speed above the axis' `homing_velocity_high` raises `ValueError`, and
  `move_by` does not check the stroke. `require_homed=False` lifts both.
- Homed is set where a homing run ends well: a blocking `home()`,
  `set_home_position()`, or a run started with `home(wait=False)` and polled
  to its end. It is now lost when the drive reports a fault; when the drive is found no
  longer enabled without having been disabled through the library (it was
  switched off and on); when it leaves a whole request's worth of attempts in
  a row unanswered; when setting the axis up writes anything but the motion
  profile, also if the set-up then fails; when a homing run or
  `set_home_position()` begins (it is homed again when that ends well); and on
  disconnect or a new connect. It used to survive all but a disconnect.
  `fault_reset()` with no fault present changes nothing.
- `disable()` and `quick_stop()` look at the drive before they switch it off
  (one read; a quick stop makes one attempt and is sent whatever it finds), so
  a drive that lost its power while enabled is found by them too. A look that
  gets no usable answer un-homes the axis. The look is a second request on
  the bus: while another axis is not answering, it can hold the stop word
  back by one more attempt (0.1 s). What stays unseen: a drive switched off
  and on while it is disabled and nobody is talking to it.
- New: `ServoService.is_homed(axis)`, which sends nothing. The flag is kept by
  the motor object (`Motor.is_homed`, `Motor.clear_homed(why)`).
- GUI: Go and the presets are disabled until the axis is homed, and the jog
  speed is limited to the homing speed until then.

### Rig data

- The axis tables moved to `servo_service/rigs.py`, one per stage: `ISS_AXES`
  (Z4), `XYG321A_AXES` (X1, Y2, Z3), `TILTER_AXES` (T5).
  `DEFAULT_AXIS_CONFIGS` is still importable from
  `servo_service.high_level_api.axis_config`; it is now the first two only.
  T5, whose values are provisional, is no longer in it, and the main window no
  longer offers it; the tilt window is unchanged.
- `AxisConfig` is frozen. Code that assigned to a field now raises
  `dataclasses.FrozenInstanceError`; make a copy with
  `dataclasses.replace(config, field=value)` and pass it in `axis_configs`.
  That is how a rig changes a limit or any other number without editing the
  library.
- New field `AxisConfig.position_window` (axis units): written to 6067h when
  set.
- `positioning_accuracy`, `repeat_accuracy`, `max_payload_horizontal` and
  `max_payload_vertical` are optional, and moved after `encoder_resolution`:
  build an `AxisConfig` by keyword.
- A `brake_do_number` other than 1 is refused when the `AxisConfig` is built,
  not at connect.
- New: `DIFunction`, `DOFunction` (the input and output function numbers, by
  name), `ServoService.configured_axes`.

### Timing

- New: `Timing`, a frozen dataclass of every wait the motor layer makes (state
  changes, the set-point handshake, homing settle, a homing run too short to
  be seen, stop, standstill, save,
  the move timeout's factor and margin, how long a wait rides out a silent
  bus). `ServoService(timing=Timing(stop_timeout=10.0))` sets them; the
  defaults are the values the library always used. The wait for one Modbus
  reply and the retries stay `ServoService(timeout=..., retries=...)`.
- `Motor`'s class constants for these waits (`SET_POINT_TIMEOUT`,
  `HOMING_SETTLE_TIME`, `DEFAULT_POLL_INTERVAL` and the others) are gone;
  `DEFAULT_MOTION_TIMEOUT` remains.

### Homing order

- New field `AxisConfig.home_order` (default 0). `home_all()` homes the
  connected axes one at a time, lowest first, and stops at the first failure:
  on the XYG321-A stage Z3 lifts clear before X1 and Y2 move. It used to home
  them in the order they were configured, and carried on after a failure.
- `home_all(wait=False)` raises `ValueError` when the axes have different
  `home_order`: it cannot hold the later ones back.
- Stage window: Home all follows `home_order` instead of the axis' name, and
  is refused when an axis that homes earlier does not answer.

### Errors

- New: `ServoError`, the base of everything the library raises on purpose.
  `MotorError`, `ModbusError` and `SerialPortError` derive from it, so one
  `except ServoError` covers a call.
- Where the library raised a plain `ValueError` it raises `ServoValueError`,
  and a connect that finds an axis silent raises `ConnectError`. They are a
  `ValueError` and a `RuntimeError` as well, so older `except` clauses still
  catch them.
- `modbus_rtu.TimeoutError`, which shadowed the builtin, is gone (see the next
  item: one attempt that times out is a `ReadTimeoutError`, and a request
  that got no reply on any attempt is a `NoResponseError`, as before).
- Fewer error classes, 23 instead of 30. Seven that a caller could not act on
  differently are folded into two:
  - a reply that is no valid answer (`CRCError`, `ResponseError`,
    `SlaveIdMismatchError`, `FunctionCodeMismatchError`) is a `FrameError`;
    the message says which it was. The client retries after one, as before.
  - a port that will not open (`PortNotFoundError`, `PortAccessError`) is a
    `PortOpenError`; the message says "port not found" or "no permission, or
    another program has it open".
  `SerialCommError` is folded into `SerialPortError`, the one base class for
  port errors.

### Without waiting

- New: `ServoService.motion_state(axis)` and `homing_state(axis)`, for a
  caller that starts a move or a homing run with `wait=False` and polls. Each
  call is one look at the drive under the rules the blocking calls apply, and
  raises what they raise (a fault, a limit switch, a move that ended away from
  its target, a stop). They do not time out: the caller owns the deadline.
  `Motor.poll_motion()` and `Motor.poll_homing()` are the same one layer down.
- `home(wait=False)` can now end homed: the axis is homed when a poll
  (`homing_state()`, or `Motor.poll_homing()`) sees the run end well.
- One rule says when a homing run is over: the drive shows "homing attained"
  in homing mode and the axis has come to rest. It is then looked for at its
  home position (607Ch), within the new `AxisConfig.homing_rest_distance`
  (1 mm). A run that was never seen under way and rests elsewhere gives
  `MotorStateError`, the axis is halted, and `home_all()` starts no later
  axis. A run that was seen under way and rests elsewhere counts, and a
  warning in the log gives the two positions. So:
  - A run that ends before anyone looks (the axis was already at its switch)
    is seen to finish: `home()` used to wait out the whole homing timeout, and
    a poller never saw it end. It takes about a second longer than a run that
    was seen under way.
  - A drive that takes the start and does not run, on an axis that was homed
    before and stands away from home, fails after about 1.5 s ("did not start
    homing"). Not covered: such a drive on its first homing since power-up
    runs into the homing timeout (the axis is then halted too), and one whose
    axis already stands within the rest distance of home is taken as homed.
  - An axis that really rests farther than 1 mm from home after its run homes
    as before, with that warning each time; a larger `homing_rest_distance` in
    its table ends the warning.
  - `home(wait=False)` returns as soon as the run is started.
- `set_home_position()` is held to the same rule, with the drive's position
  window (6067h) as the distance: the position is expected to read 0
  afterwards. A drive that took the start and did not set the zero gives
  `MotorStateError`, and the axis is not homed. Setting the zero takes about
  a second.
- `Motor.get_status(fields=("state", "position"))` reads only what is asked
  for; the fields left out are `None` in the result. The default reads
  everything, as before. (`MotorStatus.position`, `velocity`, `torque` and
  `operation_mode` are therefore typed `Optional[int]`.)
- New field `AxisConfig.arrival_tolerance` (axis units): how far from its
  target an absolute move may end before it raises `MoveIncompleteError`.
  Default as before: 20 times the drive's position window, at least 1000
  counts.
- One definition of "at rest": the position stays within the drive's position
  window (6067h) for `Timing.homing_settle_time` (0.3 s). `stop(wait=True)`
  and the standstill wait after a limit switch use it, in place of "below
  10 rpm" and "below 1 rpm twice". On the tilt motor, which never reaches
  10 rpm, `stop(wait=True)` used to return while the axis was still moving.
  A `stop(wait=True)` therefore takes about 0.3 s longer than before.

### The serial port

- A port that fails under a read or a write (the USB adapter unplugged)
  raises `PortDisconnectedError` at once and is closed. A failed read used to
  be returned as no data, so the caller saw `NoResponseError` after every
  retry had timed out, and the port still counted as open. A write that fails
  for another reason than a timeout is treated the same way; a write timeout
  is still a `WriteError`.
- On Linux and macOS the port is opened exclusively: a second program on the
  same adapter is refused (`PortOpenError`) instead of corrupting frames.
  Windows already did this.
- `SerialPort.read_until` no longer reassigns the port's timeout on every
  pass. It can overrun its deadline by at most the timeout the port was
  opened with.
- A request that gets no reply waits its timeout once. On Windows it could
  wait twice (0.2 s per attempt instead of 0.1 s): the clock there steps
  every 15.6 ms, so a read that had just timed out could look unfinished.
- The simulator's clock is `time.perf_counter()`: on Windows with Python
  before 3.13 its drives stood still between two ticks of `time.monotonic()`.

### Modbus

- The reply to a write is compared with the request: the address and the
  value (function 0x06), or the address and the number of registers (0x10).
  A reply that echoes something else, or comes from another slave or with
  another function code, is a late reply to an earlier request: the buffer is
  cleared and the request retried, and only a mismatch on every attempt
  raises (`FrameError`). Such a reply used to be accepted as written,
  or raised at the first attempt.
- The receive buffer is cleared after the silent interval between frames, not
  before it.

### What the library knows about the drive

- The fault-code table moved from the GUI into the library:
  `servo_service.motor_control.describe_fault(code)` and `FAULT_CODES`
  (`servo_gui.fault_codes` is gone). `MotorFaultError`'s message names the
  fault.
- `repr(motor)` shows the state last seen instead of reading it from the drive.

### Removed because nothing called them

Not the library, the GUI, the examples or the bench scripts. If a program of
yours used one, the replacement is in brackets.

- `ServoService`: `get_all_axis_status` (loop over `get_axis_status`),
  `is_brake_released`, `planned_writes`; `get_all_axis_configs`.
- `Motor`: `set_target_velocity`, `read_digital_outputs`,
  `read_do_physical_state`, and ten one-register readers only the tilt window
  used (`read_slave_address`, `read_encoder_bits`, `read_polarity`,
  `read_firmware_version`, `read_rated_voltage`, `read_under_voltage_point`,
  `read_over_voltage_point`, `read_position_internal`,
  `read_position_restore_mode`, `read_restore_blocking_position`):
  `read_register(Registers.X)` reads any register the same way.
  `DEFAULT_STATE_TIMEOUT` (`Timing.state_timeout`), and the twelve setters
  listed under Connecting.
- State decoding: `STATE_TRANSITIONS`, `get_command_control_word`,
  `StateMachine.get_path_to` and its properties other than `current_state`,
  `decode_status_word_flags`, `is_warning`, `is_operation_enabled`
  `is_fault`, `is_target_reached` (`get_axis_status()` reports both, and
  `StatusWordBits` names the bits; `decode_status_word` remains).
- Modbus: `ModbusClient.connect` and its use as a context manager (the service
  opens the port), `parse_write_response`, `FunctionCode.is_read` / `is_write`,
  `extract_crc`, `BroadcastError`, `ModbusExceptionResponse.is_illegal_*`.
- Serial: `SerialPort.read_all`, `set_baudrate`, `configure`, `send_break`,
  `out_waiting`, `PortConfigError`; the `details` dictionary on serial errors
  (each error keeps its attributes, such as `port_name` and `timeout`); `PortScanner.find_port`,
  `find_rs485_adapters`, `find_by_vid_pid`, `find_by_serial_number`,
  `is_port_available`, `get_platform_port_prefix`, `refresh`;
  `PortInfo.is_usb`.

### Examples and documents

- `examples/stage_demo.py` replaces `examples/basic_usage.py`, which printed
  code instead of running it. The demo homes the XYG321-A stage, starts a move
  on each axis without waiting and polls them; it runs on the simulator unless
  given `--port`.
- `examples/move_axis.py` refuses a `--position` outside the axis' stroke
  before it opens the port. It used to enable and home the axis first.
- The vendor manuals are no longer in the repository: they may not be
  reprinted without NiMotion's authorization. `documents/README.md` lists
  each by revision and SHA-256.
- The first version's requirements, design, API reference, test plan and test
  results are removed: they described code that no longer exists. Git has
  them.

### GUI

- Stage window: Stop, Stop All and E-stop also reach an axis whose set-up was
  refused at connect. Its drive answers, and may be moving.
- Main window: Stop goes to the axis last told to move and, when another axis
  is selected, to that one as well. The moving axis is no longer dropped as
  the Stop target for missing status reads.

- Stage window: an axis that misses two status reads in a row goes offline:
  it leaves the poll and takes no commands. It is asked every 2 s whether it
  is back, and is set up again when it answers (also an axis that was absent
  at connect). Stop, Stop All, E-stop and the release of a jog are still sent
  to it, after the axes that are online, and its Stop button stays enabled:
  it may be moving. A status poll is one attempt, not three.
- Main window: the axis last told to move stays the target of Stop until it
  has been seen at rest twice, whatever became of the command and whichever
  axis is selected. E-stop goes to every axis set up on the connection, the
  moving one first (it reached only the selected axis). Disconnect is refused
  during a jog.
- Main and stage windows: a Stop pressed after Go, but before the command
  thread has begun the move, cancels the move. It used to halt an idle axis,
  after which the move started.
- All three windows: an error is shown in a box that does not block the
  window, one box per window (a new error replaces its text). Space (Stop)
  and Esc (E-stop) are application-wide shortcuts in the main and stage
  windows, so they work while the box has the focus. A modal box used to take
  the keyboard: Space closed it and stopped nothing.
- Main window: at exit the axes are halted and seen at rest before the drives
  are disabled. A jog that was running used to be disabled in mid-travel. An
  axis that is not seen at rest in time is left enabled and halted, not
  disabled. E-stop and the halts at exit give every axis one attempt before
  any is retried, and a silence does not count towards "at rest".
- Stage window: asking whether an axis has answered no longer waits for the
  serial port (Stop All asked on the GUI thread).
- Stage window: closing it while a connect was running left the port open
  once the connect finished. The close now waits for the connect.
- Main window: "Move by" has its own distance box (negative values, and steps
  smaller than the start of the stroke). It shared the absolute target's box,
  which only accepts positions inside the stroke.
