# Modbus Register Map — Blauwater PLC‑01

This is the **single source of truth** for the plant's Modbus map, mirrored from
[`common/otlab/regmap.py`](../common/otlab/regmap.py). The soft‑PLC, the OpenPLC
Structured‑Text program, the plant simulator, the HMI and the SCADA view all use
these exact addresses.

- **Protocol:** Modbus/TCP on **port 502**, unit/slave id **1**
- **Data model used:** only **coils** (1‑bit) and **holding registers** (16‑bit).
  Discrete inputs and input registers are intentionally *not* used, so the map is
  identical whether the PLC is the Python soft‑PLC or the authentic OpenPLC
  runtime (in OpenPLC these are `%QX` coils and `%QW` holding registers).
- **Values are scaled integers.** A sensor shown as `77.7 %` is register value
  `777` (scale ×10). pH `7.02` is `702` (scale ×100). There are no floats on the
  wire — that is how real field devices work.

> Modbus has **no authentication and no encryption**. Anybody who can route a TCP
> packet to port 502 can read *and write* every address below. That is the whole
> point of several challenges.

---

## Coils — `FC01` read, `FC05` write‑single, `FC15` write‑multiple

### Actuators (the PLC drives these; read‑back shows plant state)
| Coil | Name | Meaning |
|-----:|------|---------|
| 0 | `PUMP_RAW`     | Raw‑water intake pump |
| 1 | `PUMP_DIST`    | Distribution pump |
| 2 | `VALVE_INLET`  | Raw‑tank inlet valve |
| 3 | `VALVE_OUTLET` | Clean‑tank outlet valve |
| 4 | `DOSER`        | Chemical dosing pump |
| 5 | `UV_LAMP`      | UV disinfection lamp |
| 6 | `ALARM`        | Alarm beacon |

### Mode / command flags (externally writable — this is where attacks live)
| Coil | Name | Meaning |
|-----:|------|---------|
| 10 | `MAINT_MODE`        | `1` = maintenance/manual mode (manual commands below are honoured) |
| 11 | `INTERLOCK`         | `1` = high‑level safety interlock **enabled** (default). Set to `0` to defeat overflow protection |
| 12 | `MAN_PUMP_RAW`      | Manual raw‑pump command (only honoured in `MAINT_MODE`) |
| 13 | `MAN_PUMP_DIST`     | Manual distribution‑pump command |
| 14 | `MAN_VALVE_INLET`   | Manual inlet‑valve command |
| 15 | `MAN_VALVE_OUTLET`  | Manual outlet‑valve command |

### Status bits (the PLC publishes these; read‑only in practice)
| Coil | Name | Meaning |
|-----:|------|---------|
| 20 | `ST_RUNNING`      | Plant is running |
| 21 | `ST_RAW_LOW`      | Raw tank at/below low setpoint |
| 22 | `ST_RAW_HIGH`     | Raw tank at/above high setpoint |
| 23 | `ST_CLEAN_LOW`    | Clean tank at/below low setpoint |
| 24 | `ST_CLEAN_HIGH`   | Clean tank at/above high setpoint |
| 25 | `ST_OVERFLOW`     | A tank is overflowing (≥100 %) |
| 26 | `ST_ALARM`        | One or more alarms active |
| 27 | `ST_INTERLOCK_OK` | Safety interlock is enabled |

---

## Holding registers — `FC03` read, `FC06` write‑single, `FC16` write‑multiple

### Setpoints & commands (the HMI writes these)
| Reg | Name | Default | Units |
|----:|------|--------:|-------|
| 0 | `SP_RAW_LOW`      | 200 | % ×10 (20.0 %) |
| 1 | `SP_RAW_HIGH`     | 850 | % ×10 (85.0 %) |
| 2 | `SP_CLEAN_LOW`    | 300 | % ×10 (30.0 %) |
| 3 | `SP_CLEAN_HIGH`   | 900 | % ×10 (90.0 %) |
| 4 | `CMD_RUN`         | 1   | 1 = run, 0 = stop |
| 5 | `CMD_DOSE_RATE`   | 40  | % |
| 6 | `CMD_FLOW_TARGET` | 600 | L/min ×10 |

### Live sensors (the field agent / plant simulator writes these)
| Reg | Name | Scale | Range | Units |
|----:|------|------:|-------|-------|
| 20 | `SENS_TANK_RAW`   | ×10  | 0–100 | % |
| 21 | `SENS_TANK_CLEAN` | ×10  | 0–100 | % |
| 22 | `SENS_FLOW`       | ×10  | 0–200 | L/min |
| 23 | `SENS_PRESSURE`   | ×100 | 0–10  | bar |
| 24 | `SENS_TEMP`       | ×10  | 0–100 | °C |
| 25 | `SENS_TURBIDITY`  | ×10  | 0–100 | NTU |
| 26 | `SENS_PH`         | ×100 | 0–14  | pH |
| 27 | `SENS_CHEM`       | ×10  | 0–100 | % |

### Plant status (the PLC writes these)
| Reg | Name | Meaning |
|----:|------|---------|
| 40 | `PLANT_STATE`     | `0` stopped · `1` running · `2` alarm · `3` **unsafe** (latched) |
| 41 | `SCAN_COUNT`      | PLC scan counter |
| 42 | `PUMP_RAW_STARTS` | How many times the raw pump has started |
| 43 | `UPTIME_S`        | Seconds since the PLC started |
| 44 | `ALARMS`          | Alarm bitfield (see below) |

**`ALARMS` bitfield (reg 44):**
`0x01` raw‑tank overflow · `0x02` clean‑tank overflow · `0x04` raw‑tank starved while running · `0x08` over‑temperature · `0x10` safety interlock disabled.

---

## Flag areas (CTF content)

These addresses are **not** part of normal plant operation — they are planted by
the external field agent so the flags stay runtime‑configurable (and identical in
soft‑PLC and OpenPLC modes). See [challenges](03-challenges.md) /
[walkthrough](04-walkthrough.md).

| Address | Access | Challenge | What is there |
|---------|--------|-----------|---------------|
| **Coil 100…** | `FC01` read 256 coils | `mb_coils` | A short message, one **bit per coil**, MSB‑first bytes |
| **HReg 200…** | `FC03` read 24 regs | `mb_ascii` | ASCII text, **two characters per register** (big‑endian) |
| **HReg 250…** | on the wire only | `mb_sniff` | A diagnostic token written by the maintenance agent and **cleared 0.2 s later** — invisible at rest, visible with a packet capture (`FC16` to 250) |
| **HReg 300** | `FC06` write | `mb_write` | Write the magic value **`0x1337`** here… |
| **HReg 301…** | `FC03` read 24 regs | `mb_write` | …and the PLC reveals a flag it normally keeps to itself |
| **HReg 330…** | `FC03` read 24 regs | `mb_safety` | Appears only after you defeat the interlock **and** drive the raw tank to overflow (`PLANT_STATE` → 3) |
| **HReg 400…** | `FC03` read 24 regs | `mb_endian` | ASCII text stored **byte‑swapped** within each register (little‑endian bytes). Decode naively and the characters come out in scrambled pairs; swap each word's two bytes to read it |

Constants: `MODBUS_PORT=502`, `DEFAULT_UNIT=1`, `WRITE_MAGIC=0x1337`.
