# Test Report: TC-L4-001 PP Mode Position Motion

## Test Information

| Item | Content |
|------|------|
| Test Case ID | TC-L4-001 |
| Test Name | PP Mode Position Motion |
| Test Layer | Layer 4 - Motion Control Layer |
| Test Date | 2026-01-09 |
| Test Device | /dev/ttyUSB0 (FT232R USB UART) |
| Baud Rate | 115200 |
| Target Slave | Z axis (address 0x03) |

---

## Test Objective

Verify the position motion function in Profile Position (PP) mode:
- PP mode setting
- Motion parameter configuration
- Position motion execution
- Target reached detection

---

## Test Execution Results

### Test 1: Check Initial State

| Item | Content |
|------|------|
| **Status word** | 0x0231 |
| **Drive status** | Ready to switch on |
| **Current position** | 0 pulses |
| **Current mode** | 1 (PP) |
| **Test status** | **Pass** |

---

### Test 2: Set PP Mode

| Item | Content |
|------|------|
| **Value written** | 1 (PP mode) |
| **Readback value** | 1 (PP mode) |
| **Test status** | **Pass** |

---

### Test 3: Set Motion Parameters

| Item | Content |
|------|------|
| **Profile velocity write** | Fail |
| **Exception code** | 0x06 (slave device busy) |
| **Profile velocity read** | 1000 (existing value) |
| **Test status** | **Fail** |

**Note**: The profile velocity (6081h) write failed, but the read returned the valid value 1000.

---

### Test 4: Enable Operation

| Item | Content |
|------|------|
| **After Shutdown** | Ready to switch on (0x0231) |
| **After Switch On** | Switched on (0x0233) |
| **After Enable** | Operation enabled (0x0637) |
| **Test status** | **Pass** |

---

### Test 5: Execute Position Motion

| Item | Content |
|------|------|
| **Start position** | 0 pulses |
| **Target position** | 1000 pulses |
| **Trigger control word** | 0x001F |
| **SET_POINT_ACK** | True (drive acknowledged) |
| **TARGET_REACHED** | False |
| **Final position** | 0 pulses (did not move) |
| **Test status** | **Fail** |

---

### Test 6: Return to Origin

| Item | Content |
|------|------|
| **Test status** | **Fail** (motor did not move) |

---

### Test 7: Disable Operation

| Item | Content |
|------|------|
| **Final state** | Ready to switch on (0x0231) |
| **Test status** | **Pass** |

---

## In-depth Diagnostic Results

### Register Status

| Register | Address | Value | Description |
|--------|------|-----|------|
| Control word | 0x0380 | 0x0006 | Normal |
| Status word | 0x0381 | 0x0231 | Ready to switch on |
| Error code | 0x0382 | 0x0000 | No error |
| Operation mode | 0x03C2 | 1 | PP mode |
| Actual position | 0x03A7 | 0 | Always 0 |
| Target position | 0x03BD | 1000 | Set correctly |
| Profile velocity | 0x03C4 | 1000 | Normal |
| Actual velocity | 0x03AF | 0 | No motion |
| Actual torque | 0x03BA | 0 | No output |

### Encoder Parameters

| Parameter | Value | Description |
|------|-----|------|
| Encoder increment (608Fh:01) | 0 | **Abnormal - not configured** |
| Motor revolutions (608Fh:02) | 0 | **Abnormal - not configured** |

### Digital IO Status

| Signal | Status |
|------|------|
| Positive limit | False |
| Negative limit | False |
| Home switch | False |

---

## Problem Analysis

### Observed Phenomena

1. **Communication normal**: Modbus communication works normally, register read/write responds correctly
2. **State machine normal**: CiA402 state transitions execute correctly
3. **Command reception normal**: SET_POINT_ACK = True, drive acknowledged receipt of target position
4. **Motor did not move**: Position remains 0, velocity and torque are both 0

### Possible Causes

1. **Hardware level**:
   - Motor main power not on
   - Motor and drive not properly connected
   - Motor brake not released
   - Encoder signal abnormal

2. **Parameter configuration**:
   - Encoder resolution not configured (608Fh returns 0/0)
   - May require an additional enable signal

3. **Address mapping**:
   - Some 32-bit register addresses may be incorrect
   - Profile velocity write failed (exception code 0x06)

---

## Test Results Summary

| No. | Test Item | Result | Notes |
|------|--------|------|------|
| 1 | Check initial state | **Pass** | State normal |
| 2 | Set PP mode | **Pass** | Mode switch successful |
| 3 | Set motion parameters | **Fail** | Velocity write exception |
| 4 | Enable operation | **Pass** | State transitions correct |
| 5 | Execute position motion | **Fail** | Motor did not move |
| 6 | Return to origin | **Fail** | Motor did not move |
| 7 | Disable operation | **Pass** | Disabled correctly |

**Total: 4/7 passed, 3/7 failed**

---

## Conclusion

**Test Result: Partial Pass (4/7)**

### Passing Functions

- Modbus communication
- CiA402 state machine transitions
- PP mode setting
- Target position write
- Control word commands

### Issues to Resolve

1. Motor physical layer unresponsive (possibly a hardware issue)
2. Some parameter writes failed (profile velocity)
3. Encoder parameters not configured

### Recommendations

1. **Check hardware connections**:
   - Confirm motor main power is on
   - Check the connection between motor and drive
   - Confirm the brake is released (if any)

2. **Check the encoder**:
   - Confirm the encoder signal is normal
   - Configure the encoder resolution parameters

3. **Use host computer software**:
   - Use the NiMotion official software to verify motor motion
   - Confirm the drive parameter configuration is correct

---

*Test report generated on 2026-01-09 16:50*
