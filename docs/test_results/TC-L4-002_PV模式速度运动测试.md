# Test Report: TC-L4-002 PV Mode Velocity Motion

## Test Information

| Item | Content |
|------|------|
| Test Case ID | TC-L4-002 |
| Test Name | PV Mode Velocity Motion |
| Test Layer | Layer 4 - Motion Control Layer |
| Test Date | 2026-01-10 |
| Test Device | /dev/ttyUSB0 (FT232R USB UART) |
| Baud Rate | 115200 |
| Target Slave | Z axis (address 0x03) |

---

## Test Objective

Verify the velocity motion function in Profile Velocity (PV) mode:
- PV mode setting
- Velocity parameter configuration
- Forward/reverse velocity motion
- Velocity target reached detection
- Halt stop function

---

## PV Mode Unit Description

| Parameter | Register | Unit |
|------|--------|------|
| Target velocity | 60FFh (0x0448) | user units/s |
| Actual velocity | 606Ch (0x03D5) | RPM |
| Profile acceleration | 6083h (0x03FC) | user units/s² |
| Profile deceleration | 6084h (0x03FE) | user units/s² |

**Unit Conversion** (encoder_resolution = 10000):
```
RPM = target_velocity × 60 / encoder_resolution
Example: 50000 user units/s = 50000 × 60 / 10000 = 300 RPM
```

---

## Test Execution Results

### Test 1: Check Initial State

| Item | Content |
|------|------|
| **Status word** | 0x0260 |
| **Drive status** | Switch on disabled |
| **Current velocity** | 0 RPM |
| **Current mode** | 1 (PP) |
| **Test status** | **Pass** |

---

### Test 2: Set PV Mode

| Item | Content |
|------|------|
| **Value written** | 3 (PV mode) |
| **Readback value** | 3 (PV mode) |
| **Test status** | **Pass** |

---

### Test 3: Set Velocity Parameters

| Item | Content |
|------|------|
| **Profile acceleration** | Wrote 100000, read back 100000 user units/s² |
| **Profile deceleration** | Wrote 100000, read back 100000 user units/s² |
| **Test status** | **Pass** |

---

### Test 4: Enable Operation

| Item | Content |
|------|------|
| **After Shutdown** | Ready to switch on (0x1231) |
| **After Switch On** | Switched on (0x1233) |
| **After Enable** | Operation enabled (0x0237) |
| **Test status** | **Pass** |

---

### Test 5: Forward Velocity Motion

| Item | Content |
|------|------|
| **Target velocity** | 50000 user units/s (≈300 RPM) |
| **TARGET_REACHED** | True |
| **Max velocity** | 300 RPM |
| **Final velocity** | 300 RPM |
| **Velocity target reached** | True |
| **Test status** | **Pass** |

---

### Test 6: Reverse Velocity Motion

| Item | Content |
|------|------|
| **Target velocity** | -50000 user units/s (≈-300 RPM) |
| **Min velocity** | -301 RPM |
| **Final velocity** | -300 RPM |
| **Velocity target reached** | True |
| **Test status** | **Pass** |

---

### Test 7: Halt Stop

| Item | Content |
|------|------|
| **Halt command** | 0x010F |
| **Stop time** | 0.69 seconds |
| **Final velocity** | -8 RPM (near stop) |
| **Test status** | **Pass** |

---

### Test 8: Disable Operation

| Item | Content |
|------|------|
| **Final state** | Ready to switch on (0x1231) |
| **Final velocity** | 0 RPM |
| **Test status** | **Pass** |

---

## Test Results Summary

| No. | Test Item | Result | Notes |
|------|--------|------|------|
| 1 | Check initial state | **Pass** | State normal |
| 2 | Set PV mode | **Pass** | Mode switch successful |
| 3 | Set velocity parameters | **Pass** | Parameter read/write correct |
| 4 | Enable operation | **Pass** | State transitions correct |
| 5 | Forward velocity motion | **Pass** | Reached target velocity |
| 6 | Reverse velocity motion | **Pass** | Reverse motion normal |
| 7 | Halt stop | **Pass** | Quick stop |
| 8 | Disable operation | **Pass** | Disabled correctly |

**Total: 8/8 passed, 0/8 failed**

---

## Key Findings

### PV Mode Characteristics

1. **High velocity accuracy**: Target 300 RPM, measured 300 RPM, error < 1%
2. **Direction switching normal**: Both forward/reverse velocity motion execute correctly
3. **Fast Halt response**: From -300 RPM to stop takes only 0.69 seconds
4. **TARGET_REACHED flag**: Set correctly after velocity reaches target

### Register Addresses Used

| Register | CiA402 Index | Modbus Address | Description |
|--------|-------------|-------------|------|
| Target velocity | 60FFh | 0x0448 | 32-bit, user units/s |
| Actual velocity | 606Ch | 0x03D5 | 32-bit, RPM |
| Profile acceleration | 6083h | 0x03FC | 32-bit |
| Profile deceleration | 6084h | 0x03FE | 32-bit |

---

## Conclusion

**Test Result: All Passed (8/8)**

The PV mode velocity motion function works completely normally:
- Mode switching correct
- Velocity control precise
- Forward/reverse motion normal
- Halt stop function effective
- CiA402 state machine works normally

---

*Test report generated on 2026-01-10 17:04*
