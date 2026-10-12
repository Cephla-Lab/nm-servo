"""
Fault code descriptions
"""

from servo_gui.fault_codes import describe_fault


def test_encoder_faults_are_described() -> None:
    assert describe_fault(0x7305) == "Z pulse fault"
    assert describe_fault(0x7306) == "Encoder fault (power-cycle the drive)"
    assert describe_fault(0x7306, chinese=True).startswith("编码器故障")
    assert describe_fault(0x7307) == "Encoder warning"


def test_unknown_and_no_fault() -> None:
    assert describe_fault(0) == ""
    assert describe_fault(0x1234) == "Unknown fault"
