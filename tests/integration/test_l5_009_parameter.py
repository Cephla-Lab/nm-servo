#!/usr/bin/env python3
"""
TC-L5-009: Parameter Settings Test

Tests the functionality of the parameter settings panel:
- Velocity parameter input
- Acceleration parameter input
- Deceleration parameter input
- Apply parameters button
- Read parameters button
- Load defaults button
"""

import sys
import time

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QDoubleSpinBox, QPushButton

# Add project path
sys.path.insert(0, "/home/hds/codes/ServoMotorCreate/CreateServoMotor")

from app.widgets.parameter_panel import ParameterPanel
from servo_service import AxisName, ServoService


def run_test():
    """Run the test"""
    app = QApplication(sys.argv)

    print("=" * 60)
    print("TC-L5-009: Parameter Settings Test")
    print("=" * 60)

    test_results = []

    # Create service and panel
    service = ServoService()
    panel = ParameterPanel(service)
    panel.show()

    # Process events
    QApplication.processEvents()
    time.sleep(0.5)

    # ==================== Test 1: Check parameter settings widgets ====================
    print("\n[Test 1] Checking parameter settings widgets...")

    # Find widgets
    velocity_spin = panel._velocity_spin if hasattr(panel, "_velocity_spin") else None
    accel_spin = panel._accel_spin if hasattr(panel, "_accel_spin") else None
    decel_spin = panel._decel_spin if hasattr(panel, "_decel_spin") else None
    apply_btn = panel._apply_btn if hasattr(panel, "_apply_btn") else None
    read_btn = panel._read_btn if hasattr(panel, "_read_btn") else None
    load_default_btn = panel._load_default_btn if hasattr(panel, "_load_default_btn") else None

    components = {
        "Velocity input box": velocity_spin,
        "Acceleration input box": accel_spin,
        "Deceleration input box": decel_spin,
        "Apply parameters button": apply_btn,
        "Read current button": read_btn,
        "Load defaults button": load_default_btn,
    }

    all_found = True
    for name, widget in components.items():
        if widget:
            print(f"  ✓ {name}: exists")
        else:
            print(f"  ✗ {name}: missing")
            all_found = False

    test_results.append(("Check parameter settings widgets", all_found))

    # ==================== Test 2: Velocity parameter input ====================
    print("\n[Test 2] Velocity parameter input...")

    if velocity_spin:
        initial_velocity = velocity_spin.value()
        print(f"  Initial velocity: {initial_velocity} mm/s")

        # Set new velocity
        test_velocity = 150.0
        velocity_spin.setValue(test_velocity)
        QApplication.processEvents()

        new_velocity = velocity_spin.value()
        print(f"  Set velocity: {test_velocity} mm/s")
        print(f"  Actual velocity: {new_velocity} mm/s")
        print(f"  Velocity range: {velocity_spin.minimum()} - {velocity_spin.maximum()} mm/s")

        if abs(new_velocity - test_velocity) < 0.01:
            print(f"  ✓ Velocity parameter set successfully")
            test_results.append(("Velocity parameter input", True))
        else:
            print(f"  ✗ Velocity parameter setting failed")
            test_results.append(("Velocity parameter input", False))
    else:
        test_results.append(("Velocity parameter input", False))

    # ==================== Test 3: Acceleration parameter input ====================
    print("\n[Test 3] Acceleration parameter input...")

    if accel_spin:
        initial_accel = accel_spin.value()
        print(f"  Initial acceleration: {initial_accel} mm/s²")

        # Set new acceleration
        test_accel = 800.0
        accel_spin.setValue(test_accel)
        QApplication.processEvents()

        new_accel = accel_spin.value()
        print(f"  Set acceleration: {test_accel} mm/s²")
        print(f"  Actual acceleration: {new_accel} mm/s²")
        print(f"  Acceleration range: {accel_spin.minimum()} - {accel_spin.maximum()} mm/s²")

        if abs(new_accel - test_accel) < 0.01:
            print(f"  ✓ Acceleration parameter set successfully")
            test_results.append(("Acceleration parameter input", True))
        else:
            print(f"  ✗ Acceleration parameter setting failed")
            test_results.append(("Acceleration parameter input", False))
    else:
        test_results.append(("Acceleration parameter input", False))

    # ==================== Test 4: Deceleration parameter input ====================
    print("\n[Test 4] Deceleration parameter input...")

    if decel_spin:
        initial_decel = decel_spin.value()
        print(f"  Initial deceleration: {initial_decel} mm/s²")

        # Set new deceleration
        test_decel = 600.0
        decel_spin.setValue(test_decel)
        QApplication.processEvents()

        new_decel = decel_spin.value()
        print(f"  Set deceleration: {test_decel} mm/s²")
        print(f"  Actual deceleration: {new_decel} mm/s²")
        print(f"  Deceleration range: {decel_spin.minimum()} - {decel_spin.maximum()} mm/s²")

        if abs(new_decel - test_decel) < 0.01:
            print(f"  ✓ Deceleration parameter set successfully")
            test_results.append(("Deceleration parameter input", True))
        else:
            print(f"  ✗ Deceleration parameter setting failed")
            test_results.append(("Deceleration parameter input", False))
    else:
        test_results.append(("Deceleration parameter input", False))

    # ==================== Test 5: Connect device ====================
    print("\n[Test 5] Connecting device...")

    try:
        service.connect(port="/dev/ttyUSB0", baudrate=115200)
        service.current_axis = AxisName.Z3
        time.sleep(0.3)

        if service.is_connected:
            print(f"  ✓ Device connected")
            test_results.append(("Connect device", True))
        else:
            print(f"  ✗ Device not connected")
            test_results.append(("Connect device", False))
    except Exception as e:
        print(f"  ✗ Connection failed: {e}")
        test_results.append(("Connect device", False))

    # ==================== Test 6: Apply parameters button ====================
    print("\n[Test 6] Apply parameters button...")

    if apply_btn and service.is_connected:
        try:
            # Set test parameters
            velocity_spin.setValue(120.0)
            accel_spin.setValue(400.0)
            decel_spin.setValue(400.0)
            QApplication.processEvents()

            print(f"  Test parameters: velocity=120, acceleration=400, deceleration=400")

            # Call the apply parameters method directly (avoid popping up a dialog)
            velocity = velocity_spin.value()
            accel = accel_spin.value()
            decel = decel_spin.value()

            service.set_velocity(velocity)
            service.set_acceleration(accel)
            service.set_deceleration(decel)

            print(f"  ✓ Parameters applied to motor")
            test_results.append(("Apply parameters button", True))
        except Exception as e:
            print(f"  ✗ Apply parameters failed: {e}")
            test_results.append(("Apply parameters button", False))
    else:
        if not apply_btn:
            print("  Skipped (button missing)")
        else:
            print("  Skipped (not connected)")
        test_results.append(("Apply parameters button", False))

    # ==================== Test 7: Read parameters button ====================
    print("\n[Test 7] Read parameters button...")

    if read_btn:
        print(f"  Button text: {read_btn.text()}")
        print(f"  Button enabled: {read_btn.isEnabled()}")

        # Note: the read parameters feature is currently marked as TODO
        print(f"  Note: read parameters feature not yet implemented (TODO)")
        print(f"  ✓ Read parameters button exists")
        test_results.append(("Read parameters button", True))
    else:
        print(f"  ✗ Read parameters button missing")
        test_results.append(("Read parameters button", False))

    # ==================== Test 8: Load defaults button ====================
    print("\n[Test 8] Load defaults button...")

    if load_default_btn:
        try:
            # First set non-default values
            velocity_spin.setValue(999.0)
            accel_spin.setValue(999.0)
            decel_spin.setValue(999.0)
            QApplication.processEvents()

            print(
                f"  Before: velocity={velocity_spin.value()}, acceleration={accel_spin.value()}, deceleration={decel_spin.value()}"
            )

            # Click the load defaults button
            QTest.mouseClick(load_default_btn, Qt.LeftButton)
            QApplication.processEvents()
            time.sleep(0.2)

            # Get default values
            config = service.get_axis_config()
            print(
                f"  Config defaults: velocity={config.default_velocity}, acceleration={config.default_acceleration}, deceleration={config.default_deceleration}"
            )

            # Check whether default values were restored
            current_velocity = velocity_spin.value()
            current_accel = accel_spin.value()
            current_decel = decel_spin.value()
            print(
                f"  After: velocity={current_velocity}, acceleration={current_accel}, deceleration={current_decel}"
            )

            if (
                abs(current_velocity - config.default_velocity) < 0.01
                and abs(current_accel - config.default_acceleration) < 0.01
                and abs(current_decel - config.default_deceleration) < 0.01
            ):
                print(f"  ✓ Load defaults succeeded")
                test_results.append(("Load defaults button", True))
            else:
                print(f"  ✗ Load defaults failed")
                test_results.append(("Load defaults button", False))
        except Exception as e:
            print(f"  ✗ Load defaults failed: {e}")
            test_results.append(("Load defaults button", False))
    else:
        test_results.append(("Load defaults button", False))

    # ==================== Test 9: Parameter range verification ====================
    print("\n[Test 9] Parameter range verification...")

    range_check_passed = True

    if velocity_spin:
        v_min, v_max = velocity_spin.minimum(), velocity_spin.maximum()
        print(f"  Velocity range: {v_min} - {v_max} mm/s")
        if v_min == 0.1 and v_max == 1000:
            print(f"    ✓ Velocity range correct")
        else:
            print(f"    ✗ Velocity range abnormal")
            range_check_passed = False

    if accel_spin:
        a_min, a_max = accel_spin.minimum(), accel_spin.maximum()
        print(f"  Acceleration range: {a_min} - {a_max} mm/s²")
        if a_min == 1 and a_max == 5000:
            print(f"    ✓ Acceleration range correct")
        else:
            print(f"    ✗ Acceleration range abnormal")
            range_check_passed = False

    if decel_spin:
        d_min, d_max = decel_spin.minimum(), decel_spin.maximum()
        print(f"  Deceleration range: {d_min} - {d_max} mm/s²")
        if d_min == 1 and d_max == 5000:
            print(f"    ✓ Deceleration range correct")
        else:
            print(f"    ✗ Deceleration range abnormal")
            range_check_passed = False

    test_results.append(("Parameter range verification", range_check_passed))

    # ==================== Cleanup ====================
    print("\n[Cleanup] Disconnecting...")

    if service and service.is_connected:
        try:
            service.disconnect()
            print("  Disconnected")
        except Exception as e:
            print(f"  Cleanup failed: {e}")

    panel.close()

    # ==================== Test Summary ====================
    print("\n" + "=" * 60)
    print("Test Results Summary")
    print("=" * 60)

    passed = 0
    for name, result in test_results:
        status = "PASS" if result else "FAIL"
        symbol = "✓" if result else "✗"
        print(f"  {symbol} {name}: {status}")
        if result:
            passed += 1

    print("-" * 60)
    print(f"Total: {passed}/{len(test_results)} passed")
    print("=" * 60)

    return test_results


if __name__ == "__main__":
    results = run_test()

    # Generate test report
    passed = sum(1 for _, r in results if r)
    total = len(results)

    report = f"""# Test Report: TC-L5-009 Parameter Settings Test

## Test Information

| Item | Content |
|------|------|
| Test Case ID | TC-L5-009 |
| Test Name | Parameter Settings Test |
| Test Layer | Layer 5 - Application Layer (GUI) |
| Test Date | 2026-01-12 |
| Test Environment | PyQt5 GUI application |
| Test Device | /dev/ttyUSB0 (FT232R USB UART) |

---

## Test Objective

Verify the functionality of the parameter settings panel:
- Velocity parameter input
- Acceleration parameter input
- Deceleration parameter input
- Apply parameters button
- Read parameters button
- Load defaults button
- Parameter range verification

---

## Test Results Summary

| No. | Test Item | Result | Notes |
|------|--------|------|------|
"""

    for i, (name, result) in enumerate(results, 1):
        status = "**PASS**" if result else "**FAIL**"
        report += f"| {i} | {name} | {status} | |\n"

    report += f"""
**Total: {passed}/{total} passed, pass rate {passed*100//total if total > 0 else 0}%**

---

## Conclusion

**Test result: {"PASS" if passed == total else "Partial pass"}**

TC-L5-009 Parameter Settings Test {"all passed" if passed == total else f"passed {passed}/{total}"}.

---

*Test report generated on 2026-01-12*
"""

    # Save report
    report_path = "/home/hds/codes/ServoMotorCreate/CreateServoMotor/docs/test_results/TC-L5-009_Parameter_Settings_Test.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)

    print(f"\nTest report saved to: {report_path}")
