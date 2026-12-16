# Vendor documents

The manuals this project was written against are **not in the repository**.
They are © Beijing NiMotion Control Technology Co., Ltd. (the stage datasheet:
its manufacturer) and state that they may not be reprinted without
authorization, so they are not ours to distribute. Get them from NiMotion
(nimotion.com) or from whoever supplied the motors, and put them in this
folder: `documents/*.pdf` is git-ignored.

The code and its comments cite these revisions. Check a copy against its
SHA-256 before trusting a chapter number.

| File | What it is | Language | Revision | SHA-256 |
|------|------------|----------|----------|---------|
| `NiMotion_Modbus_Communication_Manual_B06_zh.pdf` | Integrated low-voltage servo motor, Modbus communication user manual (一体化低压伺服电机 Modbus 通信用户手册): register map, CiA402 state machine, operating modes, object dictionary. | Chinese | **B06**, the newest: authoritative | `e6bea97070e220e6aba396182cc9cf27ed88c1b5a233afcd0fe6aba7cff67e67` |
| `NiMotion_Modbus_Communication_Manual_A_en.pdf` | The same manual, older English edition (shipped as ten page-range PDFs, merged into one). | English | A | `a87cd1c7196e5d4090c1c24f3669661999f4c071b011cd9bcf5d86e96e49b39d` |
| `NiMotion_PSMP_Waterproof_Servo_User_Manual_A04_zh.pdf` | PSMP-series EtherCAT/CANopen/RS485 integrated waterproof (IP65) servo, hardware manual: wiring, connectors, DI/DO, RS-485 settings, brake. Covers the PSMP6020/6040/8075/B8063 frames. | Chinese | A04 (2026-02) | `7b39d75067d792473bf3c027c36154ecac753de817e4a2fa7a156681c2414246` |
| `NiMotion_STM28MC_Integrated_Stepper_User_Manual_A_zh.pdf` | STM28MC CANopen/RS485 integrated closed-loop stepper (the T5 tilt motor, STM2832/STM2851): specifications, connector, DI/DO, alarm list. | Chinese | A (2026-01-28) | `db6129e5b12951077c1d94c1328142866036ab2c1364ff50810b57f5907b9865` |
| `NiMotion_Modbus_Manual_PMM60L_STM-M_BLM_TSM_B03_zh.pdf` | Modbus manual for PMM60L servos, STM-M steppers, BLM and TSM motors: the stepper's register map (the same addresses as B06 for everything nm-servo uses), position restore (6.7), alarms (8.1 to 8.3). | Chinese | B03 (2026-06-27) | `566fb39ee0c964c0132b9d38b0c6ed89ba369b2992f64f20af0ad86bdd4940f0` |
| `XYG321-A_Stage_Datasheet.pdf` | XYG321-A 3-axis ball-screw stage: dimensions, strokes, payloads (scanned images). | — | — | `d9bb45779d940e30842f78aaf5445f5cdf9e14cd40462c53f602d043c9d03bc0` |

B06 is authoritative for the servo axes; B03 for the T5 stepper.

B06 supersedes revision A. Its revision table (chapter 11) lists what changed
in between, for example a description of switching the operating mode while
the drive is enabled (§6.4) and a corrected default encoder increment of
10000 in §4.1.

[`docs/nimotion_register_reference.md`](../docs/nimotion_register_reference.md)
is this project's own transcription of the register map from revision A.
