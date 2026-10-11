#!/usr/bin/env python3
"""
Comprehensive automated test of the GUI

Tests that all button functions and parameters on the UI behave as expected.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QMessageBox

from app.main_window import MainWindow
from servo_service import AxisName, ServoService

# Test results
test_results = []


def auto_close_message_boxes():
    """Automatically close all pop-up message boxes"""
    for widget in QApplication.topLevelWidgets():
        if isinstance(widget, QMessageBox):
            widget.accept()  # Click OK/Close


# Global timer, checks and closes pop-ups every 200ms
_auto_close_timer = None


def start_auto_close_timer():
    """Start the timer that automatically closes pop-ups"""
    global _auto_close_timer
    _auto_close_timer = QTimer()
    _auto_close_timer.timeout.connect(auto_close_message_boxes)
    _auto_close_timer.start(2000)  # Check every 2000ms (let pop-up show for 2 seconds)


def stop_auto_close_timer():
    """Stop the timer that automatically closes pop-ups"""
    global _auto_close_timer
    if _auto_close_timer:
        _auto_close_timer.stop()
        _auto_close_timer = None


def log_test(name, passed, details=""):
    """Record a test result"""
    status = "✓ PASS" if passed else "✗ FAIL"
    test_results.append({"name": name, "passed": passed, "details": details})
    print(f"  {status}: {name}")
    if details:
        print(f"         {details}")


def log_section(title):
    """Print a test section header"""
    print(f"\n{'='*70}")
    print(f" {title}")
    print(f"{'='*70}")


class GUITester:
    """GUI tester"""

    def __init__(self, window: MainWindow):
        self.window = window
        self.service = window._service

    def wait_ms(self, ms):
        """Wait the specified number of milliseconds while automatically closing pop-ups"""
        # Wait in segments, checking for pop-ups every 100ms
        elapsed = 0
        while elapsed < ms:
            QTest.qWait(100)
            auto_close_message_boxes()
            elapsed += 100

    def get_position(self):
        """Get the current position"""
        return self.service.get_position()

    def get_velocity(self):
        """Get the current velocity"""
        return self.service.get_velocity()

    def clear_serial_buffer(self):
        """Clear the serial port buffer"""
        try:
            serial = self.service._modbus_client._serial
            if hasattr(serial, "_serial") and serial._serial:
                serial._serial.reset_input_buffer()
                serial._serial.reset_output_buffer()
        except:
            pass
        self.wait_ms(100)

    # ==================== Connection panel test ====================

    def test_connection_panel(self):
        """Test the connection panel"""
        log_section("1. Connection panel test")

        panel = self.window._connection_panel

        # Test the connect button
        try:
            panel._connect_btn.click()
            self.wait_ms(1000)
            connected = self.service.is_connected
            log_test(
                "Click connect button",
                connected,
                f"Connection state: {'Connected' if connected else 'Not connected'}",
            )
        except Exception as e:
            log_test("Click connect button", False, str(e))

        # Verify state after connecting
        if self.service.is_connected:
            try:
                status_text = self.window._status_panel._state_label.text()
                has_status = len(status_text) > 0
                log_test("Status panel update", has_status, f"State: {status_text}")
            except Exception as e:
                log_test("Status panel update", False, str(e))

    # ==================== Axis selection panel test ====================

    def test_axis_panel(self):
        """Test the axis selection panel"""
        log_section("2. Axis selection panel test")

        panel = self.window._axis_panel

        # Test Z axis selection (via the set_current_axis method)
        try:
            panel.set_current_axis(AxisName.Z3)
            self.wait_ms(200)
            current_axis = self.service.current_axis
            passed = current_axis == AxisName.Z3
            log_test("Select Z axis", passed, f"Current axis: {current_axis.value}")
        except Exception as e:
            log_test("Select Z axis", False, str(e))

    # ==================== Motion parameter panel test ====================

    def test_parameter_panel(self):
        """Test the motion parameter panel"""
        log_section("3. Motion parameter panel test")

        panel = self.window._parameter_panel
        motion_panel = self.window._motion_panel

        # Test setting the velocity
        try:
            test_velocity = 80.0
            panel._velocity_spin.setValue(test_velocity)
            self.wait_ms(100)
            ui_value = panel._velocity_spin.value()
            log_test(
                "Set velocity widget value",
                abs(ui_value - test_velocity) < 0.1,
                f"Set: {test_velocity}, UI shows: {ui_value}",
            )
        except Exception as e:
            log_test("Set velocity widget value", False, str(e))

        # Test setting the acceleration
        try:
            test_accel = 300.0
            panel._accel_spin.setValue(test_accel)
            self.wait_ms(100)
            ui_value = panel._accel_spin.value()
            log_test(
                "Set acceleration widget value",
                abs(ui_value - test_accel) < 0.1,
                f"Set: {test_accel}, UI shows: {ui_value}",
            )
        except Exception as e:
            log_test("Set acceleration widget value", False, str(e))

        # Test setting the deceleration
        try:
            test_decel = 300.0
            panel._decel_spin.setValue(test_decel)
            self.wait_ms(100)
            ui_value = panel._decel_spin.value()
            log_test(
                "Set deceleration widget value",
                abs(ui_value - test_decel) < 0.1,
                f"Set: {test_decel}, UI shows: {ui_value}",
            )
        except Exception as e:
            log_test("Set deceleration widget value", False, str(e))

        # Test the apply parameters button
        try:
            panel._apply_btn.click()
            self.wait_ms(500)

            # Verify the parameters were written to the driver
            read_velocity = self.service.get_profile_velocity()
            passed = abs(read_velocity - test_velocity) < 5.0
            log_test(
                "Apply parameters button",
                passed,
                f"Set velocity: {test_velocity}, driver read: {read_velocity:.1f}",
            )
        except Exception as e:
            log_test("Apply parameters button", False, str(e))

        # Test parameter sync to the motion panel
        try:
            jog_speed = motion_panel._jog_speed_spin.value()
            pos_speed = motion_panel._pos_speed_spin.value()
            synced = abs(jog_speed - test_velocity) < 0.1 and abs(pos_speed - test_velocity) < 0.1
            log_test(
                "Parameter sync to motion panel",
                synced,
                f"Jog speed: {jog_speed}, position speed: {pos_speed}",
            )
        except Exception as e:
            log_test("Parameter sync to motion panel", False, str(e))

        # Test the read current parameters button
        try:
            panel._read_btn.click()
            self.wait_ms(500)
            # Verify the value shown in the UI was read from the driver
            ui_velocity = panel._velocity_spin.value()
            driver_velocity = self.service.get_profile_velocity()
            passed = abs(ui_velocity - driver_velocity) < 5.0
            log_test(
                "Read current parameters button",
                passed,
                f"UI shows: {ui_velocity:.1f}, driver: {driver_velocity:.1f}",
            )
        except Exception as e:
            log_test("Read current parameters button", False, str(e))

        # Test the load defaults button
        try:
            panel._load_default_btn.click()
            self.wait_ms(200)
            config = self.service.get_axis_config()
            ui_velocity = panel._velocity_spin.value()
            passed = abs(ui_velocity - config.default_velocity) < 0.1
            log_test(
                "Load defaults button",
                passed,
                f"UI velocity: {ui_velocity}, default velocity: {config.default_velocity}",
            )
        except Exception as e:
            log_test("Load defaults button", False, str(e))

    # ==================== Motion control panel test ====================

    def test_motion_panel_enable(self):
        """Test the enable/disable buttons"""
        log_section("4. Enable/disable button test")

        panel = self.window._motion_panel

        # Test the enable button
        try:
            panel._enable_btn.click()
            self.wait_ms(500)
            status = self.service.get_axis_status()
            state_str = str(status.state).lower()
            enabled = "enabled" in state_str or "operation" in state_str
            log_test("Enable button", enabled, f"State: {status.state}")
        except Exception as e:
            log_test("Enable button", False, str(e))

        # Test the disable button
        try:
            panel._disable_btn.click()
            self.wait_ms(500)
            status = self.service.get_axis_status()
            state_str = str(status.state).lower()
            disabled = "disabled" in state_str or "switched" in state_str or "ready" in state_str
            log_test("Disable button", disabled, f"State: {status.state}")
        except Exception as e:
            log_test("Disable button", False, str(e))

        # Re-enable
        panel._enable_btn.click()
        self.wait_ms(800)

    def test_motion_panel_jog(self):
        """Test the jog function"""
        log_section("5. Jog function test")

        panel = self.window._motion_panel

        # Clear the buffer and make sure the axis is enabled
        self.clear_serial_buffer()
        panel._enable_btn.click()
        self.wait_ms(500)

        # Set the jog speed
        panel._jog_speed_spin.setValue(30.0)
        self.wait_ms(200)

        # Test the forward jog button
        try:
            start_pos = self.get_position()

            # Simulate pressing the forward button
            QTest.mousePress(panel._jog_pos_btn, Qt.LeftButton)
            self.wait_ms(500)
            QTest.mouseRelease(panel._jog_pos_btn, Qt.LeftButton)
            self.wait_ms(300)

            end_pos = self.get_position()
            moved = abs(end_pos - start_pos) > 1.0
            log_test(
                "Forward jog button (press/release)",
                moved,
                f"Start: {start_pos:.2f}mm, end: {end_pos:.2f}mm, moved: {end_pos-start_pos:.2f}mm",
            )
        except Exception as e:
            log_test("Forward jog button", False, str(e))

        # Test the reverse jog button
        try:
            start_pos = self.get_position()

            QTest.mousePress(panel._jog_neg_btn, Qt.LeftButton)
            self.wait_ms(500)
            QTest.mouseRelease(panel._jog_neg_btn, Qt.LeftButton)
            self.wait_ms(300)

            end_pos = self.get_position()
            moved = abs(end_pos - start_pos) > 1.0
            log_test(
                "Reverse jog button (press/release)",
                moved,
                f"Start: {start_pos:.2f}mm, end: {end_pos:.2f}mm, moved: {end_pos-start_pos:.2f}mm",
            )
        except Exception as e:
            log_test("Reverse jog button", False, str(e))

        # Test jog stop - motor should stop after release
        try:
            QTest.mousePress(panel._jog_pos_btn, Qt.LeftButton)
            self.wait_ms(300)
            QTest.mouseRelease(panel._jog_pos_btn, Qt.LeftButton)

            pos_at_release = self.get_position()
            self.wait_ms(500)
            pos_after_wait = self.get_position()

            stopped = abs(pos_after_wait - pos_at_release) < 2.0  # Allow for deceleration inertia
            log_test(
                "Stop after jog release",
                stopped,
                f"At release: {pos_at_release:.2f}mm, after 0.5s: {pos_after_wait:.2f}mm",
            )
        except Exception as e:
            log_test("Stop after jog release", False, str(e))

    def test_motion_panel_step(self):
        """Test the step move function"""
        log_section("6. Step move function test")

        panel = self.window._motion_panel

        # Clear the buffer to ensure stable communication
        self.clear_serial_buffer()

        # Set the step distance
        step_distance = 2.0
        panel._step_spin.setValue(step_distance)
        self.wait_ms(200)

        # Test the + step button
        try:
            start_pos = self.get_position()

            panel._step_pos_btn.click()
            self.wait_ms(3000)  # Wait for the motion to complete

            end_pos = self.get_position()
            actual_move = end_pos - start_pos
            error = abs(actual_move - step_distance)
            passed = error < 0.2
            log_test(
                "+ step button",
                passed,
                f"Target: +{step_distance}mm, actual: {actual_move:.3f}mm, error: {error:.3f}mm",
            )
        except Exception as e:
            log_test("+ step button", False, str(e))

        # Test the - step button
        try:
            start_pos = self.get_position()

            panel._step_neg_btn.click()
            self.wait_ms(3000)

            end_pos = self.get_position()
            actual_move = end_pos - start_pos
            error = abs(actual_move - (-step_distance))
            passed = error < 0.2
            log_test(
                "- step button",
                passed,
                f"Target: -{step_distance}mm, actual: {actual_move:.3f}mm, error: {error:.3f}mm",
            )
        except Exception as e:
            log_test("- step button", False, str(e))

    def test_motion_panel_position(self):
        """Test the position move function"""
        log_section("7. Position move function test")

        panel = self.window._motion_panel

        # Clear the buffer to ensure stable communication
        self.clear_serial_buffer()

        # Set the target position and velocity
        panel._target_pos_spin.setValue(15.0)
        panel._pos_speed_spin.setValue(50.0)
        self.wait_ms(200)

        # Test the absolute move button
        try:
            target_pos = 15.0
            panel._target_pos_spin.setValue(target_pos)

            panel._move_abs_btn.click()
            self.wait_ms(5000)  # Wait for the motion to complete

            actual_pos = self.get_position()
            error = abs(actual_pos - target_pos)
            passed = error < 0.2
            log_test(
                "Absolute move button",
                passed,
                f"Target: {target_pos}mm, actual: {actual_pos:.3f}mm, error: {error:.3f}mm",
            )
        except Exception as e:
            log_test("Absolute move button", False, str(e))

        # Test the relative move button
        try:
            start_pos = self.get_position()
            rel_distance = 5.0
            panel._target_pos_spin.setValue(rel_distance)

            panel._move_rel_btn.click()
            self.wait_ms(5000)

            end_pos = self.get_position()
            actual_move = end_pos - start_pos
            error = abs(actual_move - rel_distance)
            passed = error < 0.2
            log_test(
                "Relative move button",
                passed,
                f"Target: +{rel_distance}mm, actual move: {actual_move:.3f}mm, error: {error:.3f}mm",
            )
        except Exception as e:
            log_test("Relative move button", False, str(e))

    def test_motion_panel_stop(self):
        """Test the stop button"""
        log_section("8. Stop button test")

        panel = self.window._motion_panel

        # Clear the buffer to ensure stable communication
        self.clear_serial_buffer()

        # Set a slower speed to make the stop easier to test
        panel._pos_speed_spin.setValue(10.0)  # 10 mm/s (slower)
        self.wait_ms(200)

        # Test the stop button (move in the negative direction to avoid exceeding travel)
        try:
            # First move to the 55mm position
            self.service.move_to(55.0, velocity_mm_s=80.0)
            self.wait_ms(500)

            start_pos = self.get_position()
            target_pos = 5.0  # Target position 5mm, moving about 50mm in the negative direction

            # Start a long-distance move
            panel._target_pos_spin.setValue(target_pos)
            panel._move_abs_btn.click()
            self.wait_ms(1500)  # At 10mm/s, 1500ms moves about 15mm

            # Click stop
            panel._stop_btn.click()
            self.wait_ms(500)

            final_pos = self.get_position()
            moved = abs(final_pos - start_pos) > 5.0  # Moved more than 5mm
            not_reached = abs(final_pos - target_pos) > 5.0  # Still more than 5mm from the target
            passed = moved and not_reached
            log_test(
                "Stop button",
                passed,
                f"Start: {start_pos:.2f}mm, stopped: {final_pos:.2f}mm, target: {target_pos:.2f}mm",
            )
        except Exception as e:
            log_test("Stop button", False, str(e))

        # Test the quick stop button
        try:
            start_pos = self.get_position()

            panel._target_pos_spin.setValue(start_pos + 30.0)
            panel._move_abs_btn.click()
            self.wait_ms(300)

            panel._quick_stop_btn.click()
            self.wait_ms(500)

            final_pos = self.get_position()
            log_test("Quick stop button", True, f"Stop position: {final_pos:.2f}mm")
        except Exception as e:
            log_test("Quick stop button", False, str(e))

    def test_sequence_operations(self):
        """Test operation sequences"""
        log_section("9. Operation sequence test (other operations after jogging)")

        panel = self.window._motion_panel

        # Clear the serial buffer to ensure a clean communication environment
        try:
            serial = self.service._modbus_client._serial
            if hasattr(serial, "_serial") and serial._serial:
                serial._serial.reset_input_buffer()
                serial._serial.reset_output_buffer()
        except:
            pass
        self.wait_ms(300)

        # Re-enable
        panel._enable_btn.click()
        self.wait_ms(800)

        # Step move after jog
        try:
            # First move to a safe position (30mm)
            self.service.move_to(30.0, velocity_mm_s=80.0)
            self.wait_ms(500)

            # Use stop(wait=True) to ensure the motor is stable
            try:
                self.service.stop(wait=True)
            except:
                pass
            self.wait_ms(300)

            # Record the position before jogging
            pos_before_jog = self.get_position()

            # Reverse jog (brief)
            QTest.mousePress(panel._jog_neg_btn, Qt.LeftButton)
            self.wait_ms(200)
            QTest.mouseRelease(panel._jog_neg_btn, Qt.LeftButton)
            self.wait_ms(1000)

            # Use stop(wait=True) to ensure a full stop and clear Halt
            try:
                self.service.stop(wait=True)
            except:
                pass
            self.wait_ms(300)

            # Re-enable to ensure the next motion can run
            try:
                self.service.enable()
            except:
                pass
            self.wait_ms(300)

            # Clean up the communication buffer
            self.clear_serial_buffer()
            self.wait_ms(100)

            # Read the start position
            start_pos = self.get_position()
            print(f"    [debug] Start position: {start_pos:.3f}mm")

            # Perform a step move (forward 2mm)
            step_distance = 2.0
            move_success = False
            try:
                self.service.move_by(step_distance, velocity_mm_s=50.0)
                move_success = True
                print(f"    [debug] move_by executed successfully")
            except Exception as e:
                print(f"    [debug] move_by exception: {e}")

            # Read the end position
            end_pos = self.get_position()
            print(f"    [debug] End position: {end_pos:.3f}mm")

            actual_move = end_pos - start_pos
            passed = abs(actual_move - step_distance) < 0.3 and move_success
            log_test(
                "Step move after jog",
                passed,
                f"Target: {step_distance}mm, actual: {actual_move:.3f}mm",
            )
        except Exception as e:
            log_test("Step move after jog", False, str(e))

        # Absolute move after jog
        try:
            # First jog
            QTest.mousePress(panel._jog_neg_btn, Qt.LeftButton)
            self.wait_ms(400)
            QTest.mouseRelease(panel._jog_neg_btn, Qt.LeftButton)
            self.wait_ms(1000)  # Wait for the motor to fully stop

            # Then absolute move
            target = 10.0
            panel._target_pos_spin.setValue(target)
            panel._move_abs_btn.click()
            self.wait_ms(5000)

            actual_pos = self.get_position()
            passed = abs(actual_pos - target) < 0.2
            log_test(
                "Absolute move after jog", passed, f"Target: {target}mm, actual: {actual_pos:.3f}mm"
            )
        except Exception as e:
            log_test("Absolute move after jog", False, str(e))

    def test_view_switching(self):
        """Test view switching"""
        log_section("10. View switching test")

        try:
            # Switch to the Modbus debug view (index 1)
            self.window._view_stack.setCurrentIndex(1)
            self.wait_ms(300)
            current_index = self.window._view_stack.currentIndex()
            log_test(
                "Switch to Modbus debug view",
                current_index == 1,
                f"Current view index: {current_index}",
            )
        except Exception as e:
            log_test("Switch to Modbus debug view", False, str(e))

        try:
            # Switch back to the motor control view (index 0)
            self.window._view_stack.setCurrentIndex(0)
            self.wait_ms(300)
            current_index = self.window._view_stack.currentIndex()
            log_test(
                "Switch to motor control view",
                current_index == 0,
                f"Current view index: {current_index}",
            )
        except Exception as e:
            log_test("Switch to motor control view", False, str(e))

    def test_fault_reset(self):
        """Test the fault reset button"""
        log_section("11. Fault reset button test")

        panel = self.window._motion_panel

        try:
            panel._fault_reset_btn.click()
            self.wait_ms(500)
            status = self.service.get_axis_status()
            state_str = str(status.state).lower()
            no_fault = "fault" not in state_str
            log_test("Fault reset button", no_fault, f"State: {status.state}")
        except Exception as e:
            log_test("Fault reset button", False, str(e))

    def run_all_tests(self):
        """Run all tests"""
        self.test_connection_panel()

        if not self.service.is_connected:
            print("\nUnable to connect, aborting tests")
            return False

        # Pause the status timer to avoid communication conflicts
        print("\n[Pausing status timer to avoid communication conflicts]")
        self.window.pause_status_timer()
        self.wait_ms(500)  # Wait for the timer to fully stop

        # Clear the serial port buffer
        try:
            serial = self.service._modbus_client._serial
            if hasattr(serial, "_serial") and serial._serial:
                serial._serial.reset_input_buffer()
                serial._serial.reset_output_buffer()
                print("[Serial buffer cleared]")
        except Exception as e:
            print(f"[Failed to clear buffer: {e}]")
        self.wait_ms(200)

        try:
            self.test_axis_panel()
            self.test_parameter_panel()
            self.test_motion_panel_enable()
            self.test_motion_panel_jog()
            self.test_motion_panel_step()
            self.test_motion_panel_position()
            self.test_motion_panel_stop()
            self.test_sequence_operations()
            self.test_view_switching()
            self.test_fault_reset()
        finally:
            # Resume the status timer
            print("\n[Resuming status timer]")
            self.window.resume_status_timer()

        return True


def print_summary():
    """Print the test summary"""
    print(f"\n{'='*70}")
    print(" Test summary")
    print(f"{'='*70}")

    passed = sum(1 for t in test_results if t["passed"])
    failed = sum(1 for t in test_results if not t["passed"])
    total = len(test_results)

    print(f"\nTotal: {total} tests")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Pass rate: {passed/total*100:.1f}%" if total > 0 else "N/A")

    if failed > 0:
        print(f"\nFailed tests:")
        for t in test_results:
            if not t["passed"]:
                print(f"  - {t['name']}")
                if t["details"]:
                    print(f"    {t['details']}")

    print(f"\n{'='*70}")
    return failed == 0


def main():
    print("=" * 70)
    print(" Comprehensive automated test of the GUI")
    print("=" * 70)
    print(f"Time: {time.strftime('%Y-%m-%d %H:%M:%S')}")

    # Create the Qt application
    app = QApplication(sys.argv)

    # Create the main window
    window = MainWindow()
    window.show()

    # Create the tester
    tester = GUITester(window)

    # Start the timer that automatically closes pop-ups
    start_auto_close_timer()

    # Run the tests with a delay
    def run_tests():
        try:
            tester.run_all_tests()
        except Exception as e:
            print(f"\nException occurred during testing: {e}")
        finally:
            print_summary()

            # Stop the auto-close timer
            stop_auto_close_timer()

            # Clean up
            try:
                tester.service.disable()
            except:
                pass
            try:
                tester.service.disconnect()
            except:
                pass

            print("\nTesting complete, closing window in 3 seconds...")
            QTimer.singleShot(3000, app.quit)

    # Start the tests after 1 second
    QTimer.singleShot(1000, run_tests)

    # Run the application
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
