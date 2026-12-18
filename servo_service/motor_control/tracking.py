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
        self.started: Optional[bool] = None
        """The drive has cleared "homing attained" for this run; None until the method is read"""
        self.seen_enabled = False
        self.state = HomingState.RUNNING
        # Settling: the position must stay within the window for a while
        self.window = 0
        self.reference = 0
        self.since = 0.0
        self.settling_since = 0.0
        self.unseen_since = 0.0
        """Since when the axis has stood still with the run not seen to begin (0: not yet looked)"""
