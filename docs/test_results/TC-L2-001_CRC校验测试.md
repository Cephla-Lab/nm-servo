# Test Report: TC-L2-001 CRC-16 Checksum

## Test Information

| Item | Content |
|------|------|
| Test Case ID | TC-L2-001 |
| Test Name | CRC-16 Checksum |
| Test Layer | Layer 2 - Modbus RTU Protocol Layer |
| Test Date | 2026-01-09 |
| Test Device | /dev/ttyUSB0 (FT232R USB UART) |
| Baud Rate | 115200 |

---

## Test Objective

Verify the CRC-16 checksum functionality of the Modbus RTU protocol, including:
- CRC calculation correctness
- CRC verification functionality
- Known-vector validation

---

## Test Execution Results

### Test 1: CRC Calculation Correctness

| Item | Content |
|------|------|
| **Test Data** | `03 03 03 81 00 01` (read Z-axis status word request) |
| **Expected CRC** | `D5 84` |
| **Calculated CRC** | `D5 84` |
| **Test Status** | **Pass** |

```python
from servo_service.modbus import ModbusRTU

data = bytes([0x03, 0x03, 0x03, 0x81, 0x00, 0x01])
crc = ModbusRTU.calculate_crc(data)
# Result: 0x84D5
# Low byte first: D5 84
```

---

### Test 2: CRC Verification Functionality

| Item | Content |
|------|------|
| **Test Data** | `03 03 02 12 60 CD 0C` (Z-axis status word response) |
| **Verification Result** | CRC check passed |
| **Test Status** | **Pass** |

```python
frame = bytes([0x03, 0x03, 0x02, 0x12, 0x60, 0xCD, 0x0C])
is_valid = ModbusRTU.verify_crc(frame)
# Result: True
```

---

### Test 3: Known-Vector Validation

| Item | Content |
|------|------|
| **Test Objective** | Validate the algorithm using multiple known-correct CRC vectors |
| **Test Status** | **Pass** |

| Data (HEX) | Expected CRC | Calculated CRC | Result |
|------------|----------|----------|------|
| 01 03 03 81 00 01 | D4 66 | D4 66 | Pass |
| 02 03 03 81 00 01 | D4 55 | D4 55 | Pass |
| 03 03 03 81 00 01 | D5 84 | D5 84 | Pass |
| 03 03 03 A7 00 02 | 74 4E | 74 4E | Pass |

---

## Test Results Summary

| No. | Test Item | Result | Notes |
|------|--------|------|------|
| 1 | CRC Calculation | **Pass** | Correct result |
| 2 | CRC Verification | **Pass** | Verification passed |
| 3 | Known Vectors | **Pass** | All 4 vectors correct |

**Total: 3 tests, all passed**

---

## CRC-16 Algorithm Notes

### Modbus CRC-16 Characteristics

- Polynomial: 0xA001 (reversed 0x8005)
- Initial value: 0xFFFF
- Result handling: low byte first, high byte last

### Calculation Example

```python
def calculate_crc(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc
```

---

## Conclusion

**Test Result: Pass (3/3)**

The CRC-16 checksum functionality works correctly:

1. **Calculation correctness**: The CRC calculation result matches the expected value exactly
2. **Verification functionality**: Correctly verifies the CRC of received frames
3. **Algorithm standard**: Conforms to the Modbus RTU standard CRC-16 specification

---

*End of test report*
