#!/usr/bin/env python3
"""
Basic usage example

Demonstrates basic usage of the servo_service module.
"""

import logging
import sys
from pathlib import Path

# Make the repository importable when run as `python examples/basic_usage.py`
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from servo_service import AxisName, ServoService, get_axis_config  # noqa: E402
from servo_service.rigs import ISS_AXES, TILTER_AXES, XYG321A_AXES  # noqa: E402

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def example_basic_connection():
    """Basic connection example"""
    print("\n=== Basic connection example ===\n")

    # Create the service
    service = ServoService()

    # List available serial ports
    ports = service.get_available_ports()
    print("Available serial ports:")
    for port in ports[:5]:  # Only show the first 5
        print(f"  - {port.display_name}")

    if not ports:
        print("No available serial ports found")
        return

    # Connect using the first serial port (choose the correct port in real use)
    # service.connect(ports[0].device)
    # service.disconnect()

    print("\nConnection example complete")


def example_axis_config():
    """Axis configuration example"""
    print("\n=== Axis configuration example ===\n")

    # One table per stage the library knows (servo_service/rigs.py)
    for axis, config in {**ISS_AXES, **XYG321A_AXES, **TILTER_AXES}.items():
        print(f"{axis.value} axis config:")
        print(f"  Slave address: {config.slave_id}")
        print(f"  Motor model: {config.model}")
        print(f"  Motor power: {config.motor_power}W")
        print(f"  Ball screw lead: {config.ball_screw_lead}mm")
        print(f"  Max speed: {config.max_velocity}mm/s")
        print(f"  Effective stroke: {config.stroke_min} - {config.stroke_max}mm")
        print(f"  Brake: {'Yes' if config.has_brake else 'No'}")
        print()


def example_unit_conversion():
    """Unit conversion example"""
    print("\n=== Unit conversion example ===\n")

    config = get_axis_config(AxisName.Z3)

    # Position conversion
    position_mm = 25.0
    position_pulses = config.mm_to_pulses(position_mm)
    back_to_mm = config.pulses_to_mm(position_pulses)

    print(f"Position conversion: {position_mm}mm -> {position_pulses} pulses -> {back_to_mm}mm")

    # Velocity conversion
    velocity_mm_s = 100.0
    velocity_pulses_s = config.velocity_mm_to_pulses(velocity_mm_s)
    back_to_mm_s = config.velocity_pulses_to_mm(velocity_pulses_s)

    print(
        f"Velocity conversion: {velocity_mm_s}mm/s -> {velocity_pulses_s} pulses/s -> {back_to_mm_s}mm/s"
    )

    # Displacement per pulse
    print(f"Displacement per pulse: {config.mm_per_pulse * 1000:.4f}um")
    print(f"Pulses per mm: {config.pulses_per_mm:.1f} pulses")


def example_simulated_motion():
    """Simulated motion control example (no hardware required)"""
    print("\n=== Simulated motion control example ===\n")

    print(
        "Note: the following code shows API usage; running it for real requires connected hardware"
    )
    print()

    code_example = """
    import dataclasses
    from servo_service import AxisName, ServoService
    from servo_service.rigs import XYG321A_AXES

    # The axes this rig has. connect() sets up and verifies every one of them;
    # an axis the service was not given cannot be enabled or moved.
    service = ServoService(port="/dev/ttyUSB0", axis_configs=XYG321A_AXES)
    service.connect()

    axis = AxisName.Z3

    # Enable the motor
    service.enable(axis)

    # Get status
    status = service.get_axis_status(axis)
    print(f"Current position: {status.position_mm}mm")
    print(f"Current state: {status.state.value}")

    # Home: before it, move_to is refused and jog only creeps
    service.home(axis)

    # Move to the 50mm position
    service.move_to(50.0, velocity_mm_s=100.0, axis=axis)

    # Move 5mm relatively
    service.move_by(5.0, velocity_mm_s=20.0, axis=axis)

    # Jog until stopped
    service.jog(20.0, axis=axis)
    time.sleep(1)
    service.stop(axis)

    # Disable the motor
    service.disable(axis)

    # Disconnect (halts whatever is still enabled first)
    service.disconnect()

    # A rig that differs from the table passes its own copy of the axis:
    axes = dict(XYG321A_AXES)
    axes[AxisName.Z3] = dataclasses.replace(axes[AxisName.Z3], stroke_max=52.0)
    service = ServoService(port="/dev/ttyUSB0", axis_configs=axes)
    """

    print(code_example)


def example_context_manager():
    """Context manager example"""
    print("\n=== Context manager example ===\n")

    code_example = """
    # Use the with statement to manage the connection automatically
    with ServoService(port="/dev/ttyUSB0", axis_configs=XYG321A_AXES) as service:
        service.enable(AxisName.X1)
        service.home(AxisName.X1)
        service.move_to(50.0, axis=AxisName.X1)
        # Halts and disconnects automatically on exit
    """

    print("Use the with statement to manage the connection automatically:")
    print(code_example)


def example_multi_axis():
    """Multi-axis control example"""
    print("\n=== Multi-axis control example ===\n")

    code_example = """
    service = ServoService(port="/dev/ttyUSB0", axis_configs=XYG321A_AXES)
    service.connect()

    # Enable all axes
    service.enable_all()

    # Home all axes: Z3 first, then X1 and Y2 (AxisConfig.home_order)
    service.home_all()

    # Control each axis individually
    service.move_to(100.0, axis=AxisName.X1)
    service.move_to(50.0, axis=AxisName.Y2)
    service.move_to(25.0, axis=AxisName.Z3)

    # Get status of all axes
    all_status = service.get_all_axis_status()
    for axis, status in all_status.items():
        print(f"{axis.value}: {status.position_mm}mm")

    # Quick stop all axes
    service.quick_stop_all()

    # Disable all axes
    service.disable_all()

    service.disconnect()
    """

    print("Multi-axis control example:")
    print(code_example)


def main():
    """Main function"""
    print("=" * 60)
    print("NiMotion servo motor control system - basic usage example")
    print("=" * 60)

    example_basic_connection()
    example_axis_config()
    example_unit_conversion()
    example_simulated_motion()
    example_context_manager()
    example_multi_axis()

    print("\n" + "=" * 60)
    print("Examples complete")
    print("=" * 60)


if __name__ == "__main__":
    main()
