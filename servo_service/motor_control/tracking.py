"""
What the motor keeps about a move or a homing run while it is under way

A blocking wait and a caller that polls apply the same rules to the same run:
Motor.poll_motion() and Motor.poll_homing() evaluate them once, and the
blocking waits are loops around those.
"""

from enum import Enum
from typing import Optional


class MotionState(Enum):
    """How the last profile-position move stands"""

    IDLE = "idle"
    """No move has been started, or the last one ended with an error or was replaced"""

    MOVING = "moving"

    DONE = "done"
    """The drive reported the target reached, and the checks on that passed"""


class HomingState(Enum):
    """How the last homing run stands"""

    IDLE = "idle"
    """No homing run has been started, or the last one ended with an error or was replaced"""

    RUNNING = "running"

    SETTLING = "settling"
    """The drive reported homing attained; the position is being watched come to rest"""

    DONE = "done"


class Rest:
    """
    How long a position has stayed within a window: the one test for "at
    rest", in the drive's own units (the window is its 6067h)
    """

    def __init__(self, window: int, position: int, now: float) -> None:
        self.window = window
        self.reference = position
        self.since = now

    def still_for(self, position: int, now: float) -> float:
        """Seconds the position has stayed within the window, this reading included"""
        if abs(position - self.reference) > self.window:
            self.reference, self.since = position, now
        return now - self.since


class MoveRun:
    """One profile-position move, from its set-point to its end"""

    def __init__(self, token: int, target: Optional[int]) -> None:
        self.token = token
        """The stop count when the move was commanded: a stop since then ends it"""
        self.target = target
        """Where an absolute move must end (counts); None for a relative one"""
        self.tolerance: Optional[int] = None
        """How far from the target it may end (counts); read at the first need"""
        self.seen_enabled = False
        self.state = MotionState.MOVING

    settling = False

    @property
    def done(self) -> bool:
        return self.state is MotionState.DONE


class HomingRun:
    """One homing run, from its start words to the end of its settling"""

    def __init__(self, token: int, commands: int, rest_distance: Optional[int] = None) -> None:
        self.token = token
        self.commands = commands
        """The command count when it started: a Halt for this run leaves a newer command alone"""
        self.rest_distance = rest_distance
        """
        Counts: if the run is not seen to begin, it is taken as done only when
        the axis has come to rest this close to its home position (607Ch).
        None: such a run is never taken as done.
        """
        self.spent = False
        """The axis was un-homed since this run began: its end no longer makes it homed"""
        self.started = False
        """The drive has been seen to clear "homing attained" for this run"""
        self.seen_enabled = False
        self.state = HomingState.RUNNING
        self.rest: Optional[Rest] = None
        """The watch on the position since "homing attained" showed"""
        self.attained_since = 0.0

    @property
    def done(self) -> bool:
        return self.state is HomingState.DONE

    @property
    def settling(self) -> bool:
        return self.state is HomingState.SETTLING
