#!/usr/bin/env python3
"""
Comprehensive automated test script

Tests all major functions, automatically evaluating expected behavior and recording anomalies.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from servo_service import AxisName, HomingMethod, ServoService

# Test configuration
PORT = "/dev/ttyUSB0"
BAUDRATE = 115200
AXIS = AxisName.Z3

# Test results
test_results = []


def log_test(name, passed, details=""):
    """Record a test result"""
    status = "✓ PASS" if passed else "✗ FAIL"
    test_results.append({"name": name, "passed": passed, "details": details})
    print(f"  {status}: {name}")
    if details and not passed:
        print(f"         {details}")


def log_section(title):
    """Print a test section header"""
    print(f"\n{'='*60}")
    print(f" {title}")
    print(f"{'='*60}")


def wait_and_check_position(service, expected_pos, tolerance=0.5, timeout=10):
    """Wait for and check position"""
    start = time.time()
    while time.time() - start < timeout:
        pos = service.get_position()
        if abs(pos - expected_pos) <= tolerance:
            return True, pos
        time.sleep(0.1)
    return False, service.get_position()


def test_connection(service):
    """Test connection"""
    log_section("1. Connection test")

    try:
        service.connect()
        connected = service.is_connected
        log_test("Connect to servo system", connected)
        return connected
    except Exception as e:
        log_test("Connect to servo system", False, str(e))
        return False


def test_status_read(service):
    """Test status read"""
    log_section("2. Status read test")

    try:
        pos = service.get_position()
        log_test("Read position", True, f"Position: {pos:.3f} mm")
    except Exception as e:
        log_test("Read position", False, str(e))

    try:
        vel = service.get_velocity()
        log_test("Read velocity", True, f"Velocity: {vel:.3f} mm/s")
    except Exception as e:
        log_test("Read velocity", False, str(e))

    try:
        status = service.get_axis_status()
        log_test("Read axis status", True, f"Status: {status}")
    except Exception as e:
        log_test("Read axis status", False, str(e))


def test_parameter_read_write(service):
    """Test parameter read/write"""
    log_section("3. Parameter read/write test")

    # Test velocity parameter
    try:
        # Write velocity
        test_velocity = 50.0
        service.set_velocity(test_velocity)
        time.sleep(0.1)

        # Read velocity
        read_velocity = service.get_profile_velocity()
        tolerance = 1.0  # allow 1mm/s error
        passed = abs(read_velocity - test_velocity) <= tolerance
        log_test(
            "Velocity parameter read/write",
            passed,
            f"Written: {test_velocity}, Read: {read_velocity:.1f}",
        )
    except Exception as e:
        log_test("Velocity parameter read/write", False, str(e))

    # Test acceleration parameter
    try:
        test_accel = 200.0
        service.set_acceleration(test_accel)
        time.sleep(0.1)

        read_accel = service.get_profile_acceleration()
        tolerance = 10.0
        passed = abs(read_accel - test_accel) <= tolerance
        log_test(
            "Acceleration parameter read/write",
            passed,
            f"Written: {test_accel}, Read: {read_accel:.1f}",
        )
    except Exception as e:
        log_test("Acceleration parameter read/write", False, str(e))

    # Test deceleration parameter
    try:
        test_decel = 200.0
        service.set_deceleration(test_decel)
        time.sleep(0.1)

        read_decel = service.get_profile_deceleration()
        tolerance = 10.0
        passed = abs(read_decel - test_decel) <= tolerance
        log_test(
            "Deceleration parameter read/write",
            passed,
            f"Written: {test_decel}, Read: {read_decel:.1f}",
        )
    except Exception as e:
        log_test("Deceleration parameter read/write", False, str(e))


def test_enable_disable(service):
    """Test enable/disable"""
    log_section("4. Enable/disable test")

    try:
        service.enable()
        time.sleep(0.5)
        status = service.get_axis_status()
        state_str = str(status.state).lower()
        enabled = "enabled" in state_str or "operation" in state_str
        log_test("Enable motor", enabled, f"Status: {status.state}")
    except Exception as e:
        log_test("Enable motor", False, str(e))

    try:
        service.disable()
        time.sleep(0.5)
        status = service.get_axis_status()
        state_str = str(status.state).lower()
        disabled = "disabled" in state_str or "switch" in state_str
        log_test("Disable motor", disabled, f"Status: {status.state}")
    except Exception as e:
        log_test("Disable motor", False, str(e))

    # Re-enable for subsequent tests
    try:
        service.enable()
        time.sleep(0.5)
    except:
        pass


def test_jog(service):
    """Test jog"""
    log_section("5. Jog test")

    try:
        # Record initial position
        start_pos = service.get_position()

        # Forward jog for 0.5 seconds
        service.jog(20.0)  # 20 mm/s
        time.sleep(0.5)
        service.stop(wait=False)
        time.sleep(0.3)

        pos_after_jog = service.get_position()
        moved = abs(pos_after_jog - start_pos) > 1.0  # moved at least 1mm

        log_test(
            "Forward jog",
            moved,
            f"Start: {start_pos:.2f}, End: {pos_after_jog:.2f}, Moved: {pos_after_jog-start_pos:.2f} mm",
        )
    except Exception as e:
        log_test("Forward jog", False, str(e))

    try:
        # Record current position
        start_pos = service.get_position()

        # Reverse jog for 0.5 seconds
        service.jog(-20.0)  # -20 mm/s
        time.sleep(0.5)
        service.stop(wait=False)
        time.sleep(0.3)

        pos_after_jog = service.get_position()
        moved = abs(pos_after_jog - start_pos) > 1.0

        log_test(
            "Reverse jog",
            moved,
            f"Start: {start_pos:.2f}, End: {pos_after_jog:.2f}, Moved: {pos_after_jog-start_pos:.2f} mm",
        )
    except Exception as e:
        log_test("Reverse jog", False, str(e))


def test_jog_stop(service):
    """Test jog stop"""
    log_section("6. Jog stop test")

    try:
        # Start jogging
        service.jog(30.0)
        time.sleep(0.3)

        # Stop
        service.stop(wait=False)
        time.sleep(0.1)

        # Record position after stop
        pos_at_stop = service.get_position()
        time.sleep(0.5)
        pos_after_wait = service.get_position()

        # Check whether it really stopped (position no longer changing)
        stopped = abs(pos_after_wait - pos_at_stop) < 0.5
        log_test(
            "Jog stop", stopped, f"At stop: {pos_at_stop:.2f}, After 0.5s: {pos_after_wait:.2f}"
        )
    except Exception as e:
        log_test("Jog stop", False, str(e))


def test_step_move(service):
    """Test step move"""
    log_section("7. Step move test")

    try:
        start_pos = service.get_position()
        step_distance = 2.0  # 2mm

        # Forward step
        service.move_by(step_distance, velocity_mm_s=30.0)

        end_pos = service.get_position()
        error = abs((end_pos - start_pos) - step_distance)
        passed = error < 0.1  # allow 0.1mm error

        log_test(
            "Forward step move",
            passed,
            f"Target: {step_distance}mm, Actual: {end_pos-start_pos:.3f}mm, Error: {error:.3f}mm",
        )
    except Exception as e:
        log_test("Forward step move", False, str(e))

    try:
        start_pos = service.get_position()
        step_distance = -2.0  # -2mm

        # Reverse step
        service.move_by(step_distance, velocity_mm_s=30.0)

        end_pos = service.get_position()
        error = abs((end_pos - start_pos) - step_distance)
        passed = error < 0.1

        log_test(
            "Reverse step move",
            passed,
            f"Target: {step_distance}mm, Actual: {end_pos-start_pos:.3f}mm, Error: {error:.3f}mm",
        )
    except Exception as e:
        log_test("Reverse step move", False, str(e))


def test_absolute_move(service):
    """Test absolute position move"""
    log_section("8. Absolute position move test")

    try:
        # Move to 10mm
        target_pos = 10.0
        service.move_to(target_pos, velocity_mm_s=50.0)

        actual_pos = service.get_position()
        error = abs(actual_pos - target_pos)
        passed = error < 0.1

        log_test(
            "Absolute move to 10mm",
            passed,
            f"Target: {target_pos}mm, Actual: {actual_pos:.3f}mm, Error: {error:.3f}mm",
        )
    except Exception as e:
        log_test("Absolute move to 10mm", False, str(e))

    try:
        # Move to 20mm
        target_pos = 20.0
        service.move_to(target_pos, velocity_mm_s=50.0)

        actual_pos = service.get_position()
        error = abs(actual_pos - target_pos)
        passed = error < 0.1

        log_test(
            "Absolute move to 20mm",
            passed,
            f"Target: {target_pos}mm, Actual: {actual_pos:.3f}mm, Error: {error:.3f}mm",
        )
    except Exception as e:
        log_test("Absolute move to 20mm", False, str(e))


def test_stop_during_motion(service):
    """Test stop during motion"""
    log_section("9. Stop during motion test")

    try:
        start_pos = service.get_position()

        # Start a long-distance move (without waiting)
        service.move_to(start_pos + 50.0, velocity_mm_s=30.0, wait=False)
        time.sleep(0.5)  # move for a while

        # Stop
        service.stop(wait=True)

        # Check whether it stopped partway
        final_pos = service.get_position()
        moved = abs(final_pos - start_pos) > 5.0
        not_reached_target = abs(final_pos - (start_pos + 50.0)) > 5.0

        passed = moved and not_reached_target
        log_test(
            "Stop during motion", passed, f"Start: {start_pos:.2f}, Stop position: {final_pos:.2f}"
        )
    except Exception as e:
        log_test("Stop during motion", False, str(e))


def test_sequence_jog_then_step(service):
    """Test step move after jog"""
    log_section("10. Step move after jog test (verify Halt clear)")

    try:
        # Jog first
        service.jog(20.0)
        time.sleep(0.3)
        service.stop(wait=False)
        time.sleep(0.2)

        # Record position
        pos_before_step = service.get_position()

        # Then step
        step_distance = 3.0
        service.move_by(step_distance, velocity_mm_s=30.0)

        pos_after_step = service.get_position()
        actual_move = pos_after_step - pos_before_step
        error = abs(actual_move - step_distance)
        passed = error < 0.2

        log_test(
            "Step move after jog",
            passed,
            f"Step target: {step_distance}mm, Actual move: {actual_move:.3f}mm",
        )
    except Exception as e:
        log_test("Step move after jog", False, str(e))


def test_sequence_jog_then_absolute(service):
    """Test absolute move after jog"""
    log_section("11. Absolute move after jog test")

    try:
        # Jog first
        service.jog(-20.0)
        time.sleep(0.3)
        service.stop(wait=False)
        time.sleep(0.2)

        # Then absolute move
        target_pos = 15.0
        service.move_to(target_pos, velocity_mm_s=50.0)

        actual_pos = service.get_position()
        error = abs(actual_pos - target_pos)
        passed = error < 0.1

        log_test(
            "Absolute move after jog", passed, f"Target: {target_pos}mm, Actual: {actual_pos:.3f}mm"
        )
    except Exception as e:
        log_test("Absolute move after jog", False, str(e))


def test_fault_reset(service):
    """Test fault reset"""
    log_section("12. Fault reset test")

    try:
        service.fault_reset()
        time.sleep(0.3)
        status = service.get_axis_status()
        state_str = str(status.state).lower()
        no_fault = "fault" not in state_str
        log_test("Fault reset", no_fault, f"Status: {status.state}")
    except Exception as e:
        log_test("Fault reset", False, str(e))


def print_summary():
    """Print test summary"""
    print(f"\n{'='*60}")
    print(" Test Summary")
    print(f"{'='*60}")

    passed = sum(1 for t in test_results if t["passed"])
    failed = sum(1 for t in test_results if not t["passed"])
    total = len(test_results)

    print(f"\nTotal: {total} tests")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Pass rate: {passed/total*100:.1f}%")

    if failed > 0:
        print(f"\nFailed tests:")
        for t in test_results:
            if not t["passed"]:
                print(f"  - {t['name']}: {t['details']}")

    print(f"\n{'='*60}")
    return failed == 0


def main():
    print("=" * 60)
    print(" Servo motor comprehensive automated test")
    print("=" * 60)
    print(f"Port: {PORT}")
    print(f"Axis: {AXIS.value}")
    print(f"Time: {time.strftime('%Y-%m-%d %H:%M:%S')}")

    service = ServoService(port=PORT, baudrate=BAUDRATE)
    service.current_axis = AXIS

    try:
        # 1. Connection test
        if not test_connection(service):
            print("\nUnable to connect, test aborted")
            return False

        # 2. Status read test
        test_status_read(service)

        # 3. Parameter read/write test
        test_parameter_read_write(service)

        # 4. Enable/disable test
        test_enable_disable(service)

        # 5. Jog test
        test_jog(service)

        # 6. Jog stop test
        test_jog_stop(service)

        # 7. Step move test
        test_step_move(service)

        # 8. Absolute position move test
        test_absolute_move(service)

        # 9. Stop during motion test
        test_stop_during_motion(service)

        # 10. Step move after jog test
        test_sequence_jog_then_step(service)

        # 11. Absolute move after jog test
        test_sequence_jog_then_absolute(service)

        # 12. Fault reset test
        test_fault_reset(service)

        # Print summary
        return print_summary()

    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        return False
    finally:
        try:
            service.disable()
        except:
            pass
        service.disconnect()
        print("\nDisconnected")


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
