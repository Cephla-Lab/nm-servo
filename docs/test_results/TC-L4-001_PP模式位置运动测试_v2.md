# Test Report: TC-L4-001 PP Mode Position Motion (v2)

## Test Information

| Item | Content |
|------|------|
| Test Case ID | TC-L4-001 |
| Test Name | PP Mode Position Motion |
| Test Layer | Layer 4 - Motion Control Layer |
| Test Date | 2026-01-10 |
| Test Device | /dev/ttyUSB0 (FT232R USB UART) |
| Baud Rate | 115200 |
| Target Slave | Z axis (address 0x03) |
| Version | v2 (after byte order fix) |

---

## Differences from v1

### Fixed Issues

1. **32-bit register byte order error**
   - v1: Used little endian (low word at low address)
   - v2: Corrected to big endian (high word at low address)
   - Impact: Velocity/position read values abnormal

2. **Register address error** (fixed in v1)
   - Actual position: 0x03A7 → 0x03C8
   - Target position: 0x03BD → 0x03E7
   - Profile velocity: 0x03C4 → 0x03F8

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
| **Current position** | 61146540 pulses |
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
| **Profile velocity** | Wrote 50000, read back 50000 user units/s |
| **Profile acceleration** | Wrote 100000, read back 100000 user units/s² |
| **Profile deceleration** | Wrote 100000, read back 100000 user units/s² |
| **Test status** | **Pass** |

**Note**: PP mode uses user units (encoder pulses), not RPM.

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
| **Start position** | 61146540 pulses |
| **Target position** | 61156540 pulses (+10000) |
| **Trigger control word** | 0x001F |
| **SET_POINT_ACK** | True (drive acknowledged) |
| **TARGET_REACHED** | True |
| **Final position** | 61156544 pulses |
| **Position error** | 4 pulses |
| **Motion detected** | True |
| **Test status** | **Pass** |

---

### Test 6: Return to Origin

| Item | Content |
|------|------|
| **Initial position** | 61146540 pulses |
| **Final position** | 61146536 pulses |
| **Position error** | -4 pulses |
| **Test status** | **Pass** |

---

### Test 7: Disable Operation

| Item | Content |
|------|------|
| **Final state** | 0x0260 |
| **Test status** | **Pass** |

---

## Test Results Summary

| No. | Test Item | Result | Notes |
|------|--------|------|------|
| 1 | Check initial state | **Pass** | State normal |
| 2 | Set PP mode | **Pass** | Mode switch successful |
| 3 | Set motion parameters | **Pass** | Parameter read/write correct |
| 4 | Enable operation | **Pass** | State transitions correct |
| 5 | Execute position motion | **Pass** | Motor moved normally |
| 6 | Return to origin | **Pass** | Returned successfully |
| 7 | Disable operation | **Pass** | Disabled correctly |

**Total: 7/7 passed, 0/7 failed**

---

## Key Findings

### 32-bit Register Byte Order

The NiMotion drive uses **Big Endian**:
- High Word: base address (low address)
- Low Word: base address + 1 (high address)

```python
# Correct read method
values = read_holding_registers(slave, address, 2)
value = (values[0] << 16) | values[1]  # big endian

# Correct write method
high = (value >> 16) & 0xFFFF
low = value & 0xFFFF
write_multiple_registers(slave, address, [high, low])  # big endian
```

### PP Mode Units

- Position: user units (encoder pulses)
- Velocity: user units/s (not RPM)
- Acceleration: user units/s²

---

## Conclusion

**Test Result: All Passed (7/7)**

After fixing the byte order issue, the PP mode position motion function works completely normally:
- CiA402 state machine transitions correct
- Motion parameter setting correct
- Position motion executed precisely
- Position error within acceptable range (±4 pulses)

---

*Test report generated on 2026-01-10 16:59*
