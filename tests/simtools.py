"""
Things tests do to the simulator that a rig does to a drive
"""

from servo_service.high_level_api.axis_config import AxisConfig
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
