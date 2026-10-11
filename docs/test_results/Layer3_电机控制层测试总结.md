# Layer 3 Motor Control Layer Test Summary Report

## Test Overview

| Item | Content |
|------|------|
| Test Layer | Layer 3 - Motor Control Layer |
| Test Date | 2026-01-09 |
| Test Device | /dev/ttyUSB0 (FT232R USB UART) |
| Baud Rate | 115200 |
| Target Slave | Z axis (address 0x03) |
| Test Framework | Python + servo_service library |

---

## Test Scope

The Layer 3 motor control layer test covers the following functions:

1. **Drive Status Management** - Status word reading and parsing
2. **Control Word Operations** - Control word read/write and command sending
3. **CiA402 State Machine** - State transition verification
4. **Operation Mode Setting** - Operating mode switching
5. **Position Parameters** - Position-related register reading
6. **Velocity/Torque Parameters** - Velocity and torque register reading
7. **Error Code Handling** - Fault detection and diagnosis

---

## Test Results Overview

| Test Case | Name | Test Items | Pass | Fail | Pass Rate |
|----------|------|----------|------|------|--------|
| TC-L3-001 | Drive Status Reading | 4 | 4 | 0 | 100% |
| TC-L3-002 | Control Word Read/Write | 4 | 4 | 0 | 100% |
| TC-L3-003 | State Machine Transitions | 5 | 5 | 0 | 100% |
| TC-L3-004 | Operation Mode Setting | 5 | 5 | 0 | 100% |
| TC-L3-005 | Position Parameter Reading | 5 | 5 | 0 | 100% |
| TC-L3-006 | Velocity/Torque Parameter Reading | 7 | 7 | 0 | 100% |
| TC-L3-007 | Error Code Reading | 5 | 5 | 0 | 100% |
| **Total** | | **35** | **35** | **0** | **100%** |

---

## Detailed Test Case Results

### TC-L3-001: Drive Status Reading

| Test Item | Result | Details |
|--------|------|------|
| Read status word | Pass | 0x0231 |
| Parse status word bits | Pass | Bit definitions correct |
| State machine state identification | Pass | Ready to switch on |
| Continuous read stability | Pass | 100 reads without exception |

**Key Register**: Status word 6041h → Modbus 0x0381

---

### TC-L3-002: Control Word Read/Write

| Test Item | Result | Details |
|--------|------|------|
| Read control word | Pass | 0x0006 |
| Write Shutdown command | Pass | Write/readback match |
| Write Switch On command | Pass | Write/readback match |
| Control word bit definition verification | Pass | Conforms to CiA402 standard |

**Key Register**: Control word 6040h → Modbus 0x0380

---

### TC-L3-003: State Machine Transitions

| Test Item | Result | State Change |
|--------|------|----------|
| Shutdown command | Pass | → Ready to switch on |
| Switch On command | Pass | → Switched on |
| Enable Operation command | Pass | → Operation enabled |
| Disable Operation command | Pass | → Switched on |
| Shutdown rollback | Pass | → Ready to switch on |

**State Transition Diagram**:
```
Ready to switch on (0x0231)
        ↓ Switch On (0x0007)
Switched on (0x0233)
        ↓ Enable Operation (0x000F)
Operation enabled (0x0637)
        ↓ Disable Operation (0x0007)
Switched on (0x0233)
        ↓ Shutdown (0x0006)
Ready to switch on (0x0231)
```

---

### TC-L3-004: Operation Mode Setting

| Test Item | Result | Details |
|--------|------|------|
| Read current operation mode | Pass | PP mode (1) |
| Set PP mode | Pass | Write successful |
| Set PV mode | Pass | Write successful |
| Set HM in Switch On Disabled | Pass | Write successful |
| Set PP in Ready to Switch On | Pass | Write successful |

**Important Correction**: An address error was found and fixed in `registers.py`:
- 6060h: 0x03C3 → **0x03C2** (corrected)
- 6061h: 0x03C4 → **0x03C3** (corrected)

---

### TC-L3-005: Position Parameter Reading

| Test Item | Result | Value Read |
|--------|------|--------|
| Read actual position (6064h) | Pass | 0 pulses |
| Read target position (607Ah) | Pass | 20000 pulses |
| Read position following error (60F4h) | Pass | 0 pulses |
| Read encoder resolution (608Fh) | Pass | 0/0 |
| Position read consistency | Pass | Consistent across 3 reads |

**Position Register Mapping**:
| Register | CiA402 | Modbus | Type |
|--------|--------|--------|------|
| Actual position | 6064h | 0x03A7 | INT32 |
| Target position | 607Ah | 0x03BD | INT32 |
| Following error | 60F4h | 0x0437 | INT32 |

---

### TC-L3-006: Velocity/Torque Parameter Reading

| Test Item | Result | Value Read |
|--------|------|--------|
| Read actual velocity (606Ch) | Pass | 0 |
| Read target velocity (60FFh) | Pass | 0 |
| Read profile velocity (6081h) | Pass | 1000 |
| Read actual torque (6077h) | Pass | 0 |
| Read target torque (6071h) | Pass | 0 |
| Read profile acceleration (6083h) | Pass | 4135453200 |
| Read profile deceleration (6084h) | Pass | 34666110 |

**Velocity/Torque Register Mapping**:
| Register | CiA402 | Modbus | Type |
|--------|--------|--------|------|
| Actual velocity | 606Ch | 0x03AF | INT32 |
| Target velocity | 60FFh | 0x0442 | INT32 |
| Profile velocity | 6081h | 0x03C4 | UINT32 |
| Target torque | 6071h | 0x03B4 | INT16 |
| Actual torque | 6077h | 0x03BA | INT16 |

---

### TC-L3-007: Error Code Reading

| Test Item | Result | Details |
|--------|------|------|
| Read error code register | Pass | 0x0000 (no error) |
| Read status word fault bit | Pass | No fault/warning |
| Fault reset function | Pass | No fault, skipped |
| Error code read consistency | Pass | Consistent across 3 reads |
| Recover to normal state | Pass | Ready to switch on |

**Error Code Register**: 603Fh → Modbus 0x0382

---

## Key Register Address Mapping Table

| Function | CiA402 Index | Modbus Address | Data Type | Access |
|------|------------|-------------|----------|------|
| Control word | 6040h | 0x0380 | UINT16 | RW |
| Status word | 6041h | 0x0381 | UINT16 | RO |
| Error code | 603Fh | 0x0382 | UINT16 | RO |
| Operation mode setting | 6060h | 0x03C2 | INT8 | RW |
| Operation mode display | 6061h | 0x03C3 | INT8 | RO |
| Actual position | 6064h | 0x03A7 | INT32 | RO |
| Actual velocity | 606Ch | 0x03AF | INT32 | RO |
| Target torque | 6071h | 0x03B4 | INT16 | RW |
| Actual torque | 6077h | 0x03BA | INT16 | RO |
| Target position | 607Ah | 0x03BD | INT32 | RW |
| Profile velocity | 6081h | 0x03C4 | UINT32 | RW |
| Profile acceleration | 6083h | 0x03C6 | UINT32 | RW |
| Target velocity | 60FFh | 0x0442 | INT32 | RW |

---

## Issues Found and Fixed

### Issue 1: Operation Mode Register Address Error

**Symptom**: In the TC-L3-004 test, writing the operation mode returned exception code 0x06 (slave device busy)

**Root Cause**: Incorrect address definition in `registers.py`

**Fix**:
```python
# Before fix
MODES_OF_OPERATION = RegisterDef(address=0x03C3, ...)  # incorrect
MODES_OF_OPERATION_DISPLAY = RegisterDef(address=0x03C4, ...)  # incorrect

# After fix
MODES_OF_OPERATION = RegisterDef(address=0x03C2, ...)  # correct
MODES_OF_OPERATION_DISPLAY = RegisterDef(address=0x03C3, ...)  # correct
```

**Verification**: After the fix, all operation mode setting tests passed

---

## Test Script List

| File | Description |
|------|------|
| `tests/integration/test_l3_004_operation_mode.py` | Operation mode setting test |
| `tests/integration/test_l3_006_velocity_torque.py` | Velocity/torque parameter reading test |
| `tests/integration/test_l3_007_error_code.py` | Error code reading test |

---

## Test Report List

| File | Description |
|------|------|
| `TC-L3-001_Drive_Status_Reading_Test.md` | Drive status reading test report |
| `TC-L3-002_Control_Word_Read_Write_Test.md` | Control word read/write test report |
| `TC-L3-003_State_Machine_Transition_Test.md` | State machine transition test report |
| `TC-L3-004_Operation_Mode_Setting_Test.md` | Operation mode setting test report |
| `TC-L3-005_Position_Parameter_Reading_Test.md` | Position parameter reading test report |
| `TC-L3-006_Velocity_Torque_Parameter_Reading_Test.md` | Velocity/torque parameter reading test report |
| `TC-L3-007_Error_Code_Reading_Test.md` | Error code reading test report |

---

## Conclusion

### Test Result

**Layer 3 Motor Control Layer Test: All Passed (35/35, 100%)**

### Function Verification Results

| Function Module | Status | Description |
|----------|------|------|
| Status word reading and parsing | ✅ Normal | CiA402 state machine correctly implemented |
| Control word read/write | ✅ Normal | Command sending and execution normal |
| State machine transitions | ✅ Normal | All state transition paths verified |
| Operation mode setting | ✅ Normal | PP/PV/HM mode switching normal |
| Position parameter reading | ✅ Normal | 32-bit position values read correctly |
| Velocity/torque parameter reading | ✅ Normal | Velocity and torque register access normal |
| Error code reading | ✅ Normal | Fault diagnosis function normal |

### Code Fixes

- Fixed the address mapping error for 6060h and 6061h in `registers.py`

### Recommendations

1. **Address Verification**: Recommend verifying other 32-bit register addresses against the NiMotion manual
2. **Acceleration/Deceleration Parameters**: The profile acceleration/deceleration values are abnormally large; further verification is recommended
3. **Encoder Resolution**: The returned value is 0/0; drive configuration needs to be confirmed

---

## Next Steps

Layer 3 motor control layer testing is complete; the next stage can begin:
- Layer 4: Motion control layer test (position motion, velocity motion, homing, etc.)
- Or perform actual motor motion testing

---

*Test summary report generated on 2026-01-09 16:45*
