# T5 tilt bring-up (STM2851 stepper)

The plate tilter's tilt motor on a PC, before the tilter board's RP2040 takes
over. Design: AI-docs `nm-servo/in-progress/2026-10-12-t5-tilt-axis-design.md`.

## Tool

    python -m servo_gui.tilt              # or: servo-tilt
    python -m servo_gui.tilt --simulate   # port "sim://", no hardware

- **Connect** reads only. The identity panel shows encoder bits, 608Fh, control
  mode, restore mode and cut, 607B/C/Dh, inputs, voltages; warnings flag a scale
  that differs from the T5 config, a bus below 0.8 × rated voltage (Save refused)
  and an under-voltage point within 1 V of the bus.
- **Angle** is computed from the drive's own 608Fh/6091h, labelled with that
  scale. Raw 6064h and 6063h are always shown.
- **Apply** (open or final limits) needs address 5 and a disabled, stationary
  drive. Motion unlocks only after every write reads back. A failed Apply shows
  the drive's error and lists the registers that now differ, and the identity
  panel is re-read (608Fh may already have changed). Reconnecting locks motion
  again; so does a raw write that breaks the read-back (607Dh and 6081h excepted:
  moves rewrite 6081h). A 607Dh that differs from what Apply wrote is flagged ⚠
  on the identity panel instead; Apply writes it again.
- **Stop, Disable, Reset alarm** work whenever connected, also while Disconnect,
  closing or the address change is stopping the axis; Stop then only says so in
  the status bar, because that procedure halts the axis itself. Reset alarm =
  Disable, then control word 0x0000 → 0x0080 → 0x0000 (B03 8.3); it clears
  0x8613/0x8614, which pause and lock the axis without the Fault state.
- **Move to, Move by and jog** start only from an angle inside −82…+7° (the
  stroke ±2°, whatever the drive limits): before the zero is set the angle can
  read anything, and a move from there would sweep the holder across the unused
  arc. Set zero stays available.
- **Disconnect and closing** halt the axis, confirm it is at rest (6064h steady:
  606Ch is whole rpm, 1 rpm = 6 °/s, so it reads 0 through slow motion and the
  end of every deceleration; 20 °/s is 3.3 rpm) and wait for every request to
  finish before the port closes. A drive in Quick Stop Active is still braking:
  the stop is confirmed only once its position holds. If the stop cannot be confirmed, they ask. While
  this runs the window greys out Disconnect, Export and the command and setting
  buttons.
- **Settings wait for a confirmed stop**: Apply, raw writes, Save and the address
  change are refused while a jog or stop is pending; a raw write needs the axis
  at rest (it may stay enabled). Motion permission is revoked during every
  settings change and when the drive stops answering. Polling pauses while Save
  runs, so a drive that is silent while it writes its flash does not count as
  lost.
- **Raw writes** are checked against the register size in the window first
  (16-bit −32768…65535, 32-bit −2147483648…4294967295; decimal, leading zeros
  allowed, or hex with 0x), so a typo does not touch the lock. Writes to 6040h
  (0x0380), 6060h (0x03C2), 607Ah (0x03E7/8) and 60FFh (0x0448/9) are refused:
  they could start motion past the lock.
- **Record** logs raw values and the scale used; **Export CSV** saves the log.
- **The T5 config** (`servo_service/high_level_api/axis_config.py`,
  `DEFAULT_AXIS_CONFIGS`) is read once when the window starts: after editing it
  (steps 4, 6 and 10), close the window and start it again before Apply.

## Wiring

24 V (12–30 V) to the motor's VCC/GND; USB-RS485 adapter A → motor pin 1 (485+),
B → pin 2 (485−), GND → pin 3. 115.2 kbps. Nothing on the DI/DO pins.

## Steps

"Power-cycle" means: Disable, Save (when the step changed settings), wait for
the save to be confirmed, power off, power on, reconnect read-only. After every
reconnect, take the step's readings first (restore readings come before Apply,
enabling or re-zeroing), then **Apply again** before any motion. Record each step.

1. **Identity.** Connect at address 1. Record. If bus < 0.8 × 2000h:07h: confirm
   the model (STM2851, 24 V rated), Disable, write 2000h:07h (0x0063) = 24 with the
   raw row, read back, Save, power-cycle, read again.
2. **Hand-turn check.** Drive disabled: turn the holder through a measured angle
   (inclinometer), e.g. 10°; record 6063h/6064h before and after. DI1 must read
   high (inactive) in the inputs line.
3. **Address.** Change address → 5; power-cycle; connect at 5.
4. **Scale.** If 2000h:19h is not 17, set `encoder_resolution` in the T5 config
   (`servo_service/high_level_api/axis_config.py`) and restart the window first.
   Apply, open limits; power-cycle; repeat step 2: the 6064h change must match the
   measured angle.
5. **Zero, before any attached motion.** Level the plate. Set zero here. Record:
   which of 6063h/6064h became 0? Disable, Save, power-cycle; read before enabling.
6. **Direction, slowly.** Enable; Move by −2° at 2 °/s: the holder tilts toward
   the tilt side (the tilt reads negative on this drive; the plate-tilter app
   shows the negative). Do not reverse it with `driver_polarity`: on the STM2851,
   0x80 shifted the angle by about 4.5° instead of mirroring it, and a move under
   it ended in 0x8613 (bench 2026-10-16). T5 keeps 0x00.
7. **Final limits.** With the angle inside −82…+7°: Apply, final limits;
   power-cycle; Apply again; move to +5° and −80°.

   Steps 8-10 were written for the first range (−5…+30°, tilt positive): take the
   negative of each angle, and in step 10 use the lower limit 607Dh:01h (0x03EF).
   7b. **Supply margin.** Read 2001h:10h. If within 1 V of 22.8 V (the tilter's
   worst case), choose a model-appropriate threshold with protection kept on;
   Disable, write it, read back, Save, power-cycle, read again. Verify under load
   at 22.8 V: moves at default and maximum speed with the plate attached, watching
   the bus voltage and 603Fh.
8. **Restore.** For 2005h:18h = 1, then 0: write it (raw row), read back, Disable,
   Save, power-cycle, read it again. Retention: move to +20°, cut power, power on,
   read before Apply/enable/zero; repeat at −5° and +30°. Unpowered movement: at
   0°, cut power, tilt by hand to about +20°, power on, read; repeat near −5° and
   +30°. Record retention and unpowered movement as separate rows.
9. **Cut point.** Read the factory 2005h:1Dh (0x012F). Motor uncoupled: write a
   trial value, Save, power-cycle, turn by hand to either side unpowered, power on,
   see where the sign flips. Choose the cut opposite the working range.
10. **Overrun and recovery.** Final limits applied, angle +5°: write 607Dh:02h
    (0x03F1, 32-bit) = +10° in counts. Move to +20°. Expect 0x8613 with the drive
    still enabled. Record status word and 603Fh after each attempt: (a) move to +5°
    with no reset; (b) Disable, Reset alarm, Enable, move to +5°; (c) does the
    alarm return while past +10°? Then Apply, final limits restores 607Dh. If none
    recovers cleanly: set the T5 config's drive limits to ±math.inf
    (`axis_config.py`), restart the window, Apply, read back, Disable, Save,
    power-cycle, read again.
11. **Settle.** Export the CSV. Encoder resolution, polarity, restore mode 1 with
    its cut, and the drive limits (if step 10 fell back) go into the T5 config;
    the commissioning writes go into the tables below.

## Writes on every connect (the RP2040 reference)

Values for 131072 counts per turn. 32-bit values high word first. Rows 4-9 are
read back after writing (the drive caps the profile at the limits silently).
These writes change RAM only, and the drive keeps them until power-off. Saving
them to flash is a separate step: 1010h:01h = 0x65766173 ("save") at 0x0026,
with the drive disabled; it reads 1 once the save succeeded.

| # | Object | Address | Value |
|---|--------|---------|-------|
| 1 | 2002h:01h control mode | 0x00B1 | 0 |
| 2 | 608Fh:01h / :02h | 0x0406 / 0x0408 | 131072 / 1 |
| 3 | 6091h:01h / :02h | 0x040E / 0x0410 | 1 / 1 |
| 4 | 607Fh max profile velocity | 0x03F4 | 32768 (90 °/s) |
| 5 | 60C5h / 60C6h max accel / decel | 0x043B / 0x043D | 364088 (1000 °/s²) |
| 6 | 6081h profile velocity | 0x03F8 | 7281 (20 °/s) |
| 7, 8 | 6083h / 6084h | 0x03FC / 0x03FE | 36408 (100 °/s²) |
| 9 | 6085h quick stop | 0x0400 | 145635 (400 °/s²) |
| 10 | 2005h:1Ch homing timeout | 0x012E | 60000 |
| 11 | 2007h:13h / :15h | 0x0170 / 0x0172 | 300 / 500 |
| 12 | 607Eh polarity | 0x03F3 | 0x00 |
| 13 | DI1 function / logic | 0x00D5 / 0x00D6 | 31 / 0 |
| 14 | DI2, DI3 function / logic | 0x00D7–0x00DA | 0 / 0 |
| 15 | 2005h:18h restore | 0x012A | 1 (after step 9) |
| 16 | 2005h:1Dh cut | 0x012F | (from step 9) |
| 17 | 607Dh:01h / :02h | 0x03EF / 0x03F1 | −29855 / 2548 |

## Commissioning writes (once per motor, saved in the drive)

| Object | Address | Value | Step |
|--------|---------|-------|------|
| 200Ch:02h address | 0x0230 | 5 | 3 |
| 2000h:07h rated voltage | 0x0063 | 24 if needed | 1 |
| 2001h:10h under-voltage point | 0x0094 | from 7b | 7b |

## Checks on the tool itself

- **Dither at rest.** Enabled and at rest, does 6064h change by more than 1 count
  between polls? Standstill (Disconnect, Apply, raw writes) allows 1 count in
  0.2 s (`STANDSTILL_COUNTS` in `servo_gui/tilt_model.py`). If it dithers more,
  Disconnect reports "not confirmed" on an enabled drive at rest: raise it to
  about 3 (0.1 °/s still moves 7 counts in 0.2 s).
- **Save and the poll.** During Save, does the drive stop answering? The window
  pauses polling while Save runs; if "No response" or a lost-contact message
  still appears around Save, note how long the drive was silent.

## Results

| Date | Q | Answer |
|------|---|--------|
| | Q1 encoder bits | |
| | Q2 zero survives Save + power cycle | |
| | Q3 2005h:18h persists / when it takes effect | |
| | Q4 2005h:1Dh units | |
| | Q5 overrun recovery | |
| | Q6 soft limit in homing mode | |
| | Q7 rated voltage | |
| | Q8 single-turn restore after unpowered movement | |
| | Q9 under-voltage threshold | |
| | Q10 method 35 with DI1 = 31 | |
