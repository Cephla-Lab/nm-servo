"""
Motion profile arithmetic
"""

import math

from ..errors import ServoValueError


def profile_duration(
    distance: float, velocity: float, acceleration: float, deceleration: float
) -> float:
    """
    How long a profile move takes: accelerate, cruise at `velocity`, decelerate

    A move too short to reach `velocity` is a triangle: it accelerates to the
    speed from which the deceleration ends exactly at the target.

    Any consistent units (mm, mm/s, mm/s² or counts, counts/s, counts/s²).

    Args:
        distance: length of the move; the sign is ignored
        velocity: profile velocity (> 0)
        acceleration: profile acceleration (> 0)
        deceleration: profile deceleration (> 0)

    Returns:
        Duration in seconds; 0 for a move of no length

    Raises:
        ValueError: a move of some length with a velocity, acceleration or
            deceleration that is not positive: it would never arrive
    """
    distance = abs(distance)
    if distance == 0:
        return 0.0
    if velocity <= 0 or acceleration <= 0 or deceleration <= 0:
        raise ServoValueError(
            f"No profile: velocity {velocity}, acceleration {acceleration}, "
            f"deceleration {deceleration}"
        )

    ramps = velocity**2 / (2 * acceleration) + velocity**2 / (2 * deceleration)
    if ramps <= distance:
        cruise = (distance - ramps) / velocity
        return velocity / acceleration + cruise + velocity / deceleration

    peak = math.sqrt(2 * distance * acceleration * deceleration / (acceleration + deceleration))
    return peak / acceleration + peak / deceleration
