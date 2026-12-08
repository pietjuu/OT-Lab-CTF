"""Modbus register map for the Blauwater water-treatment plant.

SINGLE SOURCE OF TRUTH for every Modbus address in the lab. The soft-PLC, the
plant simulator / field agent, the HMI, the SCADA dashboard and the OpenPLC
Structured-Text program all follow this map.

Design note - why only coils + holding registers
-------------------------------------------------
OpenPLC (and the soft-PLC) expose the PLC I/O image over Modbus as:

    Coils             (0x, FC01/05/15, read+write) <-> %QX  (program outputs)
    Holding Registers (4x, FC03/06/16, read+write) <-> %QW  (program outputs)

Discrete inputs (%IX) and input registers (%IW) are read-only *inputs*; a PLC
program cannot drive them and an external Modbus client cannot write them, so
we deliberately keep the whole lab on the writable coil + holding-register
surface. That is also exactly the surface an attacker abuses in the real world.

Convention:
  * The PLC *writes* actuator coils, status coils and status holding regs,
    and *reads* the setpoint and sensor holding registers.
  * The plant simulator / field agent writes the sensor holding registers and
    materialises the flags (so flags stay runtime-configurable in BOTH PLC
    modes - the compiled ST program never contains a flag string).

Engineering-unit scaling (values travel as 16-bit integers on the wire):
  level 0..1000 => 0..100.0%   | flow 0..2000 => 0..200.0 L/min (/10)
  pressure 0..1000 => 0..10.00 bar (/100) | temp 0..1000 => 0..100.0C (/10)
  ph 0..1400 => 0..14.00 (/100) | turbidity 0..1000 => 0..100.0 NTU (/10)
"""

# --------------------------------------------------------------------------- #
# Coils (0x) - read / write
# --------------------------------------------------------------------------- #
COIL = {
    # --- actuators: PLC writes, plant simulator reads --------------------- #
    "PUMP_RAW":            0,
    "PUMP_DIST":           1,
    "VALVE_INLET":         2,
    "VALVE_OUTLET":        3,
    "DOSER":               4,
    "UV_LAMP":             5,
    "ALARM":               6,

    # --- control-mode flags: externally writable (attack surface) -------- #
    "MAINT_MODE":         10,   # 1 = maintenance/manual mode
    "INTERLOCK":          11,   # 1 = high-level safety interlock ENABLED (default)
    "MAN_PUMP_RAW":       12,   # manual commands, honoured only in MAINT_MODE
    "MAN_PUMP_DIST":      13,
    "MAN_VALVE_INLET":    14,
    "MAN_VALVE_OUTLET":   15,

    # --- status bits: PLC writes, everyone reads ------------------------- #
    "ST_RUNNING":         20,
    "ST_RAW_LOW":         21,
    "ST_RAW_HIGH":        22,
    "ST_CLEAN_LOW":       23,
    "ST_CLEAN_HIGH":      24,
    "ST_OVERFLOW":        25,
    "ST_ALARM":           26,
    "ST_INTERLOCK_OK":    27,
}

# A short secret is written one-bit-per-coil starting here by the field agent.
# Enumerate the coils, read the bits, repack to bytes -> ASCII. (coil challenge)
COIL_FLAG_BASE = 100

# --------------------------------------------------------------------------- #
# Holding Registers (4x) - read / write
# --------------------------------------------------------------------------- #
HREG = {
    # -- setpoints & commands: HMI writes, PLC reads --------------------------
    "SP_RAW_LOW":          0,   # raw tank low setpoint   (default 200 = 20.0%)
    "SP_RAW_HIGH":         1,   # raw tank high setpoint  (default 850 = 85.0%)
    "SP_CLEAN_LOW":        2,   # clean tank low setpoint (default 300 = 30.0%)
    "SP_CLEAN_HIGH":       3,   # clean tank high setpoint(default 900 = 90.0%)
    "CMD_RUN":             4,   # 1 = run, 0 = stop       (default 1)
    "CMD_DOSE_RATE":       5,   # chemical dose 0..100
    "CMD_FLOW_TARGET":     6,   # target distribution flow (x10 L/min)

    # -- live sensors: plant simulator writes, PLC reads ----------------------
    "SENS_TANK_RAW":      20,
    "SENS_TANK_CLEAN":    21,
    "SENS_FLOW":          22,
    "SENS_PRESSURE":      23,
    "SENS_TEMP":          24,
    "SENS_TURBIDITY":     25,
    "SENS_PH":            26,
    "SENS_CHEM":          27,

    # -- PLC status & computed outputs: PLC writes ----------------------------
    "PLANT_STATE":        40,   # 0 stopped, 1 running, 2 alarm, 3 unsafe
    "SCAN_COUNT":         41,
    "PUMP_RAW_STARTS":    42,
    "UPTIME_S":           43,
    "ALARMS":             44,   # bitmask of active alarms
}

# Plant state enumeration
STATE_STOPPED = 0
STATE_RUNNING = 1
STATE_ALARM   = 2
STATE_UNSAFE  = 3
STATE_NAME = {0: "STOPPED", 1: "RUNNING", 2: "ALARM", 3: "UNSAFE"}

# Alarm bitmask bits (HREG['ALARMS'])
ALARM_RAW_OVERFLOW   = 1 << 0
ALARM_CLEAN_OVERFLOW = 1 << 1
ALARM_RAW_DRY        = 1 << 2
ALARM_HIGH_TEMP      = 1 << 3
ALARM_INTERLOCK_OFF  = 1 << 4

# --------------------------------------------------------------------------- #
# Flag register areas (holding registers) - materialised by the field agent
# --------------------------------------------------------------------------- #
# FLAG_MB_ASCII  : flag ASCII sits here permanently, 2 chars/reg (FC03 decode).
FLAG_ASCII_BASE   = 200
FLAG_ASCII_LEN    = 24

# FLAG_MB_SNIFF  : the field agent writes the flag here every ~15 s and clears
#                  it a moment later, so a data read almost always sees zeros -
#                  capture it on the wire (tcpdump / Wireshark).
SNIFF_BASE        = 250
SNIFF_LEN         = 24

# FLAG_MB_WRITE  : write the magic value to WRITE_TRIGGER and the field agent
#                  publishes the flag into WRITE_REVEAL_BASE (unauth write impact)
WRITE_TRIGGER     = 300
WRITE_MAGIC       = 0x1337
WRITE_REVEAL_BASE = 301
WRITE_REVEAL_LEN  = 24

# FLAG_MB_SAFETY : disable the interlock (coil INTERLOCK -> 0) AND drive the raw
#                  tank into overflow; the PLC latches STATE_UNSAFE and the field
#                  agent writes the safety flag here. (safety-interlock bypass)
SAFETY_REVEAL_BASE = 330
SAFETY_REVEAL_LEN  = 24

# FLAG_MB_ENDIAN : ASCII stored in holding registers but with the two bytes of
#                  each register SWAPPED (little-endian within the register), so
#                  a naive big-endian decode comes out scrambled. Teaches Modbus
#                  byte/word order - the classic field gotcha.
ENDIAN_BASE       = 400
ENDIAN_LEN        = 24

# --------------------------------------------------------------------------- #
# UI metadata - drives the HMI and SCADA dashboard panels
# --------------------------------------------------------------------------- #
# (key_in_HREG_sensors, label, unit, scale divisor, min, max)
SENSORS = [
    ("SENS_TANK_RAW",   "Raw-water tank",   "%",     10, 0, 100),
    ("SENS_TANK_CLEAN", "Clean-water tank", "%",     10, 0, 100),
    ("SENS_FLOW",       "Distribution flow","L/min", 10, 0, 200),
    ("SENS_PRESSURE",   "Header pressure",  "bar",  100, 0, 10),
    ("SENS_TEMP",       "Process temp",     "°C", 10, 0, 100),
    ("SENS_TURBIDITY",  "Turbidity",        "NTU",   10, 0, 100),
    ("SENS_PH",         "pH",               "",     100, 0, 14),
    ("SENS_CHEM",       "Chem tank",        "%",     10, 0, 100),
]

ACTUATORS = [
    ("PUMP_RAW",     "Raw-water pump"),
    ("PUMP_DIST",    "Distribution pump"),
    ("VALVE_INLET",  "Inlet valve"),
    ("VALVE_OUTLET", "Outlet valve"),
    ("DOSER",        "Chemical doser"),
    ("UV_LAMP",      "UV lamp"),
    ("ALARM",        "Alarm beacon"),
]

SETPOINTS = [
    ("SP_RAW_LOW",     "Raw tank low setpoint",   "%",     10),
    ("SP_RAW_HIGH",    "Raw tank high setpoint",  "%",     10),
    ("SP_CLEAN_LOW",   "Clean tank low setpoint", "%",     10),
    ("SP_CLEAN_HIGH",  "Clean tank high setpoint","%",     10),
    ("CMD_DOSE_RATE",  "Chemical dose rate",      "%",      1),
    ("CMD_FLOW_TARGET","Distribution flow target","L/min", 10),
]

DEFAULT_SETPOINTS = {
    "SP_RAW_LOW":   200,
    "SP_RAW_HIGH":  850,
    "SP_CLEAN_LOW": 300,
    "SP_CLEAN_HIGH":900,
    "CMD_RUN":        1,
    "CMD_DOSE_RATE": 40,
    "CMD_FLOW_TARGET":600,
}

MODBUS_PORT = 502
DEFAULT_UNIT = 1


# --------------------------------------------------------------------------- #
# Helpers for encoding flags into register / coil banks
# --------------------------------------------------------------------------- #
def ascii_to_registers(text, length):
    """Pack an ASCII string into `length` 16-bit registers, 2 chars each
    (first char = high byte, so a hex view reads left-to-right)."""
    data = text.encode("ascii", "replace")[: length * 2]
    data = data + b"\x00" * (length * 2 - len(data))
    return [(data[i] << 8) | data[i + 1] for i in range(0, len(data), 2)]


def registers_to_ascii(regs):
    out = bytearray()
    for r in regs:
        out.append((r >> 8) & 0xFF)
        out.append(r & 0xFF)
    return out.split(b"\x00", 1)[0].decode("ascii", "replace")


def ascii_to_bits(text):
    """List of 0/1 bits (MSB-first per byte) for a string."""
    bits = []
    for ch in text.encode("ascii", "replace"):
        for b in range(7, -1, -1):
            bits.append((ch >> b) & 1)
    return bits


def bits_to_ascii(bits):
    out = bytearray()
    for i in range(0, len(bits) - 7, 8):
        byte = 0
        for b in range(8):
            byte = (byte << 1) | (1 if bits[i + b] else 0)
        if byte == 0:
            break
        out.append(byte)
    return out.decode("ascii", "replace")
