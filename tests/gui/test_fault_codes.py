"""
Fault code descriptions
"""

from servo_service.motor_control import describe_fault


def test_encoder_faults_are_described() -> None:
    assert describe_fault(0x7305) == "Z pulse fault"
    assert describe_fault(0x7306) == "Encoder fault (power-cycle the drive)"
    assert describe_fault(0x7307) == "Encoder warning"


def test_unknown_and_no_fault() -> None:
    assert describe_fault(0) == ""
    assert describe_fault(0x1234) == "Unknown fault"


STEPPER_CODES = [0x2310, 0x3221, 0x5080, 0x5542, 0x5543, 0x5544, 0x5545, 0x6000, 0x6321]
STEPPER_CODES += [0x7308, 0x7502, 0x7503, 0x7505, 0x7506, 0x750C, 0x750D, 0x750E, 0x8311]
STEPPER_CODES += [0x8615, 0x8616, 0x8617, 0xFF01, 0xFF02, 0xFF0C]


def test_stepper_alarms_are_described() -> None:
    assert describe_fault(0x5540) == "Flash operation fault"
    assert describe_fault(0x5541) == "Flash initialization fault"
    assert describe_fault(0x3018613).startswith("Software position limit")  # full B03 code
    for code in (0x2312, 0x7501, 0x8613, 0x8614):
        assert "paused and locked" in describe_fault(code)
    for code in STEPPER_CODES:
        assert describe_fault(code) != "Unknown fault", hex(code)
