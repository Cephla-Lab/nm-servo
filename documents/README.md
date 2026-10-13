# Vendor documents

| File | What it is | Language | Revision |
|------|------------|----------|----------|
| `NiMotion_Modbus_Communication_Manual_B06_zh.pdf` | NiMotion integrated low-voltage servo motor — Modbus communication user manual (一体化低压伺服电机 Modbus 通信用户手册). Register map, CiA402 state machine, operating modes, object dictionary. | Chinese | **B06** — newest, treat as authoritative |
| `NiMotion_Modbus_Communication_Manual_A_en.pdf` | Same manual, older English edition (originally shipped as ten page-range PDFs, merged here). | English | A |
| `NiMotion_PSMP_Waterproof_Servo_User_Manual_A04_zh.pdf` | PSMP-series EtherCAT/CANopen/RS485 integrated waterproof (IP65) servo — hardware manual: wiring, connectors, DI/DO, RS-485 settings, brake. Covers PSMP6020/6040/8075/B8063 frames. | Chinese | A04 (2026-02) |
| `XYG321-A_Stage_Datasheet.pdf` | XYG321-A 3-axis ball-screw stage — dimensions, strokes, payloads (scanned images). | — | — |
| `NiMotion_STM28MC_Integrated_Stepper_User_Manual_A_zh.pdf` | STM28MC CANopen/RS485 integrated closed-loop stepper (the T5 tilt motor, STM2832/STM2851): specifications, connector, DI/DO, alarm list. | Chinese | A (2026-01-28) |
| `NiMotion_Modbus_Manual_PMM60L_STM-M_BLM_TSM_B03_zh.pdf` | Modbus manual for PMM60L servos, STM-M steppers, BLM and TSM motors: the stepper's register map (same addresses as B06 for everything nm-servo uses), position restore (6.7), alarms (8.1–8.3). | Chinese | B03 (2026-06-27) |

B06 is authoritative for the servo axes; B03 for the T5 stepper.

The B06 Modbus manual supersedes revision A. Its revision table (chapter 11)
lists what changed in between — for example a description of switching the
operating mode while the drive is enabled (§6.4) and a corrected default
encoder increment of 10000 in §4.1.

These manuals are © Beijing NiMotion Control Technology Co., Ltd. and state
that they may not be reprinted without authorization; keep them out of any
public copy of this repository unless NiMotion agrees.
