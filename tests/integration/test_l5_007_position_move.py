#!/usr/bin/env python3
"""
TC-L5-007: Position Move Test

Test the position move functionality of the motion control panel:
- Target position input
- Move speed setting
- Absolute position move
- Relative position move
- Quick positioning buttons
"""

import sys
import time

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QDoubleSpinBox, QPushButton

# Add project path
sys.path.insert(0, "/home/hds/codes/ServoMotorCreate/CreateServoMotor")

from app.widgets.motion_panel import MotionPanel
from servo_service import AxisName, ServoService


def find_widget_by_text(parent, widget_type, text):
    """Find a widget containing the specified text"""
    for widget in parent.findChildren(widget_type):
        if hasattr(widget, "text") and text in widget.text():
            return widget
    return None


def run_test():
    """Run the test"""
    app = QApplication(sys.argv)

    print("=" * 60)
    print("TC-L5-007: Position Move Test")
    print("=" * 60)

    test_results = []

    # Create service and panel
    service = ServoService()
    panel = MotionPanel(service)
    panel.show()

    # Process events
    QApplication.processEvents()
    time.sleep(0.5)

    # ==================== Test 1: Check position control components ====================
    print("\n[Test 1] Checking position control components...")

    # Find target position input box
    target_pos_spin = panel._target_pos_spin if hasattr(panel, '_target_pos_spin') else None
    # Find move speed input box
    pos_speed_spin = panel._pos_speed_spin if hasattr(panel, '_pos_speed_spin') else None
    # Find absolute move button
    move_abs_btn = panel._move_abs_btn if hasattr(panel, '_move_abs_btn') else None
    # Find relative move button
    move_rel_btn = panel._move_rel_btn if hasattr(panel, '_move_rel_btn') else None

    components = {
        "Target position input": target_pos_spin,
        "Move speed input": pos_speed_spin,
        "Absolute move button": move_abs_btn,
        "Relative move button": move_rel_btn,
    }

    all_found = True
    for name, widget in components.items():
        if widget:
            print(f"  ✓ {name}: present")
        else:
            print(f"  ✗ {name}: missing")
            all_found = False

    test_results.append(("Check position control components", all_found))

    # ==================== Test 2: Connect device and enable ====================
    print("\n[Test 2] Connecting device and enabling...")

    try:
        service.connect(port="/dev/ttyUSB0", baudrate=115200)
        service.current_axis = AxisName.Z3
        time.sleep(0.3)

        # Enable motor
        service.enable()
        time.sleep(0.5)

        status = service.get_axis_status()
        if status.is_enabled:
            print(f"  ✓ Motor enabled")
            test_results.append(("Connect and enable", True))
        else:
            print(f"  ✗ Motor not enabled")
            test_results.append(("Connect and enable", False))
    except Exception as e:
        print(f"  ✗ Connection failed: {e}")
        test_results.append(("Connect and enable", False))
        service = None

    # ==================== Test 3: Set target position ====================
    print("\n[Test 3] Setting target position...")

    if target_pos_spin:
        initial_pos = target_pos_spin.value()
        print(f"  Initial position: {initial_pos} mm")

        # Set new position
        target_pos_spin.setValue(10.0)
        QApplication.processEvents()

        new_pos = target_pos_spin.value()
        print(f"  Set position: 10.0 mm")
        print(f"  Actual position: {new_pos} mm")

        # Check range
        print(f"  Position range: {target_pos_spin.minimum()} - {target_pos_spin.maximum()} mm")

        test_results.append(("Set target position", abs(new_pos - 10.0) < 0.001))
    else:
        test_results.append(("Set target position", False))

    # ==================== Test 4: Set move speed ====================
    print("\n[Test 4] Setting move speed...")

    if pos_speed_spin:
        initial_speed = pos_speed_spin.value()
        print(f"  Initial speed: {initial_speed} mm/s")

        # Set new speed
        pos_speed_spin.setValue(50.0)
        QApplication.processEvents()

        new_speed = pos_speed_spin.value()
        print(f"  Set speed: 50.0 mm/s")
        print(f"  Actual speed: {new_speed} mm/s")

        # Check range
        print(f"  Speed range: {pos_speed_spin.minimum()} - {pos_speed_spin.maximum()} mm/s")

        test_results.append(("Set move speed", abs(new_speed - 50.0) < 0.001))
    else:
        test_results.append(("Set move speed", False))

    # ==================== Test 5: Absolute position move ====================
    print("\n[Test 5] Absolute position move...")

    if service and service.is_connected and move_abs_btn:
        try:
            # Get current position
            initial_position = service.get_position()
            print(f"  Initial position: {initial_position:.3f} mm")

            # Set target position (+5mm relative to current position)
            target = initial_position + 5.0
            if target > 95:  # Keep within safe range
                target = initial_position - 5.0

            target_pos_spin.setValue(target)
            pos_speed_spin.setValue(50.0)
            print(f"  Target position: {target:.3f} mm")
            print(f"  Move speed: 50.0 mm/s")

            QApplication.processEvents()

            # Click absolute move button
            QTest.mouseClick(move_abs_btn, Qt.LeftButton)
            print(f"  Clicking absolute move button")

            # Wait for motion to complete (keep processing events)
            for i in range(60):  # Wait at most 6 seconds
                time.sleep(0.1)
                QApplication.processEvents()
                # Check whether target is reached
                current = service.get_position()
                if abs(current - target) < 0.1:
                    print(f"  At {i*0.1:.1f} s: target reached")
                    break

            # Get new position
            new_position = service.get_position()
            position_error = abs(new_position - target)
            print(f"  New position: {new_position:.3f} mm")
            print(f"  Position error: {position_error:.3f} mm")

            # Position error should be less than 0.1mm
            if position_error < 0.1:
                print(f"  ✓ Absolute move succeeded")
                test_results.append(("Absolute position move", True))
            else:
                print(f"  ✗ Position error too large")
                test_results.append(("Absolute position move", False))
        except Exception as e:
            print(f"  ✗ Absolute move failed: {e}")
            test_results.append(("Absolute position move", False))
    else:
        print("  Skipped (not connected or components missing)")
        test_results.append(("Absolute position move", False))

    # ==================== Test 6: Relative position move ====================
    print("\n[Test 6] Relative position move...")

    if service and service.is_connected and move_rel_btn:
        try:
            # Get current position
            initial_position = service.get_position()
            print(f"  Initial position: {initial_position:.3f} mm")

            # Set relative move distance
            rel_distance = -3.0  # Move 3mm in negative direction
            if initial_position < 5:  # If near lower limit, switch to positive direction
                rel_distance = 3.0

            target_pos_spin.setValue(rel_distance)
            pos_speed_spin.setValue(50.0)
            print(f"  Relative distance: {rel_distance:.3f} mm")
            print(f"  Move speed: 50.0 mm/s")

            expected_position = initial_position + rel_distance
            print(f"  Expected position: {expected_position:.3f} mm")

            QApplication.processEvents()

            # Click relative move button
            QTest.mouseClick(move_rel_btn, Qt.LeftButton)
            print(f"  Clicking relative move button")

            # Wait for motion to complete (keep processing events)
            for i in range(40):  # Wait at most 4 seconds
                time.sleep(0.1)
                QApplication.processEvents()
                # Check whether target is reached
                current = service.get_position()
                if abs(current - expected_position) < 0.1:
                    print(f"  At {i*0.1:.1f} s: target reached")
                    break

            # Get new position
            new_position = service.get_position()
            position_error = abs(new_position - expected_position)
            print(f"  New position: {new_position:.3f} mm")
            print(f"  Position error: {position_error:.3f} mm")

            # Position error should be less than 0.1mm
            if position_error < 0.1:
                print(f"  ✓ Relative move succeeded")
                test_results.append(("Relative position move", True))
            else:
                print(f"  ✗ Position error too large")
                test_results.append(("Relative position move", False))
        except Exception as e:
            print(f"  ✗ Relative move failed: {e}")
            test_results.append(("Relative position move", False))
    else:
        print("  Skipped (not connected or components missing)")
        test_results.append(("Relative position move", False))

    # ==================== Test 7: Quick positioning buttons ====================
    print("\n[Test 7] Quick positioning buttons...")

    # Find quick positioning buttons
    preset_btns = {}
    for btn in panel.findChildren(QPushButton):
        if btn.text() == "Min":
            preset_btns["Min"] = btn
        elif btn.text() == "Mid":
            preset_btns["Mid"] = btn
        elif btn.text() == "Max":
            preset_btns["Max"] = btn

    if len(preset_btns) == 3:
        print(f"  ✓ Quick positioning buttons present: {list(preset_btns.keys())}")
        test_results.append(("Quick positioning buttons", True))
    else:
        print(f"  ✗ Quick positioning buttons incomplete: {list(preset_btns.keys())}")
        test_results.append(("Quick positioning buttons", False))

    # ==================== Test 8: Midpoint positioning test ====================
    print("\n[Test 8] Midpoint positioning test...")

    if service and service.is_connected and "Mid" in preset_btns:
        try:
            # Get axis configuration
            config = service.get_axis_config()
            mid_position = (config.stroke_min + config.stroke_max) / 2
            print(f"  Stroke range: {config.stroke_min} - {config.stroke_max} mm")
            print(f"  Midpoint position: {mid_position:.3f} mm")

            # Get current position
            initial_position = service.get_position()
            print(f"  Current position: {initial_position:.3f} mm")

            # Click midpoint button
            QTest.mouseClick(preset_btns["Mid"], Qt.LeftButton)
            print(f"  Clicking midpoint button")

            # Wait for motion to complete (keep processing events)
            for i in range(100):  # Wait at most 10 seconds (midpoint is farther away)
                time.sleep(0.1)
                QApplication.processEvents()
                # Check whether target is reached
                current = service.get_position()
                if abs(current - mid_position) < 0.5:
                    print(f"  At {i*0.1:.1f} s: target reached")
                    break
                if i % 10 == 0 and i > 0:
                    print(f"  At {i*0.1:.1f} s: current position {current:.3f} mm")

            # Get new position
            new_position = service.get_position()
            position_error = abs(new_position - mid_position)
            print(f"  New position: {new_position:.3f} mm")
            print(f"  Position error: {position_error:.3f} mm")

            # Position error should be less than 0.5mm
            if position_error < 0.5:
                print(f"  ✓ Midpoint positioning succeeded")
                test_results.append(("Midpoint positioning test", True))
            else:
                print(f"  ✗ Position error too large")
                test_results.append(("Midpoint positioning test", False))
        except Exception as e:
            print(f"  ✗ Midpoint positioning failed: {e}")
            test_results.append(("Midpoint positioning test", False))
    else:
        print("  Skipped (not connected or button missing)")
        test_results.append(("Midpoint positioning test", False))

    # ==================== Cleanup ====================
    print("\n[Cleanup] Disabling motor...")

    if service and service.is_connected:
        try:
            service.disable()
            time.sleep(0.3)
            service.disconnect()
            print("  Disabled and disconnected")
        except Exception as e:
            print(f"  Cleanup failed: {e}")

    panel.close()

    # ==================== Test summary ====================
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

    report = f"""# Test Report: TC-L5-007 Position Move Test

## Test Information

| Item | Content |
|------|------|
| Test Case ID | TC-L5-007 |
| Test Name | Position Move Test |
| Test Level | Layer 5 - Application Layer (GUI) |
| Test Date | 2026-01-12 |
| Test Environment | PyQt5 GUI application |
| Test Device | /dev/ttyUSB0 (FT232R USB UART) |

---

## Test Purpose

Verify the position move functionality of the motion control panel:
- Target position input
- Move speed setting
- Absolute position move
- Relative position move
- Quick positioning buttons

---

## Test Results Summary

| No. | Test Item | Result | Notes |
|------|--------|------|------|
"""

    for i, (name, result) in enumerate(results, 1):
        status = "**PASS**" if result else "**FAIL**"
        report += f"| {i} | {name} | {status} | |\n"

    report += f"""
**Total: {passed}/{total} passed, pass rate {passed*100//total}%**

---

## Conclusion

**Test Result: {"PASS" if passed == total else "PARTIAL PASS"}**

TC-L5-007 Position Move Test {"all passed" if passed == total else f"passed {passed}/{total}"}.

---

*Test report generated on 2026-01-12*
"""

    # Save report
    report_path = "/home/hds/codes/ServoMotorCreate/CreateServoMotor/docs/test_results/TC-L5-007_Position_Move_Test.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)

    print(f"\nTest report saved to: {report_path}")
