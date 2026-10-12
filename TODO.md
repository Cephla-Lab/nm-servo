# Project Development Task List

## Document Information

| Item | Content |
|------|------|
| Project Name | NiMotion Servo Motor Control System |
| Created | 2026-01-09 |
| Last Updated | 2026-01-12 |

---

## Progress Overview

| Phase | Module | Status | Progress |
|------|------|------|------|
| Phase 1 | Project initialization | ✅ Complete | 100% |
| Phase 2 | Layer 1 Serial communication | ✅ Complete | 100% |
| Phase 3 | Layer 2 Modbus protocol | ✅ Complete | 100% |
| Phase 4 | Layer 3 Motor control | ✅ Complete | 100% |
| Phase 5 | Layer 4 High-level API | ✅ Complete | 100% |
| Phase 6 | Layer 5 Application layer | ✅ Complete | 100% |
| Phase 7 | Hardware integration testing | ✅ Complete | 100% |
| Phase 8 | Documentation | ✅ Complete | 100% |

---

## Completed Features

### Phase 1: Project Initialization ✅

- [x] Create project directory structure
- [x] Create `pyproject.toml` (Black, isort, mypy, pytest configuration)
- [x] Create `requirements.txt`
- [x] Create `requirements-dev.txt`
- [x] Create `.gitignore`
- [x] Create `config.yaml` configuration file

### Phase 2: Layer 1 Serial Communication Layer ✅

- [x] `servo_service/serial_comm/exceptions.py` - Exception definitions
- [x] `servo_service/serial_comm/port_scanner.py` - Port scanner
- [x] `servo_service/serial_comm/serial_port.py` - Serial communication class
- [x] `servo_service/serial_comm/__init__.py` - Module exports
- [x] Unit tests (test_exceptions, test_port_scanner, test_serial_port)

### Phase 3: Layer 2 Modbus Protocol Layer ✅

- [x] `servo_service/modbus_rtu/exceptions.py` - Modbus exceptions
- [x] `servo_service/modbus_rtu/crc.py` - CRC-16 checksum
- [x] `servo_service/modbus_rtu/frame.py` - Frame building and parsing
- [x] `servo_service/modbus_rtu/client.py` - Modbus client
- [x] `servo_service/modbus_rtu/__init__.py` - Module exports
- [x] Unit tests (test_crc, test_frame)

### Phase 4: Layer 3 Motor Control Layer ✅

- [x] `servo_service/motor_control/registers.py` - Register definitions
- [x] `servo_service/motor_control/state_machine.py` - CiA402 state machine
- [x] `servo_service/motor_control/motor.py` - Motor control class
- [x] `servo_service/motor_control/__init__.py` - Module exports
- [x] Unit tests (test_state_machine)

### Phase 5: Layer 4 High-Level API Layer ✅

- [x] `servo_service/high_level_api/axis_config.py` - Axis configuration
- [x] `servo_service/high_level_api/servo_service.py` - ServoService
- [x] `servo_service/high_level_api/__init__.py` - Module exports
- [x] `servo_service/__init__.py` - Main module exports
- [x] Add `velocity_polarity` configuration option to correct motion direction
- [x] Z axis configuration: `homing_method=17`, `velocity_polarity=-1`

### Phase 6: Layer 5 Application Layer (PyQt5 GUI) ✅

- [x] `app/main_window.py` - Main window (supports view switching)
- [x] `app/widgets/connection_panel.py` - Connection panel
- [x] `app/widgets/axis_panel.py` - Axis selection panel
- [x] `app/widgets/status_panel.py` - Status monitoring panel
- [x] `app/widgets/motion_panel.py` - Motion control panel
- [x] `app/widgets/parameter_panel.py` - Parameter settings panel
- [x] `app/widgets/modbus_debug_panel.py` - Modbus debug panel
- [x] `app/widgets/__init__.py` - Component exports
- [x] `app/main.py` - Application entry point
- [x] View switching feature (Motor Control view ↔ Modbus Debug view)

### Phase 7: Hardware Integration Testing ✅

- [x] PP mode position motion test (7/7 passed)
- [x] PV mode velocity motion test (8/8 passed)
- [x] Homing function test (Z axis method 17)
- [x] Limit switch configuration verification (DI2=negative limit, DI3=positive limit)
- [x] 32-bit register big-endian byte order verification

### Phase 8: Documentation ✅

- [x] README.md - Project description
- [x] CLAUDE.md - AI-assisted development guide
- [x] requirements.md - Requirements document
- [x] design.md - Design document
- [x] examples/basic_usage.py - Usage example
- [x] TODO.md - Task list

---

## Issues to Fix

### High Priority

| Issue | Status | Notes |
|------|------|------|
| Inconsistent jog direction | 🔄 To fix | Forward/reverse buttons sometimes move in the wrong direction. Likely cause (manual B06 §5.3.3): jog is a PP move to ±10,000,000 triggered without "change set immediately" (bit 5); release only sets Halt; the next command first clears Halt, which resumes the old far target, and queues the new set-point behind it. Same for Stop followed by a move. Fix needs hardware validation. |
| Jog stop delay | 🔄 To optimize | Motor does not stop immediately after releasing the button. Contributing: acceleration/deceleration are never written on connect (the drive's stored values apply), Halt is the third Modbus transaction of stop(). The GUI no longer polls on the GUI thread (servo_gui rewrite). |

### Medium Priority

| Issue | Status | Notes |
|------|------|------|
| Modbus debug interface | ✅ Implemented | Supports register read/write, log display, statistics |
| Real-time plotting | ❌ Not implemented | Use pyqtgraph |

---

## Future Extensions (Optional)

### Feature Enhancements

- [x] Modbus debug view (read/write registers)
- [ ] Real-time plotting (pyqtgraph)
- [ ] Parameter configuration persistence
- [x] Multi-language support (English / Chinese)
- [x] Communication logging

### Test Enhancements

- [x] UI automation testing (pytest-qt, tests/gui, fake drive)
- [ ] Performance testing
- [ ] X/Y axis testing

### Documentation Improvements

- [ ] API documentation generation (Sphinx)
- [ ] User operation manual
- [ ] Video tutorials

---

## Update History

| Date | Update Content |
|------|----------|
| 2026-01-09 | Created initial task list |
| 2026-01-09 | Completed Phase 1-8, project base framework implemented |
| 2026-01-10 | Completed hardware integration testing (PP/PV mode verification) |
| 2026-01-12 | Completed limit switch configuration, fixed homing function, recorded issues to fix |
| 2026-01-12 | Implemented Modbus debug interface (register read/write, log display, statistics) |
| 2026-01-12 | Implemented view switching: Motor Control view and Modbus Debug view switchable via menu (Ctrl+1/Ctrl+2) |

---

*End of task list*
