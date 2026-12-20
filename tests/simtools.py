"""
Things tests do to the simulator that a rig does to a drive
"""

from servo_service.high_level_api.axis_config import AxisConfig
from servo_service.motor_control.registers import Registers
from servo_service.simulation import SimulatedBus, SimulatedDrive


def power_cycle(bus: SimulatedBus, config: AxisConfig) -> SimulatedDrive:
    """
    Switch a simulated drive off and on. It keeps the parameters it holds (as
    a drive whose parameters were saved to flash does) and loses its state,
    its enable and its homing reference: the position it reports restarts at
    0 where the carriage stands.
    """
    old = bus._drives[config.slave_id]
    new = SimulatedDrive(config, now=bus.now())
    new._words = dict(old._words)
    new._carriage = old._carriage
    new._offset = -old._carriage
    new.online = old.online
    bus._drives[config.slave_id] = new
    return new


def frames_to_a_silent_axis_before_the_others_stop(bus, monkeypatch, stop_word, act, others=(2, 3)):
    """
    Slave 1 has stopped answering, and act() stops every axis. How many frames
    went to slave 1 before each of the other axes had its stop word?
    """
    log = []
    handle_frame = bus.handle_frame

    def record(frame):
        log.append(frame)
        return handle_frame(frame)

    monkeypatch.setattr(bus, "handle_frame", record)
    act()

    def is_stop(frame, slave):
        written = (
            frame[1] == 6 and int.from_bytes(frame[2:4], "big") == Registers.CONTROL_WORD.address
        )
        return frame[0] == slave and written and int.from_bytes(frame[4:6], "big") == stop_word

    last = max(next(i for i, f in enumerate(log) if is_stop(f, slave)) for slave in others)
    return sum(1 for frame in log[:last] if frame[0] == 1)


def wait_for_move(motor, timeout, token=None):
    """Wait on a move the test set up in the drive's registers, as Motor._move does"""
    from servo_service.motor_control.registers import ControlWordBits
    from servo_service.motor_control.tracking import MoveRun

    target = None
    if not motor.read_control_word() & ControlWordBits.ABS_REL:
        target = motor.read_register(Registers.TARGET_POSITION)
    run = motor._move_run = MoveRun(motor._stop_seq if token is None else token, target)
    motor._wait_until_done(run, motor._poll_move, "motion to complete", timeout)


def wait_for_homing(motor, timeout, token=None):
    """Wait on a homing run the test set up in the drive's registers, as Motor.home does"""
    from servo_service.motor_control.tracking import HomingRun

    run = motor._homing_run = HomingRun(
        motor._stop_seq if token is None else token, motor._command_seq
    )
    motor._wait_until_done(run, motor._poll_homing, "homing to complete", timeout)
