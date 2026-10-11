# Motor Control System Requirements Document

## 1. Project Overview

### 1.1 Project Name
NiMotion Servo Motor Control System

### 1.2 Project Goal
Develop a servo motor control system based on the Modbus RTU protocol, providing a graphical interface for motor control and protocol debugging.

### 1.3 Technology Stack
- **Development Language**: Python 3.x
- **GUI Framework**: PyQt5
- **Communication Protocol**: Modbus RTU
- **Hardware Interface**: USB-to-serial device

---

## 2. System Architecture

### 2.1 Layered Architecture

The system uses a five-layer architecture:

```
┌───────────────────────────────────────────────────┐
│            Layer 5: Application                     │
│           PyQt5 GUI / display and interaction       │
├───────────────────────────────────────────────────┤
│                                                   │
│    ┌───────────────────────────────────────────┐  │
│    │    Layer 4: High-level API                 │  │
│    │      User-friendly motor operation API     │  │
│    │      enable/forward-reverse/homing/limits  │  │
│    ├───────────────────────────────────────────┤  │
│    │    Layer 3: Motor Control                  │  │  Service Module
│    │      Low-level motor control, state machine,│ │
│    │      register operations                    │  │
│    ├───────────────────────────────────────────┤  │
│    │    Layer 2: Modbus                        │  │
│    │      Modbus RTU protocol handling          │  │
│    ├───────────────────────────────────────────┤  │
│    │    Layer 1: Serial                        │  │
│    │      Serial communication functions        │  │
│    └───────────────────────────────────────────┘  │
│                                                   │
└───────────────────────────────────────────────────┘
```

### 2.2 Module Breakdown

| Layer | Module Name | Responsibility |
|------|----------|------|
| Layer 1 | `serial_comm` | Serial open/close, data send/receive, port management |
| Layer 2 | `modbus_rtu` | Modbus RTU protocol encapsulation, CRC check, frame parsing |
| Layer 3 | `motor_control` | Low-level motor control, state machine management, register read/write |
| Layer 4 | `high_level_api` | High-level motor operation API, motion control, configuration management |
| Layer 5 | `app` | PyQt5 interface, user interaction, status display |

### 2.3 Service Module Encapsulation

Layers 1-4 are encapsulated into an independent service module `servo_service`, with the following characteristics:

- **Independence**: Can run independently of the GUI
- **Testability**: Supports headless mode testing
- **Reusability**: Easy to integrate into other applications
- **Clear API**: Provides a unified API

---

## 3. Functional Requirements

### 3.1 Layer 1: Serial Communication Layer

#### 3.1.1 Basic Functions
- [ ] Serial device enumeration and scanning
- [ ] Serial open/close
- [ ] Serial parameter configuration (baud rate, data bits, parity, stop bits)
- [ ] Data transmission (synchronous/asynchronous)
- [ ] Data reception (blocking/non-blocking/callback)
- [ ] Timeout handling
- [ ] Error handling and reconnection mechanism

#### 3.1.2 Configuration Parameters
| Parameter | Default | Description |
|------|--------|------|
| Baud rate | 115200 | Supports 9600~1500000 |
| Data bits | 8 | Fixed |
| Parity | None | Supports None/Even/Odd |
| Stop bits | 1 | Supports 1/2 |
| Timeout | 100ms | Configurable |

### 3.2 Layer 2: Modbus Protocol Layer

#### 3.2.1 Supported Function Codes
| Function Code | Name | Description |
|--------|------|------|
| 0x03 | Read Holding Registers | Read holding registers |
| 0x04 | Read Input Registers | Read input registers |
| 0x06 | Write Single Register | Write a single register |
| 0x10 | Write Multiple Registers | Write multiple registers |

#### 3.2.2 Protocol Functions
- [ ] Modbus RTU frame construction
- [ ] CRC-16 check computation and verification
- [ ] Request/response frame parsing
- [ ] Exception response handling
- [ ] Broadcast message support (address 0x00)
- [ ] Frame timeout detection (t3.5)

#### 3.2.3 Extended Functions (NiMotion Protocol)
- [ ] Synchronization message support (0x8000/0x6688)
- [ ] Process data write (R_PDO, 0x8300)
- [ ] Process data read (T_PDO, 0x8380)
- [ ] PDO mapping configuration

### 3.3 Layer 3: Motor Control Layer (Low-level)

#### 3.3.1 State Machine Management (CiA402)
- [ ] State machine status monitoring
- [ ] State transition control
- [ ] Control word (6040h) operations
- [ ] Status word (6041h) parsing

#### 3.3.2 Operating Mode Support
| Mode | Code | Priority |
|------|------|--------|
| Profile Position (PP) | 0x01 | High |
| Profile Velocity (PV) | 0x03 | High |
| Profile Torque (PT) | 0x04 | Medium |
| Homing (HM) | 0x06 | High |
| Cyclic Sync Position (CSP) | 0x08 | Medium |
| Cyclic Sync Velocity (CSV) | 0x09 | Medium |
| Cyclic Sync Torque (CST) | 0x0A | Low |

#### 3.3.3 Low-level Register Operations
- [ ] Control word/status word read/write
- [ ] Operating mode register operations
- [ ] Target position/velocity/torque register operations
- [ ] Actual position/velocity/torque register reading
- [ ] Configuration parameter register read/write
- [ ] Fault register reading

#### 3.3.4 Status Monitoring
- [ ] Real-time position reading
- [ ] Real-time velocity reading
- [ ] Real-time torque reading
- [ ] Fault status reading
- [ ] Motor temperature reading
- [ ] Bus voltage reading

### 3.4 Layer 4: High-level API Layer

The high-level API layer provides a user-friendly motor operation API, encapsulating complex low-level operations and simplifying calls from the application layer.

#### 3.4.0 Multi-axis Support (XYG321-A)

The system supports the XYG321-A 3-axis motion platform, controlling the Z axis by default.

- [ ] `Axis` enum definition (X, Y, Z)
- [ ] `AxisConfig` configuration class (model, power, lead, speed, stroke, etc.)
- [ ] Predefined axis configurations `AXIS_CONFIGS`
- [ ] Get motor instance by axis `get_motor_by_axis(axis)`
- [ ] Get all axis instances `get_all_motors()`
- [ ] Axis configuration query `get_axis_config()`
- [ ] Z-axis brake control `release_brake()` / `engage_brake()`
- [ ] Automatic axis parameter limiting (speed, stroke range)

**Default Axis Configuration**:

| Axis | Slave Address | Model | Power | Lead | Max Speed | Stroke | Brake |
|----|----------|------|------|------|----------|------|------|
| X | 0x01 | CFG8 | 200W | 20mm | 1000mm/s | 50~1100mm | None |
| Y | 0x02 | CFG5 | 100W | 10mm | 500mm/s | 100~500mm | None |
| Z | 0x03 | CFG4 | 100W | 10mm | 500mm/s | 0~100mm | Yes |

#### 3.4.1 Motor Enable Control
- [ ] `enable_motor()` - Enable motor (automatically completes state machine transitions)
- [ ] `disable_motor()` - Disable motor
- [ ] `is_enabled()` - Query enable status
- [ ] `reset_fault()` - Fault reset
- [ ] `emergency_stop()` - Emergency stop

#### 3.4.2 Motion Direction Control
- [ ] `jog_forward(velocity)` - Forward jog/continuous forward rotation
- [ ] `jog_reverse(velocity)` - Reverse jog/continuous reverse rotation
- [ ] `stop()` - Stop motion (decelerate to stop)
- [ ] `quick_stop()` - Quick stop

#### 3.4.3 Operating Mode Setting
- [ ] `set_position_mode()` - Set position mode
- [ ] `set_velocity_mode()` - Set velocity mode
- [ ] `set_torque_mode()` - Set torque mode
- [ ] `set_homing_mode()` - Set homing mode
- [ ] `get_current_mode()` - Get current mode

#### 3.4.4 Position Control
- [ ] `move_absolute(position, velocity, acceleration)` - Absolute position move
- [ ] `move_relative(distance, velocity, acceleration)` - Relative position move
- [ ] `move_to_position(position)` - Move to specified position (using default speed)
- [ ] `get_current_position()` - Get current position
- [ ] `set_position_zero()` - Set current position as zero point
- [ ] `is_in_position()` - Determine whether target position is reached
- [ ] `wait_for_position_reached(timeout)` - Wait for position to be reached

#### 3.4.5 Velocity Control
- [ ] `set_velocity(velocity)` - Set target velocity
- [ ] `set_acceleration(acceleration)` - Set acceleration
- [ ] `set_deceleration(deceleration)` - Set deceleration
- [ ] `get_current_velocity()` - Get current velocity
- [ ] `is_velocity_reached()` - Determine whether target velocity is reached

#### 3.4.6 Torque Control
- [ ] `set_torque(torque)` - Set target torque
- [ ] `set_torque_limit(positive, negative)` - Set torque limits
- [ ] `get_current_torque()` - Get current torque

#### 3.4.7 Homing Control
- [ ] `start_homing(method)` - Start homing
- [ ] `set_homing_method(method)` - Set homing method
- [ ] `set_homing_velocity(high_speed, low_speed)` - Set homing speeds
- [ ] `set_homing_acceleration(acceleration)` - Set homing acceleration
- [ ] `set_home_offset(offset)` - Set home offset
- [ ] `is_homing_completed()` - Determine whether homing is complete
- [ ] `wait_for_homing_done(timeout)` - Wait for homing to complete

#### 3.4.8 Limit Switch Configuration
- [ ] `set_positive_limit_switch(di_number, logic)` - Set positive limit switch
- [ ] `set_negative_limit_switch(di_number, logic)` - Set negative limit switch
- [ ] `set_home_switch(di_number, logic)` - Set home switch
- [ ] `enable_software_limit(min_pos, max_pos)` - Enable software limit
- [ ] `disable_software_limit()` - Disable software limit
- [ ] `get_limit_switch_status()` - Get limit switch status

#### 3.4.9 Digital IO Control
- [ ] `configure_di(di_number, function, logic)` - Configure digital input
- [ ] `configure_do(do_number, function, logic)` - Configure digital output
- [ ] `read_di_status()` - Read all DI states
- [ ] `set_do_output(do_number, state)` - Set DO output
- [ ] `configure_vdi(vdi_number, function, logic)` - Configure virtual input
- [ ] `set_vdi_level(vdi_mask)` - Set virtual input level

#### 3.4.10 Parameter Management
- [ ] `save_parameters()` - Save parameters to EEPROM
- [ ] `restore_factory_defaults()` - Restore factory defaults
- [ ] `set_motor_parameters(rated_current, max_current, ...)` - Set motor parameters
- [ ] `set_control_gains(kp, ki, kd)` - Set control gains

#### 3.4.11 Status Query
- [ ] `get_motor_status()` - Get comprehensive motor status
- [ ] `get_fault_code()` - Get fault code
- [ ] `get_fault_history()` - Get fault history
- [ ] `get_temperature()` - Get motor/drive temperature
- [ ] `get_bus_voltage()` - Get bus voltage
- [ ] `is_fault()` - Determine whether in fault state
- [ ] `is_running()` - Determine whether running

#### 3.4.12 Callbacks and Events
- [ ] `on_position_reached(callback)` - Position reached callback
- [ ] `on_fault_occurred(callback)` - Fault occurred callback
- [ ] `on_homing_completed(callback)` - Homing completed callback
- [ ] `on_limit_triggered(callback)` - Limit triggered callback

### 3.5 Layer 5: Application Layer

#### 3.5.1 Main Window Design

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  NiMotion Servo Motor Control System                             [─][□][×] │
├─────────────────────────────────────────────────────────────────────────────┤
│  [Motor Control]  [Modbus Debug]                                             │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│                          (Tab page content area)                             │
│                                                                             │
├─────────────────────────────────────────────────────────────────────────────┤
│  Status bar: connection status | communication statistics | time            │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Main Window Functions**:
- [ ] Tab switching (Motor Control / Modbus Debug)
- [ ] Status bar showing connection status, communication statistics
- [ ] Window size memory
- [ ] Interface language switching (Chinese/English)

#### 3.5.2 Motor Control Interface

**Overall Layout**:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ ┌─────────────────────────┐  ┌────────────────────────────────────────────┐ │
│ │   Connection Config     │  │         Axis Selection & Status Panel      │ │
│ │  Port/baud/slave addr   │  │  Axis: (○)X (○)Y (●)Z  ← default Z axis   │ │
│ │  [Connect] [Disconnect] │  │   State machine | Enable | Fault | Pos | Vel | Torque │ │
│ └─────────────────────────┘  │  Axis params: CFG4 | 100W | 10mm lead | 500mm/s │ │
│ ┌─────────────────────────┐  └────────────────────────────────────────────┘ │
│ │   Operation Control     │  ┌────────────────────────────────────────────┐ │
│ │                         │  │              Parameter Settings Panel      │ │
│ │  [Enable][Disable][Reset]│ │  ┌──────────────────────────────────────┐  │ │
│ │                         │  │  │  Position | Velocity | Torque | Homing │  │ │
│ │  [Forward ▶] [◀ Reverse]│  │  ├──────────────────────────────────────┤  │ │
│ │                         │  │  │                                      │  │ │
│ │     [■ E-Stop]          │  │  │       (Parameter settings area)      │  │ │
│ │                         │  │  │                                      │  │ │
│ │  Jog speed: [____] rpm  │  │  └──────────────────────────────────────┘  │ │
│ │  (Limit: 500 mm/s)      │  │  [Execute] [Stop]                          │ │
│ └─────────────────────────┘  └────────────────────────────────────────────┘ │
│ ┌───────────────────────────────────────────────────────────────────────────┐│
│ │                           Real-time Monitoring Chart                      ││
│ │  ┌─────────────────────────────────────────────────────────────────────┐ ││
│ │  │ Position ─────────────────────────────────────────────────────────  │ ││
│ │  │ Velocity - - - - - - - - - - - - - - - - - - - - - - - - - - - - -  │ ││
│ │  │ Torque   · · · · · · · · · · · · · · · · · · · · · · · · · · · · ·  │ ││
│ │  └─────────────────────────────────────────────────────────────────────┘ ││
│ │  [Position] [Velocity] [Torque]  Time range: [10s ▼]  [Pause] [Clear]    ││
│ └───────────────────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────────────────┘
```

##### 3.5.2.1 Connection Configuration Panel

| Control | Type | Description |
|------|------|------|
| Port selection | ComboBox | Auto-scans available serial ports, supports refresh |
| Baud rate | ComboBox | 9600/19200/38400/57600/115200/256000/500000/1000000 |
| Slave address | SpinBox | Range 1-247 |
| Axis selection | ComboBox | X axis/Y axis/Z axis (default Z axis) |
| Connect button | Button | Connect/disconnect toggle |
| Connection indicator | LED | Green=connected, red=disconnected, yellow=connecting |

##### 3.5.2.1.1 Axis Selection Panel

```
┌─────────────────────────────────────────────────────────────────────────┐
│  Axis Selection                                                         │
├─────────────────────────────────────────────────────────────────────────┤
│  Current axis:  (○) X   (○) Y   (●) Z    ← Z axis selected by default  │
├─────────────────────────────────────────────────────────────────────────┤
│  Axis parameter info:                                                   │
│  ┌─────────────────────────────────────────────────────────────────────┐│
│  │  Model type:       CFG4                                              ││
│  │  Motor power:      100W + brake                                      ││
│  │  Ball screw lead:  10 mm                                            ││
│  │  Max speed:        500 mm/s                                          ││
│  │  Stroke range:     50 ~ 100 mm                                       ││
│  │  Max load (horizontal): 20 kg                                        ││
│  │  Max load (vertical):   10 kg                                        ││
│  └─────────────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────────────┘
```

**XYG321-A 3-Axis Parameter Table**:

| Parameter | X Axis | Y Axis | Z Axis |
|--------|------|------|------|
| Model type | CFG8 | CFG5 | CFG4 |
| Motor power | 200W | 100W | 100W+brake |
| Ball screw lead | 20 mm | 10 mm | 10 mm |
| Max speed | 1000 mm/s | 500 mm/s | 500 mm/s |
| Stroke range | 50~1100 mm | 100~500 mm | 50~100 mm |
| Positioning accuracy | ±0.02 mm | ±0.015 mm | ±0.01 mm |
| Repeatability | ±0.005 mm | ±0.005 mm | ±0.005 mm |

**Axis Load Capacity Table**:

| Axis | Max load (horizontal mount) | Max load (vertical mount) |
|----|------------------|------------------|
| X axis | 75 kg | 30 kg |
| Y axis | 30 kg | 15 kg |
| Z axis | 20 kg | 10 kg |

**Axis Selection Function Description**:

| Function | Description |
|------|------|
| Switch axis | Switch the target axis to control; interface parameters update automatically |
| Parameter linkage | When switching axes, the axis's default speed limit, limit switch, etc. are loaded automatically |
| Slave address | Each axis can be configured with a different slave address (default: X=1, Y=2, Z=3) |
| Independent status | Each axis's status is displayed and controlled independently |

**Default Slave Address Assignment**:

| Axis | Slave Address | Description |
|----|----------|------|
| X axis | 0x01 | Long-stroke axis |
| Y axis | 0x02 | Medium-stroke axis |
| Z axis | 0x03 | Short-stroke axis (default control) |

##### 3.5.2.2 Status Display Panel

```
┌────────────────────────────────────────────────────────────────┐
│  State machine: [Ready to Switch On]  Enable: [●] Enabled       │
│  Fault:   [●] No fault  Fault code: 0x0000                     │
├────────────────────────────────────────────────────────────────┤
│  Current position: 12345    user units   Target position: 12345 │
│  Current velocity:   500    rpm          Target velocity:   500 │
│  Current torque:     120    (0.1%)       Temp: 45°C  Voltage: 48.2V │
└────────────────────────────────────────────────────────────────┘
```

| Display Item | Update Rate | Description |
|--------|----------|------|
| State machine status | 100ms | Shows the current CiA402 state machine state |
| Enable status | 100ms | LED indicator + text |
| Fault status | 100ms | LED indicator + fault code + fault description |
| Current position | 50ms | Real-time position, user units |
| Current velocity | 50ms | Real-time velocity, rpm |
| Current torque | 50ms | Real-time torque, 0.1% |
| Temperature | 1000ms | Drive temperature |
| Bus voltage | 1000ms | DC bus voltage |

**Status Word (6041h) Bit Definitions**:

| Bit | Name | Value=0 | Value=1 |
|----|------|------|------|
| 0 | Ready to switch on | Not ready | Ready |
| 1 | Switched on | Not powered | Powered on |
| 2 | Operation enabled | Operation disabled | Operation enabled |
| 3 | Fault | No fault | Fault |
| 4 | Voltage enabled | Voltage disabled | Voltage enabled |
| 5 | Quick stop | Quick stop active | Normal |
| 6 | Switch on disabled | Power-on allowed | Power-on disabled |
| 7 | Warning | No warning | Warning |
| 8 | Reserved | - | - |
| 9 | Remote | Local control | Remote control |
| 10 | Target reached | Not reached | Target reached |
| 11 | Internal limit active | No limit | Internal limit active |
| 12 | Operation mode specific | Mode-specific bit | Mode-specific bit |
| 13 | Operation mode specific | Mode-specific bit | Mode-specific bit |
| 14-15 | Reserved | - | - |

**CiA402 State Machine State Parsing**:

| Status Word Value (low 7 bits) | State Name | Description | LED Color |
|------------------|----------|----------|----------|
| 0x00 | Not ready to switch on | Initializing | Gray |
| 0x40 | Switch on disabled | Waiting for power-on command | Yellow |
| 0x21 | Ready to switch on | Ready | Yellow |
| 0x23 | Switched on | Powered on | Yellow |
| 0x27 | Operation enabled | Running | Green |
| 0x07 | Quick stop active | Quick stopping | Orange |
| 0x0F/0x08 | Fault | Fault | Red |

**Bit12-13 Mode-Specific Bit Description**:

| Mode | Bit12 | Bit13 | Description |
|------|-------|-------|------|
| PP (position mode) | Set-point ack | Following error | Set-point acknowledge/following error |
| PV (velocity mode) | Speed=0 | Max slippage | Zero speed/max slippage |
| HM (homing mode) | Homing attained | Homing error | Homing complete/homing error |
| IP (interpolation mode) | IP mode active | - | Interpolation active |
| CSP/CSV/CST | Drive follows cmd | Following error | Follows command/following error |

**Fault Code (603Fh) Definitions**:

| Fault Code | Name | Description | Severity | Auto-Recovery |
|--------|------|----------|----------|----------|
| 0x0000 | No error | No fault | - | - |
| 0x2300 | Overcurrent | Motor overcurrent | Critical | No |
| 0x2311 | Motor overload | Motor overload (I²t) | Warning | Yes |
| 0x2312 | Motor stalling | Motor stall | Critical | No |
| 0x3110 | DC link overvoltage | Bus overvoltage | Critical | Yes |
| 0x3120 | DC link undervoltage | Bus undervoltage | Critical | Yes |
| 0x4210 | Over temperature drive | Drive over temperature | Critical | Yes |
| 0x4220 | Under temperature drive | Drive low temperature | Critical | Yes |
| 0x5113 | Logic supply voltage | Logic power supply voltage abnormal | Critical | No |
| 0x6320 | Parameter error | Parameter setting error | Critical | Yes |
| 0x7121 | Motor blocked | Motor stall protection | Critical | No |
| 0x7301 | Encoder battery low | Encoder battery voltage low | Critical | No |
| 0x7302 | Encoder battery warning | Encoder battery warning | Warning | Yes |
| 0x7303 | Encoder communication | Encoder communication error | Critical | No |
| 0x7304 | Encoder multi-turn error | Multi-turn encoder error | Critical | No |
| 0x7309 | Encoder internal fault | Encoder internal fault | Critical | No |
| 0x7310 | Overspeed | Motor overspeed | Critical | Yes |
| 0x7501 | Communication watchdog | Communication watchdog timeout | Warning | Yes |
| 0x8611 | Following error | Position following error too large | Critical | No |
| 0x8612 | Homing error | Homing error | Critical | No |
| 0x8613 | Software position limit | Software limit triggered | Warning | No |
| 0x8614 | Hardware limit switch | Hardware limit triggered | Warning | No |
| 0xFF01 | STO active | Safe Torque Off active | Critical | No |
| 0xFF05 | STO_1 error | STO1 signal abnormal | Critical | No |
| 0xFF06 | STO_1 enable error | STO1 enable abnormal | Critical | No |
| 0xFF07 | STO_2 error | STO2 signal abnormal | Critical | No |
| 0xFF08 | STO_2 enable error | STO2 enable abnormal | Critical | No |
| 0xFF09 | STO input mismatch | STO input mismatch | Critical | No |

**Fault Display Format**:
```
┌─────────────────────────────────────────────────────────┐
│  Fault Status                                           │
├─────────────────────────────────────────────────────────┤
│  [●] Fault    Fault code: 0x7310                       │
│                                                         │
│  Fault name: Overspeed                                  │
│  Fault description: Motor overspeed                     │
│  Severity: Critical                                     │
│  Recommendation: Check load and speed settings, reduce operating speed │
│                                                         │
│  [Clear Fault]  [View Fault History]                    │
└─────────────────────────────────────────────────────────┘
```

**Fault Handling Recommendation Table**:

| Fault Type | Recommendation |
|----------|----------|
| Overcurrent/overload | 1. Check if the load is too heavy 2. Check for mechanical jamming 3. Reduce acceleration |
| Overvoltage | 1. Check power supply voltage 2. Reduce deceleration 3. Add a braking resistor |
| Undervoltage | 1. Check power supply voltage 2. Check power supply capacity 3. Check wiring |
| Over temperature | 1. Improve heat dissipation 2. Reduce operating load 3. Check ambient temperature |
| Encoder error | 1. Check encoder wiring 2. Replace encoder battery 3. Recalibrate |
| Following error | 1. Reduce operating speed 2. Adjust gain parameters 3. Check mechanical load |
| Limit triggered | 1. Check limit switches 2. Adjust software limit values 3. Check mechanical stroke |
| Communication timeout | 1. Check communication cable 2. Adjust watchdog time 3. Check master program |

##### 3.5.2.3 Operation Control Panel

```
┌─────────────────────────────┐
│  ┌───────┐ ┌───────┐       │
│  │Enable │ │Disable│       │
│  └───────┘ └───────┘       │
│  ┌───────┐ ┌───────┐       │
│  │ Reset │ │Clear Fault│    │
│  └───────┘ └───────┘       │
│ ─────────────────────────── │
│  Jog control:               │
│  ┌─────────┐ ┌─────────┐   │
│  │ ◀ Reverse│ │Forward ▶ │  │
│  └─────────┘ └─────────┘   │
│  Jog speed: [  500  ] rpm   │
│ ─────────────────────────── │
│       ┌─────────────┐       │
│       │  ■ E-Stop   │       │
│       └─────────────┘       │
│       (large red button)    │
└─────────────────────────────┘
```

| Button | Function | Interaction Description |
|------|------|----------|
| Enable | Power on and enable motor | Automatically completes state machine transitions on click |
| Disable | Disable motor | Motor stops and releases |
| Reset | Fault reset | Clears fault status |
| Forward | Forward jog | Rotates while pressed, stops on release (press-and-hold mode) |
| Reverse | Reverse jog | Rotates while pressed, stops on release (press-and-hold mode) |
| E-Stop | Emergency stop | Immediately stops all motion, prominent red button |

##### 3.5.2.4 Parameter Settings Panel - Position Control

```
┌─────────────────────────────────────────────────┐
│  Position Control Mode                           │
├─────────────────────────────────────────────────┤
│  Position type:  (●) Absolute  ( ) Relative      │
│                                                 │
│  Target position: [    10000    ] user units    │
│  Running speed:   [     1000     ] user units/s  │
│  Acceleration:    [     5000     ] user units/s² │
│  Deceleration:    [     5000     ] user units/s² │
│                                                 │
│  Motion profile: (●) Trapezoidal ( ) S-curve    │
│                                                 │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐      │
│  │  Execute │  │   Stop   │  │  Homing  │      │
│  └──────────┘  └──────────┘  └──────────┘      │
└─────────────────────────────────────────────────┘
```

##### 3.5.2.5 Parameter Settings Panel - Velocity Control

```
┌─────────────────────────────────────────────────┐
│  Velocity Control Mode                           │
├─────────────────────────────────────────────────┤
│  Target speed:  [       1000     ] rpm          │
│             ◀──────────●──────────▶             │
│             -3000              3000             │
│                                                 │
│  Accel time:  [        100      ] ms            │
│  Decel time:  [        100      ] ms            │
│                                                 │
│  Speed limit:  Forward [  3000 ] rpm            │
│                Reverse [  3000 ] rpm            │
│                                                 │
│  ┌──────────┐  ┌──────────┐                    │
│  │  Start   │  │   Stop   │                    │
│  └──────────┘  └──────────┘                    │
└─────────────────────────────────────────────────┘
```

##### 3.5.2.6 Parameter Settings Panel - Torque Control

```
┌─────────────────────────────────────────────────┐
│  Torque Control Mode                             │
├─────────────────────────────────────────────────┤
│  Target torque: [        500     ] (0.1%)       │
│             ◀──────────●──────────▶             │
│             -1000              1000             │
│                                                 │
│  Torque limit: Forward [  1000 ] (0.1%)         │
│                Reverse [  1000 ] (0.1%)         │
│                                                 │
│  Speed limit:  Forward [  3000 ] rpm            │
│                Reverse [  3000 ] rpm            │
│                                                 │
│  ┌──────────┐  ┌──────────┐                    │
│  │  Start   │  │   Stop   │                    │
│  └──────────┘  └──────────┘                    │
└─────────────────────────────────────────────────┘
```

##### 3.5.2.7 Parameter Settings Panel - Homing Control

```
┌─────────────────────────────────────────────────┐
│  Homing Control                                  │
├─────────────────────────────────────────────────┤
│  Homing method: [ Method 20: Positive limit+Index ▼] │
│                                                 │
│  Homing speed: High [  10000 ] user units/s     │
│                Low  [   2730 ] user units/s     │
│  Homing accel:      [ 409600 ] user units/s²    │
│  Home offset:       [      0 ] user units       │
│                                                 │
│  Limit switch config:                            │
│  ┌─────────────────────────────────────────┐   │
│  │ Pos limit: DI[1▼] Logic[NC▼]  State: [●] │   │
│  │ Neg limit: DI[2▼] Logic[NC▼]  State: [○] │   │
│  │ Home:      DI[3▼] Logic[NC▼]  State: [○] │   │
│  └─────────────────────────────────────────┘   │
│                                                 │
│  Homing status: [Waiting to start]              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐      │
│  │Start Home│  │Stop Home │  │Set as Zero│     │
│  └──────────┘  └──────────┘  └──────────┘      │
└─────────────────────────────────────────────────┘
```

**Homing Method Options**:
| Method | Description |
|------|------|
| 17 | Negative limit switch |
| 18 | Positive limit switch |
| 19 | Negative limit+Index |
| 20 | Positive limit+Index |
| 33 | Negative direction Index |
| 34 | Positive direction Index |
| 35 | Current position |
| 37 | Blocking homing |

##### 3.5.2.8 Real-time Monitoring Chart

```
┌───────────────────────────────────────────────────────────────────┐
│  ■ Position  ■ Velocity  ■ Torque   Time range: [10s▼] [Pause][Clear]│
├───────────────────────────────────────────────────────────────────┤
│ 15000 ┤                                                           │
│       │            ╭────────────────────                          │
│ 10000 ┤        ╭───╯                                              │
│       │    ╭───╯                                                  │
│  5000 ┤╭───╯                                                      │
│       ├╯                                                          │
│     0 ┼───────┬───────┬───────┬───────┬───────┬───────┬───────┬──│
│       0       2       4       6       8      10      12      14   │
│                              Time (s)                             │
└───────────────────────────────────────────────────────────────────┘
```

| Function | Description |
|------|------|
| Curve selection | Checkboxes to select display of position/velocity/torque curves |
| Time range | Dropdown to select 5s/10s/30s/60s |
| Pause | Pause curve updates for easier observation |
| Clear | Clear historical data and restart recording |
| Zoom | Mouse wheel to zoom, drag to pan |
| Value display | Hover with mouse to show specific values |

#### 3.5.3 Modbus Debug Interface

**Overall Layout**:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ ┌─────────────────────────┐  ┌────────────────────────────────────────────┐ │
│ │   Connection Config     │  │            Quick Operations Panel          │ │
│ │  (same as Motor Control)│  │  [Read Status][Read Pos][Read Vel][Read Fault]│ │
│ └─────────────────────────┘  └────────────────────────────────────────────┘ │
│ ┌───────────────────────────────────────────────────────────────────────────┐│
│ │                            Manual Send Area                               ││
│ │  Slave addr: [  1  ]   Function code: [03-Read Holding Registers ▼]       ││
│ │  Register addr: [ 0380 ] (hex)   Count/Data: [    1    ]                  ││
│ │                                                                          ││
│ │  Frame preview: 01 03 03 80 00 01 84 6E                                  ││
│ │  ┌──────────┐  ┌──────────┐  ┌──────────┐                               ││
│ │  │   Send   │  │Periodic  │  │  Clear   │   Period: [100]ms  [○] Enable ││
│ │  └──────────┘  └──────────┘  └──────────┘                               ││
│ └───────────────────────────────────────────────────────────────────────────┘│
│ ┌───────────────────────────────────────────────────────────────────────────┐│
│ │                            Communication Log                              ││
│ │ ┌─────────────────────────────────────────────────────────────────────┐  ││
│ │ │ Time        Dir    Data                              Parsed          │  ││
│ │ │ 12:30:01.123 TX   01 03 03 80 00 01 84 6E          Read 0380, 1 reg │  ││
│ │ │ 12:30:01.135 RX   01 03 02 00 27 F9 B4             Data: 0x0027     │  ││
│ │ │ 12:30:01.256 TX   01 03 03 C8 00 02 45 B7          Read 03C8, 2 reg │  ││
│ │ │ 12:30:01.268 RX   01 03 04 00 00 27 10 B3 C4       Data: 0x00002710 │  ││
│ │ │ 12:30:01.389 TX   01 06 03 80 00 06 C9 B2          Write 0380=0x0006 │  ││
│ │ │ 12:30:01.401 RX   01 06 03 80 00 06 C9 B2          Write success    │  ││
│ │ └─────────────────────────────────────────────────────────────────────┘  ││
│ │ [Auto-scroll] [Show timestamp] [Show parsed]  [Export log] [Clear log]    ││
│ └───────────────────────────────────────────────────────────────────────────┘│
│ ┌───────────────────────────────────────────────────────────────────────────┐│
│ │  Comm stats:  Sent: 1234  Received: 1234  Errors: 0  Timeouts: 2  Success: 99.8% ││
│ └───────────────────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────────────────┘
```

##### 3.5.3.1 Manual Send Area

| Control | Type | Description |
|------|------|------|
| Slave address | SpinBox | 1-247, 0 for broadcast |
| Function code | ComboBox | 03/04/06/10 |
| Register address | LineEdit | Hexadecimal input, auto zero-padded |
| Count/Data | LineEdit | Read count or write data |
| Frame preview | Label | Displays the complete frame to be sent in real time |
| Send button | Button | Send a single request |
| Periodic send | CheckBox + SpinBox | Periodic sending with configurable interval |

**Function Code Options**:
| Function Code | Name | Parameter Description |
|--------|------|----------|
| 03 | Read holding registers | Count = number of registers to read |
| 04 | Read input registers | Count = number of registers to read |
| 06 | Write single register | Data = value to write (16-bit) |
| 10 | Write multiple registers | Data = values to write (space-separated) |

##### 3.5.3.2 Quick Operations Panel

```
┌────────────────────────────────────────────────────────────────────┐
│  Common register quick read:                                       │
│  ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐           │
│  │Control │ │Status  │ │Op Mode │ │Cur Pos │ │Cur Vel │          │
│  │ Word   │ │ Word   │ │        │ │        │ │        │           │
│  │ 0380h  │ │ 0381h  │ │ 03C2h  │ │ 03C8h  │ │ 03D5h  │           │
│  │ [Read] │ │ [Read] │ │ [Read] │ │ [Read] │ │ [Read] │           │
│  │ 0x0027 │ │ 0x0237 │ │ 0x01   │ │ 12345  │ │ 500    │           │
│  └────────┘ └────────┘ └────────┘ └────────┘ └────────┘           │
│                                                                    │
│  Common register quick write:                                      │
│  Control word write: [    ] [Shutdown] [Switch On] [Enable] [Quick Stop] │
│  Operation mode:   [ PP ▼] [Set]                                  │
└────────────────────────────────────────────────────────────────────┘
```

##### 3.5.3.3 Register Browser (Optional Feature)

```
┌────────────────────────────────────────────────────────────────────┐
│  Register Browser                                    [Refresh][Export]│
├────────────────────────────────────────────────────────────────────┤
│  Group: [All▼]  Search: [____________] [Search]                   │
├──────────┬──────────┬────────────────────┬────────┬────────────────┤
│  Address │  Name    │  Description       │  Value │  Actions       │
├──────────┼──────────┼────────────────────┼────────┼────────────────┤
│  0380h   │Control Wd│ Control Word       │ 0x0027 │ [Read][Write]  │
│  0381h   │Status Wd │ Status Word        │ 0x0237 │ [Read]         │
│  03C2h   │Op Mode   │ Operation Mode     │ 0x01   │ [Read][Write]  │
│  03C8h   │Actual Pos│ Position Actual    │ 12345  │ [Read]         │
│  03D5h   │Actual Vel│ Velocity Actual    │ 500    │ [Read]         │
│  03DBh   │Target Tq │ Target Torque      │ 100    │ [Read][Write]  │
│  ...     │ ...      │ ...                │ ...    │ ...            │
└──────────┴──────────┴────────────────────┴────────┴────────────────┘
```

##### 3.5.3.4 Communication Log Format

| Column | Description | Example |
|-----|------|------|
| Time | Millisecond-precision timestamp | 12:30:01.123 |
| Direction | TX=send, RX=receive, ERR=error | TX |
| Data | Hexadecimal raw data | 01 03 03 80 00 01 84 6E |
| Parsed | Frame content parsing | Read 0380h, 1 register |

**Log Color Coding**:
- TX (send): Blue
- RX (receive): Green
- ERR (error): Red
- TIMEOUT: Orange

#### 3.5.4 Interface Interaction Flows

##### 3.5.4.1 Motor Enable Flow

```
User clicks [Enable] button
    │
    ▼
Check connection status ──No──▶ Prompt "Please connect device first"
    │Yes
    ▼
Check fault status ──Yes──▶ Prompt "Please clear fault first"
    │No
    ▼
Call motor.enable()
    │
    ▼
Show enable progress
    │
    ▼
Update status display
    │
    ▼
Enable success/failure prompt
```

##### 3.5.4.2 Position Motion Flow

```
User enters target position, speed, acceleration
    │
    ▼
Click [Execute] button
    │
    ▼
Parameter validity check ──No──▶ Prompt parameter error
    │Yes
    ▼
Check enable status ──No──▶ Prompt "Please enable motor first"
    │Yes
    ▼
Call motor.move_absolute() or move_relative()
    │
    ▼
Update position curve in real time
    │
    ▼
Prompt completion when position reached
```

#### 3.5.5 Interface State Management

| State | Available Operations | Disabled Operations |
|------|----------|----------|
| Disconnected | Connect | All control operations |
| Connected, not enabled | Disconnect, enable, reset, read status | Motion control |
| Enabled | All operations | - |
| Fault state | Disconnect, reset, read status | Motion control, enable |
| Moving | Stop, e-stop | New motion commands |

#### 3.5.6 Keyboard Shortcuts

| Shortcut | Function |
|--------|------|
| F5 | Refresh/reconnect |
| F6 | Enable motor |
| F7 | Disable motor |
| F8 | Fault reset |
| Space | Emergency stop |
| Ctrl+S | Save parameters |
| Ctrl+L | Clear log |
| Ctrl+E | Export log |

#### 3.5.7 Interface Visual Design Standards

##### 3.5.7.1 Font Standards

**Font Selection Principles**:
- Prefer system default fonts to ensure cross-platform compatibility
- Use sans-serif fonts for Chinese to improve on-screen readability
- Use monospace fonts for numeric displays for easy alignment and reading

**Recommended Fonts**:

| Platform | Chinese Font | English/Numeric Font | Monospace Font |
|------|----------|---------------|----------|
| Windows | Microsoft YaHei UI | Segoe UI | Consolas |
| macOS | PingFang SC | SF Pro | SF Mono |
| Linux | Noto Sans CJK SC | Noto Sans | Noto Sans Mono |
| Fallback | Source Han Sans | Roboto | Source Code Pro |

**Font Size Standards**:

| Element Type | Size (pt) | Weight | Line Height | Usage |
|----------|-----------|------|------|------|
| Window title | 14 | Bold | 1.4 | Main window title bar |
| Panel title | 12 | Semi-Bold | 1.4 | GroupBox title |
| Body label | 10 | Regular | 1.5 | Normal label text |
| Input field text | 10 | Regular | 1.4 | Text inside input controls |
| Button text | 10 | Medium | 1.2 | Button text |
| Numeric display | 14 | Medium | 1.2 | Position/velocity/torque values |
| Large numeric display | 18 | Bold | 1.2 | Important status values |
| Status bar | 9 | Regular | 1.4 | Bottom status bar |
| Log text | 9 | Regular | 1.3 | Communication log (monospace) |
| Hint text | 9 | Regular | 1.4 | Secondary hint information |

**Font Style Example**:

```
┌─────────────────────────────────────────────────────────────┐
│  Motor Control Panel             ← 12pt Semi-Bold panel title │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Current position: ← 10pt Regular  12345.00 ← 14pt Medium value │
│  Current velocity:                    500.0  rpm            │
│                                                             │
│  Target position: [  10000  ] ← 10pt Regular input field   │
│                                                             │
│  ┌──────────┐                                               │
│  │ Execute  │ ← 10pt Medium button                          │
│  └──────────┘                                               │
│                                                             │
│  Hint: Please enable motor first ← 9pt Regular gray hint    │
└─────────────────────────────────────────────────────────────┘
```

##### 3.5.7.2 Color Standards

**Theme Palette**:

| Color Name | Value (Hex) | RGB | Usage |
|----------|------------|-----|------|
| Primary | #1976D2 | 25, 118, 210 | Primary buttons, selected state |
| Primary-light | #BBDEFB | 187, 222, 251 | Hover background, selected background |
| Primary-dark | #0D47A1 | 13, 71, 161 | Pressed state |
| Success | #4CAF50 | 76, 175, 80 | Enabled state, connection success |
| Warning | #FF9800 | 255, 152, 0 | Warning state, quick stop |
| Error | #F44336 | 244, 67, 54 | Fault state, e-stop button |
| Info | #2196F3 | 33, 150, 243 | Informational messages |

**Text Colors**:

| Usage | Value | Description |
|------|------|------|
| Primary text | #212121 | Titles, important labels |
| Secondary text | #757575 | Descriptions, hint information |
| Disabled text | #BDBDBD | Text in disabled state |
| Link text | #1976D2 | Clickable links |
| Error text | #D32F2F | Error prompts |
| Numeric text | #263238 | Numeric display |

**Background Colors**:

| Usage | Value | Description |
|------|------|------|
| Window background | #FAFAFA | Main window background |
| Panel background | #FFFFFF | Content panel background |
| Input field background | #FFFFFF | Input control background |
| Disabled background | #EEEEEE | Disabled control background |
| Hover background | #E3F2FD | Mouse hover |
| Selected background | #BBDEFB | Selected state |

**Status Indicator Colors**:

| State | LED Color | Background | Border |
|------|----------|--------|--------|
| Normal/enabled | #4CAF50 (green) | #E8F5E9 | #A5D6A7 |
| Warning | #FF9800 (orange) | #FFF3E0 | #FFCC80 |
| Fault/error | #F44336 (red) | #FFEBEE | #EF9A9A |
| Disabled/disconnected | #9E9E9E (gray) | #F5F5F5 | #E0E0E0 |
| Running | #2196F3 (blue) | #E3F2FD | #90CAF9 |

##### 3.5.7.3 Spacing and Layout Standards

**Spacing Unit**: Based on a 4px base unit

| Spacing Type | Size | Usage |
|----------|------|------|
| xs | 4px | Compact element spacing |
| sm | 8px | Related element spacing |
| md | 16px | Spacing within a group |
| lg | 24px | Spacing between groups |
| xl | 32px | Spacing between areas |

**Control Sizes**:

| Control Type | Height | Min Width | Padding |
|----------|------|----------|--------|
| Button (normal) | 32px | 80px | 12px 16px |
| Button (large) | 40px | 100px | 12px 24px |
| E-stop button | 60px | 120px | 16px 32px |
| Input field | 28px | 80px | 4px 8px |
| Dropdown | 28px | 100px | 4px 8px |
| Checkbox | 20px | - | - |
| Slider | 24px | 120px | - |

**Layout Spacing**:

```
┌─ Window margin: 16px ────────────────────────────────────────┐
│  ┌─ Panel ─────────────────────────────────────────────────┐ │
│  │  Panel padding: 12px                                     │ │
│  │                                                          │ │
│  │  Label  [Input]     ← Label to input spacing: 8px        │ │
│  │                     ← Row spacing: 12px                  │ │
│  │  Label  [Input]                                          │ │
│  │                     ← Spacing above button group: 16px   │ │
│  │  [Button1] [Button2] ← Button spacing: 8px               │ │
│  │                                                          │ │
│  └──────────────────────────────────────────────────────────┘ │
│                        ← Panel spacing: 16px                  │
│  ┌─ Panel ─────────────────────────────────────────────────┐ │
│  │  ...                                                     │ │
│  └──────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────┘
```

##### 3.5.7.4 Control Styles

**Button Styles**:

```css
/* Primary button */
QPushButton#primary {
    background-color: #1976D2;
    color: white;
    border: none;
    border-radius: 4px;
    padding: 8px 16px;
    font-weight: 500;
}

QPushButton#primary:hover {
    background-color: #1565C0;
}

QPushButton#primary:pressed {
    background-color: #0D47A1;
}

/* E-stop button */
QPushButton#emergency {
    background-color: #F44336;
    color: white;
    border: 2px solid #D32F2F;
    border-radius: 8px;
    font-size: 14pt;
    font-weight: bold;
}
```

**Input Field Styles**:

```css
QLineEdit, QSpinBox, QDoubleSpinBox {
    border: 1px solid #BDBDBD;
    border-radius: 4px;
    padding: 4px 8px;
    background-color: white;
}

QLineEdit:focus, QSpinBox:focus {
    border-color: #1976D2;
    border-width: 2px;
}

QLineEdit:disabled {
    background-color: #EEEEEE;
    color: #9E9E9E;
}
```

**Numeric Display Styles**:

```css
QLabel#value {
    font-family: 'Consolas', 'SF Mono', monospace;
    font-size: 14pt;
    font-weight: 500;
    color: #263238;
    padding: 4px 8px;
    background-color: #F5F5F5;
    border-radius: 4px;
}

QLabel#value-large {
    font-size: 18pt;
    font-weight: bold;
}
```

##### 3.5.7.5 Responsive Design

**Minimum Window Size**: 1024 × 768 px

**Recommended Window Size**: 1280 × 800 px

**Adaptive Rules**:

| Window Width | Layout Adjustment |
|----------|----------|
| < 1024px | Show scrollbars |
| 1024-1280px | Standard layout |
| 1280-1600px | Chart area expands |
| > 1600px | Panel width fixed, chart area expands |

##### 3.5.7.6 Accessibility Design

- All interactive elements support keyboard navigation (Tab key)
- Important operation buttons have sufficient click areas (minimum 44×44 px)
- Color contrast meets WCAG 2.1 AA standard
- State changes do not rely solely on color; text/icon indicators are also provided
- Supports system high-contrast mode

---

## 4. Non-functional Requirements

### 4.1 Testability
- Service module supports headless mode operation
- Provides a unit testing framework
- Supports simulated serial port testing
- Provides test cases and test scripts

### 4.2 Extensibility
- Modular design for easy addition of new features
- Supports multi-motor control extension
- Supports new operating mode extensions

### 4.3 Maintainability
- Clear code structure
- Comprehensive code comments
- Logging functionality
- Exception handling mechanism

### 4.4 Performance Requirements
| Metric | Requirement |
|------|------|
| Communication response time | < 100ms |
| Status refresh rate | ≥ 10Hz |
| Interface response time | < 200ms |

---

## 5. Directory Structure

```
servo_motor_control/
├── servo_service/              # Service module (Layer 1-4)
│   ├── __init__.py
│   ├── serial_comm/            # Layer 1: serial communication
│   │   ├── __init__.py
│   │   ├── serial_port.py      # Serial operation class
│   │   └── port_scanner.py     # Port scanning
│   ├── modbus_rtu/             # Layer 2: Modbus protocol
│   │   ├── __init__.py
│   │   ├── modbus_client.py    # Modbus client
│   │   ├── frame_builder.py    # Frame construction
│   │   ├── frame_parser.py     # Frame parsing
│   │   └── crc.py              # CRC check
│   ├── motor_control/          # Layer 3: low-level motor control
│   │   ├── __init__.py
│   │   ├── motor_controller.py # Low-level motor controller
│   │   ├── state_machine.py    # CiA402 state machine management
│   │   ├── registers.py        # Register address definitions
│   │   └── constants.py        # Constant definitions
│   ├── high_level_api/         # Layer 4: high-level API
│   │   ├── __init__.py
│   │   ├── motor.py            # Motor high-level API class
│   │   ├── axis_config.py      # Axis configuration definition (XYG321-A)
│   │   ├── motion.py           # Motion control (position/velocity/torque)
│   │   ├── homing.py           # Homing control
│   │   ├── io_control.py       # IO configuration and control
│   │   ├── limits.py           # Limit switch configuration
│   │   ├── parameters.py       # Parameter management
│   │   ├── brake.py            # Brake control (Z axis)
│   │   └── events.py           # Events and callbacks
│   └── service.py              # Unified service interface
├── app/                        # Layer 5: application layer
│   ├── __init__.py
│   ├── main.py                 # Main program entry
│   ├── main_window.py          # Main window
│   ├── views/                  # Interface views
│   │   ├── __init__.py
│   │   ├── motor_control_view.py    # Motor control interface
│   │   └── modbus_debug_view.py     # Modbus debug interface
│   ├── widgets/                # Custom controls
│   │   ├── __init__.py
│   │   ├── serial_config.py    # Serial configuration control
│   │   ├── axis_selector.py    # Axis selection control (X/Y/Z)
│   │   ├── axis_info_panel.py  # Axis parameter info panel
│   │   ├── status_panel.py     # Status panel
│   │   ├── jog_panel.py        # Jog control panel
│   │   ├── position_panel.py   # Position control panel
│   │   ├── velocity_panel.py   # Velocity control panel
│   │   ├── homing_panel.py     # Homing control panel
│   │   └── plot_widget.py      # Curve plotting control
│   └── resources/              # Resource files
│       ├── icons/
│       └── styles/
├── tests/                      # Test code
│   ├── __init__.py
│   ├── test_serial_comm.py
│   ├── test_modbus_rtu.py
│   ├── test_motor_control.py
│   ├── test_high_level_api.py  # High-level API tests
│   └── test_headless.py        # Headless mode tests
├── docs/                       # Documentation
│   ├── requirements.md         # Requirements document
│   ├── api_reference.md        # API reference
│   └── user_guide.md           # User guide
├── examples/                   # Example code
│   ├── headless_example.py     # Headless usage example
│   ├── motion_example.py       # Motion control example
│   ├── homing_example.py       # Homing example
│   ├── multi_axis_example.py   # Multi-axis control example (XYG321-A)
│   ├── z_axis_brake_example.py # Z-axis brake control example
│   └── integration_example.py  # Integration example
├── requirements.txt            # Python dependencies
├── setup.py                    # Installation script
└── README.md                   # Project description
```

---

## 6. API Design

### 6.1 Layer 4 High-level API

```python
class Motor:
    """Motor high-level control API class"""

    def __init__(self, service: ServoService, axis: Axis = Axis.Z,
                 slave_id: int = None):
        """
        Initialize a motor control instance

        Args:
            service: ServoService instance
            axis: Axis type (default Z axis)
            slave_id: Slave address (defaults to the address in the axis config)
        """
        pass

    # ==================== Axis Configuration ====================
    def get_axis(self) -> Axis:
        """Get the current axis type"""
        pass

    def get_axis_config(self) -> AxisConfig:
        """Get the current axis configuration parameters"""
        pass

    def get_max_velocity(self) -> float:
        """Get the maximum speed of the current axis (mm/s)"""
        pass

    def get_stroke_range(self) -> Tuple[float, float]:
        """Get the stroke range of the current axis (min, max) mm"""
        pass

    def get_ball_screw_lead(self) -> float:
        """Get the ball screw lead (mm)"""
        pass

    def has_brake(self) -> bool:
        """Determine whether the current axis has a brake"""
        pass

    def release_brake(self) -> bool:
        """Release the brake (Z axis only)"""
        pass

    def engage_brake(self) -> bool:
        """Engage the brake (Z axis only)"""
        pass

    # ==================== Enable Control ====================
    def enable(self) -> bool:
        """Enable the motor (automatically completes CiA402 state machine transitions)"""
        pass

    def disable(self) -> bool:
        """Disable the motor"""
        pass

    def is_enabled(self) -> bool:
        """Query enable status"""
        pass

    def reset_fault(self) -> bool:
        """Fault reset"""
        pass

    def emergency_stop(self) -> bool:
        """Emergency stop"""
        pass

    # ==================== Motion Direction Control ====================
    def jog_forward(self, velocity: int) -> bool:
        """
        Forward jog/continuous forward rotation

        Args:
            velocity: Speed (rpm)
        """
        pass

    def jog_reverse(self, velocity: int) -> bool:
        """
        Reverse jog/continuous reverse rotation

        Args:
            velocity: Speed (rpm), positive value
        """
        pass

    def stop(self) -> bool:
        """Stop motion (decelerate to stop)"""
        pass

    def quick_stop(self) -> bool:
        """Quick stop"""
        pass

    # ==================== Operating Mode ====================
    def set_position_mode(self) -> bool:
        """Set to position mode (Profile Position)"""
        pass

    def set_velocity_mode(self) -> bool:
        """Set to velocity mode (Profile Velocity)"""
        pass

    def set_torque_mode(self) -> bool:
        """Set to torque mode (Profile Torque)"""
        pass

    def set_homing_mode(self) -> bool:
        """Set to homing mode"""
        pass

    def get_current_mode(self) -> OperationMode:
        """Get the current operating mode"""
        pass

    # ==================== Position Control ====================
    def move_absolute(self, position: int, velocity: int = None,
                      acceleration: int = None) -> bool:
        """
        Absolute position move

        Args:
            position: Target position (user units)
            velocity: Speed (user units/s), None uses the default value
            acceleration: Acceleration (user units/s²), None uses the default value
        """
        pass

    def move_relative(self, distance: int, velocity: int = None,
                      acceleration: int = None) -> bool:
        """
        Relative position move

        Args:
            distance: Distance to move (user units), positive = forward, negative = reverse
            velocity: Speed (user units/s)
            acceleration: Acceleration (user units/s²)
        """
        pass

    def get_current_position(self) -> int:
        """Get the current position (user units)"""
        pass

    def set_position_zero(self) -> bool:
        """Set the current position as the zero point"""
        pass

    def is_in_position(self) -> bool:
        """Determine whether the target position is reached"""
        pass

    def wait_for_position_reached(self, timeout: float = 30.0) -> bool:
        """
        Wait for the position to be reached

        Args:
            timeout: Timeout (seconds)

        Returns:
            True if reached, False if timed out
        """
        pass

    # ==================== Velocity Control ====================
    def set_velocity(self, velocity: int) -> bool:
        """
        Set the target velocity

        Args:
            velocity: Target velocity (rpm), positive = forward, negative = reverse
        """
        pass

    def set_acceleration(self, acceleration: int) -> bool:
        """Set acceleration (ms, time required to accelerate from 0 to 1000rpm)"""
        pass

    def set_deceleration(self, deceleration: int) -> bool:
        """Set deceleration (ms)"""
        pass

    def get_current_velocity(self) -> int:
        """Get the current velocity (rpm)"""
        pass

    # ==================== Torque Control ====================
    def set_torque(self, torque: int) -> bool:
        """
        Set the target torque

        Args:
            torque: Target torque (0.1% of rated torque)
        """
        pass

    def set_torque_limit(self, positive: int, negative: int) -> bool:
        """
        Set torque limits

        Args:
            positive: Positive torque limit (0.1%)
            negative: Negative torque limit (0.1%)
        """
        pass

    def get_current_torque(self) -> int:
        """Get the current torque (0.1%)"""
        pass

    # ==================== Homing Control ====================
    def start_homing(self, method: int = 20) -> bool:
        """
        Start homing

        Args:
            method: Homing method (17-45)
        """
        pass

    def set_homing_velocity(self, high_speed: int, low_speed: int) -> bool:
        """
        Set homing speeds

        Args:
            high_speed: High speed to find the switch (user units/s)
            low_speed: Low speed to find the zero point (user units/s)
        """
        pass

    def set_homing_acceleration(self, acceleration: int) -> bool:
        """Set homing acceleration"""
        pass

    def set_home_offset(self, offset: int) -> bool:
        """Set home offset"""
        pass

    def is_homing_completed(self) -> bool:
        """Determine whether homing is complete"""
        pass

    def wait_for_homing_done(self, timeout: float = 60.0) -> bool:
        """Wait for homing to complete"""
        pass

    # ==================== Limit Switch Configuration ====================
    def set_positive_limit_switch(self, di_number: int, logic: int = 0) -> bool:
        """
        Set the positive limit switch

        Args:
            di_number: DI port number (1-3)
            logic: Logic (0=normally closed, 1=normally open)
        """
        pass

    def set_negative_limit_switch(self, di_number: int, logic: int = 0) -> bool:
        """Set the negative limit switch"""
        pass

    def set_home_switch(self, di_number: int, logic: int = 0) -> bool:
        """Set the home switch"""
        pass

    def enable_software_limit(self, min_pos: int, max_pos: int) -> bool:
        """Enable software limit"""
        pass

    def disable_software_limit(self) -> bool:
        """Disable software limit"""
        pass

    def get_limit_switch_status(self) -> Dict[str, bool]:
        """Get limit switch status"""
        pass

    # ==================== Status Query ====================
    def get_status(self) -> MotorStatus:
        """Get comprehensive motor status"""
        pass

    def get_fault_code(self) -> int:
        """Get the current fault code"""
        pass

    def get_fault_history(self) -> List[int]:
        """Get fault history (most recent 16 entries)"""
        pass

    def get_temperature(self) -> int:
        """Get the drive temperature (°C)"""
        pass

    def get_bus_voltage(self) -> float:
        """Get the bus voltage (V)"""
        pass

    def is_fault(self) -> bool:
        """Determine whether in fault state"""
        pass

    def is_running(self) -> bool:
        """Determine whether the motor is running"""
        pass

    # ==================== Parameter Management ====================
    def save_parameters(self) -> bool:
        """Save parameters to EEPROM"""
        pass

    def restore_factory_defaults(self) -> bool:
        """Restore factory defaults"""
        pass

    # ==================== Callbacks and Events ====================
    def on_position_reached(self, callback: Callable) -> None:
        """Register a position reached callback"""
        pass

    def on_fault_occurred(self, callback: Callable[[int], None]) -> None:
        """Register a fault occurred callback"""
        pass

    def on_homing_completed(self, callback: Callable) -> None:
        """Register a homing completed callback"""
        pass

    def on_limit_triggered(self, callback: Callable[[str], None]) -> None:
        """Register a limit triggered callback"""
        pass
```

### 6.2 Service Module Unified Interface

```python
class ServoService:
    """Servo motor service class - low-level unified interface"""

    # Connection management
    def connect(self, port: str, baudrate: int = 115200) -> bool
    def disconnect(self) -> None
    def is_connected(self) -> bool

    # Modbus low-level operations
    def read_registers(self, slave_id: int, address: int, count: int) -> List[int]
    def write_register(self, slave_id: int, address: int, value: int) -> bool
    def write_registers(self, slave_id: int, address: int, values: List[int]) -> bool

    # Get high-level motor API (by slave address)
    def get_motor(self, slave_id: int = 1) -> Motor:
        """Get the Motor high-level API instance for the specified slave"""
        pass

    # Get high-level motor API (by axis type)
    def get_motor_by_axis(self, axis: Axis = Axis.Z) -> Motor:
        """
        Get the Motor high-level API instance for the specified axis

        Args:
            axis: Axis type (default Z axis)

        Returns:
            The Motor instance for that axis (using the default slave address from the axis config)
        """
        pass

    # Get all axes
    def get_all_motors(self) -> Dict[Axis, Motor]:
        """Get Motor instances for all axes"""
        pass

    # Get axis configuration
    def get_axis_config(self, axis: Axis) -> AxisConfig:
        """Get the configuration parameters for the specified axis"""
        pass
```

### 6.3 Headless Mode Usage Examples

#### 6.3.1 Single-Axis Control Example (Z axis default)

```python
from servo_service import ServoService
from servo_service.high_level_api import Axis

# Create a service instance
service = ServoService()

# Connect to the motor
service.connect('/dev/ttyUSB0', 115200)

# Get the Z-axis motor (default)
motor_z = service.get_motor_by_axis(Axis.Z)  # or service.get_motor_by_axis() defaults to Z axis

# View axis configuration
config = motor_z.get_axis_config()
print(f"Axis: {config.axis.value}")
print(f"Model: {config.model}")
print(f"Max speed: {config.max_velocity} mm/s")
print(f"Stroke range: {config.stroke_min} ~ {config.stroke_max} mm")
print(f"Has brake: {config.has_brake}")

# Enable the motor (Z axis has a brake, which is released automatically)
motor_z.enable()

# Set position mode and move
motor_z.set_position_mode()
motor_z.move_absolute(position=10000, velocity=1000, acceleration=5000)

# Wait for arrival
if motor_z.wait_for_position_reached(timeout=10.0):
    print("Position reached!")

# Forward jog
motor_z.jog_forward(velocity=500)
time.sleep(2)
motor_z.stop()

# Homing operation
motor_z.set_homing_mode()
motor_z.set_positive_limit_switch(di_number=1, logic=0)
motor_z.set_negative_limit_switch(di_number=2, logic=0)
motor_z.set_home_switch(di_number=3, logic=0)
motor_z.start_homing(method=20)
motor_z.wait_for_homing_done(timeout=60.0)

# Read status
status = motor_z.get_status()
print(f"Position: {status.position}, Velocity: {status.velocity}")
print(f"Temperature: {motor_z.get_temperature()}°C")
print(f"Bus Voltage: {motor_z.get_bus_voltage()}V")

# Save parameters and disconnect
motor_z.save_parameters()
motor_z.disable()  # Disabling the Z axis automatically engages the brake
service.disconnect()
```

#### 6.3.2 Multi-Axis Control Example

```python
from servo_service import ServoService
from servo_service.high_level_api import Axis

# Create a service instance and connect
service = ServoService()
service.connect('/dev/ttyUSB0', 115200)

# Get all axes
motor_x = service.get_motor_by_axis(Axis.X)  # slave address 1
motor_y = service.get_motor_by_axis(Axis.Y)  # slave address 2
motor_z = service.get_motor_by_axis(Axis.Z)  # slave address 3

# Or get all axes at once
motors = service.get_all_motors()  # {Axis.X: motor_x, Axis.Y: motor_y, Axis.Z: motor_z}

# Enable all axes
for axis, motor in motors.items():
    config = motor.get_axis_config()
    print(f"Enabling {axis.value} axis (slave {config.slave_id})...")
    motor.enable()

# Move each axis to a specified position (considering each axis's stroke limits)
motor_x.set_position_mode()
motor_x.move_absolute(position=500, velocity=800)  # X axis max 1000mm/s

motor_y.set_position_mode()
motor_y.move_absolute(position=200, velocity=400)  # Y axis max 500mm/s

motor_z.set_position_mode()
motor_z.move_absolute(position=50, velocity=300)   # Z axis max 500mm/s

# Wait for all axes to reach position
for axis, motor in motors.items():
    motor.wait_for_position_reached(timeout=30.0)
    print(f"{axis.value} axis in position")

# Read the status of each axis
for axis, motor in motors.items():
    config = motor.get_axis_config()
    pos = motor.get_current_position()
    print(f"{axis.value} axis position: {pos} (stroke range: {config.stroke_min}~{config.stroke_max} mm)")

# Disable all axes
for motor in motors.values():
    motor.disable()

service.disconnect()
```

#### 6.3.3 Z-Axis Brake Control Example

```python
from servo_service import ServoService
from servo_service.high_level_api import Axis

service = ServoService()
service.connect('/dev/ttyUSB0', 115200)

# Get the Z axis
motor_z = service.get_motor_by_axis(Axis.Z)

# Check whether it has a brake
if motor_z.has_brake():
    print("Z axis is equipped with a brake")

    # Brake is released automatically on enable
    motor_z.enable()

    # Perform a positioning operation
    motor_z.set_position_mode()
    motor_z.move_absolute(position=80, velocity=200)
    motor_z.wait_for_position_reached()

    # Manually engage the brake (without disabling)
    motor_z.engage_brake()
    print("Brake engaged, motor remains enabled")

    # Manually release the brake
    motor_z.release_brake()
    print("Brake released")

    # Disable (brake engages automatically)
    motor_z.disable()
    print("Motor disabled, brake engaged automatically")

service.disconnect()
```

### 6.4 Data Type Definitions

```python
from dataclasses import dataclass
from enum import IntEnum

class OperationMode(IntEnum):
    """Operating mode"""
    PROFILE_POSITION = 0x01
    VELOCITY_MODE = 0x02
    PROFILE_VELOCITY = 0x03
    PROFILE_TORQUE = 0x04
    HOMING = 0x06
    INTERPOLATION = 0x07
    CSP = 0x08
    CSV = 0x09
    CST = 0x0A

class DIFunction(IntEnum):
    """Digital input function"""
    UNDEFINED = 0
    MOTOR_ENABLE = 1
    ALARM_RESET = 2
    POSITIVE_LIMIT = 14
    NEGATIVE_LIMIT = 15
    STEP_ENABLE = 20
    MULTI_SEGMENT_ENABLE = 28
    HOME_SWITCH = 31
    SET_ORIGIN = 33

class DILogic(IntEnum):
    """Digital input logic"""
    ACTIVE_LOW = 0
    ACTIVE_HIGH = 1
    RISING_EDGE = 2
    FALLING_EDGE = 3
    BOTH_EDGES = 4

class Axis(Enum):
    """Axis type"""
    X = "X"
    Y = "Y"
    Z = "Z"

@dataclass
class AxisConfig:
    """Axis configuration parameters"""
    axis: Axis                    # Axis type
    model: str                    # Model (CFG4/CFG5/CFG8)
    motor_power: int              # Motor power (W)
    has_brake: bool               # Whether it has a brake
    ball_screw_lead: float        # Ball screw lead (mm)
    max_velocity: float           # Max speed (mm/s)
    stroke_min: float             # Minimum stroke (mm)
    stroke_max: float             # Maximum stroke (mm)
    positioning_accuracy: float   # Positioning accuracy (mm)
    repeat_accuracy: float        # Repeatability (mm)
    max_payload_horizontal: float # Max horizontal load (kg)
    max_payload_vertical: float   # Max vertical load (kg)
    slave_id: int                 # Default slave address

# Predefined axis configurations (XYG321-A)
AXIS_CONFIGS = {
    Axis.X: AxisConfig(
        axis=Axis.X,
        model="CFG8",
        motor_power=200,
        has_brake=False,
        ball_screw_lead=20.0,
        max_velocity=1000.0,
        stroke_min=50.0,
        stroke_max=1100.0,
        positioning_accuracy=0.02,
        repeat_accuracy=0.005,
        max_payload_horizontal=75.0,
        max_payload_vertical=30.0,
        slave_id=1
    ),
    Axis.Y: AxisConfig(
        axis=Axis.Y,
        model="CFG5",
        motor_power=100,
        has_brake=False,
        ball_screw_lead=10.0,
        max_velocity=500.0,
        stroke_min=100.0,
        stroke_max=500.0,
        positioning_accuracy=0.015,
        repeat_accuracy=0.005,
        max_payload_horizontal=30.0,
        max_payload_vertical=15.0,
        slave_id=2
    ),
    Axis.Z: AxisConfig(
        axis=Axis.Z,
        model="CFG4",
        motor_power=100,
        has_brake=True,  # Z axis has a brake
        ball_screw_lead=10.0,
        max_velocity=500.0,
        stroke_min=50.0,
        stroke_max=100.0,
        positioning_accuracy=0.01,
        repeat_accuracy=0.005,
        max_payload_horizontal=20.0,
        max_payload_vertical=10.0,
        slave_id=3
    ),
}

@dataclass
class MotorStatus:
    """Motor status"""
    enabled: bool           # Enable status
    fault: bool             # Fault status
    running: bool           # Running status
    in_position: bool       # In-position status
    homing_done: bool       # Homing complete
    position: int           # Current position
    velocity: int           # Current velocity
    torque: int             # Current torque
    state_machine: int      # State machine status
    fault_code: int         # Fault code
```

---

## 7. Dependencies

### 7.1 Python Packages

```
pyqt5>=5.15.0
pyserial>=3.5
pyqtgraph>=0.12.0      # Real-time curve plotting
numpy>=1.20.0          # Data processing
```

### 7.2 Development Dependencies

```
pytest>=7.0.0          # Unit testing
pytest-qt>=4.0.0       # PyQt testing
black>=22.0.0          # Code formatting
mypy>=0.950            # Type checking
```

---

## 8. Development Plan

### Phase 1: Basic Framework
- [ ] Project structure setup
- [ ] Layer 1 serial communication implementation
- [ ] Layer 2 Modbus protocol implementation
- [ ] Unit testing framework

### Phase 2: Low-level Motor Control
- [ ] Layer 3 low-level motor control implementation
- [ ] CiA402 state machine management
- [ ] Register read/write encapsulation

### Phase 3: High-level API
- [ ] Layer 4 high-level API implementation
- [ ] Enable/disable control
- [ ] Forward/reverse/jog control
- [ ] Position/velocity/torque control encapsulation
- [ ] Homing control encapsulation
- [ ] Limit switch configuration
- [ ] Service module encapsulation
- [ ] Headless testing

### Phase 4: Application Interface
- [ ] Main window framework
- [ ] Modbus debug interface
- [ ] Motor control interface
- [ ] Real-time monitoring functionality

### Phase 5: Refinement and Optimization
- [ ] Error handling refinement
- [ ] Performance optimization
- [ ] Documentation refinement
- [ ] Packaging and release

---

## 9. Revision History

| Version | Date | Revision Content | Author |
|------|------|----------|------|
| 1.0 | 2026-01-09 | Initial version | - |
| 1.1 | 2026-01-09 | Added multi-axis support (XYG321-A X/Y/Z), default Z axis, added axis configuration and brake control | - |
