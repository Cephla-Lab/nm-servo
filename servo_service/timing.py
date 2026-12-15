"""
How long the library waits

Every wait the motor layer makes for a drive is a field of Timing. The
defaults are the values the library has always used. A rig that needs another
passes its own:

    from servo_service import ServoService, Timing

    service = ServoService(port="COM11", timing=Timing(stop_timeout=10.0))

The wait for one Modbus reply and the number of retries are not here: they are
ServoService's own `timeout` and `retries` arguments.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Timing:
    """Waits of the motor layer, in seconds unless said otherwise"""

    state_timeout: float = 2.0
    """A CiA402 state change (enable, disable, fault reset)"""

    poll_interval: float = 0.01
    """Pause between two polls of the drive while waiting"""

    set_point_timeout: float = 0.5
    """Each step of the profile-position set-point handshake"""

    homing_settle_time: float = 0.3
    """After homing: the position must stay within 6067h for this long"""

    homing_settle_timeout: float = 5.0
    """Give up waiting for that after this long (a warning, not an error)"""

    homing_unseen_time: float = 1.0
    """
    A homing run that was never seen to begin is taken as done once the drive
    shows "homing attained" in homing mode and the axis has stood still this
    long. A run from just inside the switch is over before the first status
    read comes back.
    """

    stop_timeout: float = 5.0
    """stop(wait=True): how long to wait for the axis to come to rest"""

    standstill_timeout: float = 2.0
    """After a halt: how long to wait for standstill"""

    save_timeout: float = 5.0
    """save_parameters(): how long the drive may take to store its parameters"""

    motion_timeout_factor: float = 1.5
    """A blocking move given no timeout waits this many times its own duration ..."""

    motion_timeout_margin: float = 5.0
    """... plus this"""

    outage_limit: float = 2.0
    """
    A wait for a move or for homing rides out a bus that stops answering for
    up to this long: the drive runs its profile on its own, and a few lost
    replies say nothing about the move. After it the axis is halted.
    """
