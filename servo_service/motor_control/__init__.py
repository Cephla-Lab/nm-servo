"""
Motor control module

Provides servo motor control functionality, including the state machine,
register definitions, motion control, and more.
"""

from .fault_codes import FAULT_CODES, describe_fault
from .motor import (
    AxisConfigMismatchError,
    LimitSwitchError,
    MotionInterruptedError,
    Motor,
    MotorError,
    MotorFaultError,
    MotorStateError,
    MotorStatus,
    MotorTimeoutError,
    MoveIncompleteError,
    NotHomedError,
)
from .registers import (
    ControlWordBits,
    DIFunction,
    DOFunction,
    HomingMethod,
    OperationMode,
    RegisterAccess,
    RegisterDef,
    Registers,
    StatusWordBits,
)
from .state_machine import (
    DriveCommand,
    DriveState,
    StateMachine,
    decode_status_word,
    decode_status_word_flags,
    get_command_control_word,
    get_transition_path,
    is_fault,
    is_operation_enabled,
    is_target_reached,
    is_warning,
)
from .tracking import HomingState, MotionState

__all__ = [
    # Motor
    "Motor",
    "MotorStatus",
    "MotorError",
    "MotorStateError",
    "MotorFaultError",
    "MotorTimeoutError",
    "MotionInterruptedError",
    "LimitSwitchError",
    "MoveIncompleteError",
    "NotHomedError",
    "AxisConfigMismatchError",
    # Registers
    "Registers",
    "RegisterDef",
    "RegisterAccess",
    "ControlWordBits",
    "DIFunction",
    "DOFunction",
    "StatusWordBits",
    "OperationMode",
    "HomingMethod",
    # Fault codes
    "FAULT_CODES",
    "describe_fault",
    # Runs
    "MotionState",
    "HomingState",
    # State Machine
    "DriveState",
    "DriveCommand",
    "StateMachine",
    "decode_status_word",
    "decode_status_word_flags",
    "get_command_control_word",
    "get_transition_path",
    "is_fault",
    "is_warning",
    "is_target_reached",
    "is_operation_enabled",
]
