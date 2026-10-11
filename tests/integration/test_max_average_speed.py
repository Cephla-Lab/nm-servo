#!/usr/bin/env python3
"""
Maximum average speed test

Tests the maximum average speed in both forward and reverse directions.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from servo_service import AxisName, ServoService

# Test configuration
PORT = "/dev/ttyUSB0"
BAUDRATE = 115200
AXIS = AxisName.Z3

# Travel configuration (Z axis actual travel 0-61mm)
START_POS = 5.0  # start position (mm)
END_POS = 55.0  # end position (mm)
DISTANCE = END_POS - START_POS  # 50mm

# Speed configuration
MAX_VELOCITY = 500.0  # Z axis maximum speed (mm/s)
ACCELERATION = 3000.0  # acceleration (mm/s²) - maximum stable value verified by testing
DECELERATION = 3000.0  # deceleration (mm/s²)


def measure_move_time(service, start, end, velocity):
    """
    Measure the movement time from start to end

    Returns:
        (actual_distance, elapsed_time, average_speed)
    """
    # First move to the start position
    service.move_to(start, velocity_mm_s=100.0)
    time.sleep(0.5)

    # Read the actual start position
    actual_start = service.get_position()

    # Record the start time
    t_start = time.time()

    # Perform the movement
    service.move_to(end, velocity_mm_s=velocity)

    # Record the end time
    t_end = time.time()

    # Read the actual end position
    actual_end = service.get_position()

    # Calculate results
    actual_distance = abs(actual_end - actual_start)
    elapsed_time = t_end - t_start
    average_speed = actual_distance / elapsed_time if elapsed_time > 0 else 0

    return actual_distance, elapsed_time, average_speed


def main():
    print("=" * 60)
    print(" Z axis maximum average speed test")
    print("=" * 60)
    print(f"Port: {PORT}")
    print(f"Set speed: {MAX_VELOCITY} mm/s")
    print(f"Acceleration: {ACCELERATION} mm/s²")
    print(f"Test travel: {DISTANCE} mm ({START_POS}mm <-> {END_POS}mm)")
    print("=" * 60)

    service = ServoService(port=PORT, baudrate=BAUDRATE)
    service.current_axis = AXIS

    try:
        # Connect
        service.connect()
        print(f"\nConnected to servo system")

        # Fault reset and wait for state to recover
        print(f"Recovering motor state...")
        for i in range(5):
            try:
                service.fault_reset()
                time.sleep(0.3)
            except:
                pass

            # Check state
            try:
                state = service.get_state()
                print(f"  Current state: {state}")
                if "Unknown" not in str(state) and "FAULT" not in str(state):
                    break
            except:
                pass
            time.sleep(0.5)

        print(f"Fault reset complete")

        # Set motion parameters
        service.set_velocity(MAX_VELOCITY)
        service.set_acceleration(ACCELERATION)
        service.set_deceleration(DECELERATION)
        print(f"Motion parameters set")

        # Enable
        service.enable()
        time.sleep(0.5)
        print(f"Motor enabled")

        # Run multiple tests and average
        NUM_TESTS = 3

        print(f"\n{'='*60}")
        print(f" Forward test ({START_POS}mm -> {END_POS}mm)")
        print(f"{'='*60}")

        forward_speeds = []
        for i in range(NUM_TESTS):
            dist, t, speed = measure_move_time(service, START_POS, END_POS, MAX_VELOCITY)
            forward_speeds.append(speed)
            print(
                f"  Test {i+1}: distance={dist:.2f}mm, time={t:.3f}s, average speed={speed:.1f}mm/s"
            )
            time.sleep(0.3)

        avg_forward = sum(forward_speeds) / len(forward_speeds)
        print(f"  ----------------------------------------")
        print(f"  Forward average speed: {avg_forward:.1f} mm/s")

        print(f"\n{'='*60}")
        print(f" Reverse test ({END_POS}mm -> {START_POS}mm)")
        print(f"{'='*60}")

        reverse_speeds = []
        for i in range(NUM_TESTS):
            dist, t, speed = measure_move_time(service, END_POS, START_POS, MAX_VELOCITY)
            reverse_speeds.append(speed)
            print(
                f"  Test {i+1}: distance={dist:.2f}mm, time={t:.3f}s, average speed={speed:.1f}mm/s"
            )
            time.sleep(0.3)

        avg_reverse = sum(reverse_speeds) / len(reverse_speeds)
        print(f"  ----------------------------------------")
        print(f"  Reverse average speed: {avg_reverse:.1f} mm/s")

        # Summary
        print(f"\n{'='*60}")
        print(f" Test summary")
        print(f"{'='*60}")
        print(f"  Set speed:              {MAX_VELOCITY:.1f} mm/s")
        print(
            f"  Forward average speed:  {avg_forward:.1f} mm/s ({avg_forward/MAX_VELOCITY*100:.1f}%)"
        )
        print(
            f"  Reverse average speed:  {avg_reverse:.1f} mm/s ({avg_reverse/MAX_VELOCITY*100:.1f}%)"
        )
        print(
            f"  Forward/reverse diff:   {abs(avg_forward - avg_reverse):.1f} mm/s ({abs(avg_forward - avg_reverse)/max(avg_forward, avg_reverse)*100:.1f}%)"
        )
        print(f"{'='*60}")

        # Theoretical analysis
        print(f"\nTheoretical analysis:")
        # Trapezoidal speed curve: accel time = v/a, accel distance = v²/(2a)
        t_accel = MAX_VELOCITY / ACCELERATION
        d_accel = MAX_VELOCITY * MAX_VELOCITY / (2 * ACCELERATION)
        t_decel = MAX_VELOCITY / DECELERATION
        d_decel = MAX_VELOCITY * MAX_VELOCITY / (2 * DECELERATION)

        d_cruise = DISTANCE - d_accel - d_decel
        if d_cruise > 0:
            t_cruise = d_cruise / MAX_VELOCITY
            t_total = t_accel + t_cruise + t_decel
            theoretical_avg = DISTANCE / t_total
            print(f"  Accel distance: {d_accel:.1f}mm, accel time: {t_accel:.3f}s")
            print(f"  Cruise distance: {d_cruise:.1f}mm, cruise time: {t_cruise:.3f}s")
            print(f"  Decel distance: {d_decel:.1f}mm, decel time: {t_decel:.3f}s")
            print(f"  Theoretical total time: {t_total:.3f}s")
            print(f"  Theoretical average speed: {theoretical_avg:.1f} mm/s")
        else:
            print(f"  Travel too short to reach maximum speed (needs {d_accel + d_decel:.1f}mm)")

    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
    except Exception as e:
        print(f"\nError: {e}")
        import traceback

        traceback.print_exc()
    finally:
        try:
            service.disable()
        except:
            pass
        service.disconnect()
        print("\nDisconnected")


if __name__ == "__main__":
    main()
