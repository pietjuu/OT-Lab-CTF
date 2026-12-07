"""Modbus register map for the Blauwater water-treatment plant.

This is the SINGLE SOURCE OF TRUTH for every Modbus address in the lab.
The soft-PLC, the plant simulator, the HMI, the SCADA dashboard and the
OpenPLC Structured-Text program all follow this map. If you change an
address here, keep plc/openplc/program/plant.st in step (it is documented
there too).

Modbus address spaces used (0-based addressing as pymodbus expects):

  Coils            (0x, FC01/05/15, read + write)  -> actuators & mode flags
  Discrete Inputs  (1x, FC02,       read only)     -> status bits + a hidden flag
  Input Registers  (3x, FC04,       read only)     -> read-only sensor mirror
  Holding Registers(4x, FC03/06/16, read + write)  -> setpoints, sensors, status, flags

Engineering-unit scaling (values travel as 16-bit integers on the wire):

  level    0..1000   => 0.0 .. 100.0 %      (divide by 10)
  flow     0..2000   => 0.0 .. 200.0 L/min  (divide by 10)
  pressure 0..1000   => 0.00 .. 10.00 bar   (divide by 100)
  temp     0..1000   => 0.0 .. 100.0 degC   (divide by 10)
  ph       0..1400   => 0.00 .. 14.00 pH    (divide by 100)
  turb     0..1000   => 0.0 .. 100.0 NTU    (divide by 10)
"""

# --------------------------------------------------------------------------- #
# Coils (0x) - read / write
# --------------------------------------------------------------------------- #
COIL = {
    "PUMP_RAW":            0,   # raw-water intake pump      (PLC writes)
    "PUMP_DIST":           1,   # treated-water dist. pump   (PLC writes)
    "VALVE_INLET":         2,   # inlet valve                (PLC writes)
    "VALVE_OUTLET":        3,   # outlet valve               (PLC writes)
    "DOSER":               4,   # chemical dosing pump       (PLC writes)
    "UV_LAMP":             5,   # UV disinfection lamp       (PLC writes)
    "ALARM":               6,   # alarm beacon               (PLC writes)
    # --- externally-writable control flags (attack surface) ---------------- #
    "MAINT_MODE":         10,   # 1 = maintenance/manual mode (operator or attacker)
    "INTERLOCK":          11,   # 1 = high-level safety interlock ENABLED (default)
    "MAN_PUMP_RAW":       12,   # manual actuator commands, honoured only in MAINT_MODE
    "MAN_PUMP_DIST":      13,
    "MAN_VALVE_INLET":    14,
    "MAN_VALVE_OUTLET":   15,
}

# --------------------------------------------------------------------------- #
# Discrete Inputs (1x) - read only
# --------------------------------------------------------------------------- #
DISC = {
    "RUNNING":             0,
    "RAW_LOW":             1,
    "RAW_HIGH":            2,
    "CLEAN_LOW":           3,
    "CLEAN_HIGH":          4,
    "OVERFLOW":            5,
    "ALARM_ACTIVE":        6,
    "INTERLOCK_OK":        7,
}
# A short secret is encoded one-bit-per-address starting here. Enumerate the
# discrete inputs, read the bits, repack to bytes -> ASCII. (Modbus coil chall.)
DISC_FLAG_BASE = 100

# --------------------------------------------------------------------------- #
# Input Registers (3x) - read only  (a convenient read-only recon mirror)
# --------------------------------------------------------------------------- #
IREG = {
    "TANK_RAW":            0,
    "TANK_CLEAN":          1,
    "FLOW":                2,
    "PRESSURE":            3,
    "TEMP":                4,
    "TURBIDITY":           5,
    "PH":                  6,
    "CHEM":                7,
    "PLANT_STATE":         8,
    "SCAN_LO":             9,   # scan counter low word
}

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

# Plant state enumeration (HREG['PLANT_STATE'] / IREG['PLANT_STATE'])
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
# Flag register areas (holding registers)
# --------------------------------------------------------------------------- #
# FLAG_MB_ASCII   : the flag's ASCII bytes sit here permanently, 2 chars/reg
#                   (hi byte = first char). Read + decode. (FC03)
FLAG_ASCII_BASE   = 200
FLAG_ASCII_LEN    = 24   # registers reserved (48 chars max)

# FLAG_MB_SNIFF   : a maintenance service writes the flag here every ~15 s with
#                   FC16, and the PLC zeroes it again on the very next scan, so a
#                   data read almost always sees zeros -- you must capture it on
#                   the wire (tcpdump / Wireshark).
SNIFF_BASE        = 250
SNIFF_LEN         = 24

# FLAG_MB_WRITE   : write the magic value to WRITE_TRIGGER and the PLC publishes
#                   the flag ASCII into WRITE_REVEAL_BASE.. (unauth write impact)
WRITE_TRIGGER     = 300
WRITE_MAGIC       = 0x1337
WRITE_REVEAL_BASE = 301
WRITE_REVEAL_LEN  = 24

# FLAG_MB_SAFETY  : disable the interlock (coil INTERLOCK -> 0) AND drive the raw
#                   tank into overflow; the PLC latches STATE_UNSAFE and writes
#                   the safety flag here. (safety-interlock bypass)
SAFETY_REVEAL_BASE = 330
SAFETY_REVEAL_LEN  = 24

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

# Actuator coils shown as indicators / controllable from the HMI
ACTUATORS = [
    ("PUMP_RAW",     "Raw-water pump"),
    ("PUMP_DIST",    "Distribution pump"),
    ("VALVE_INLET",  "Inlet valve"),
    ("VALVE_OUTLET", "Outlet valve"),
    ("DOSER",        "Chemical doser"),
    ("UV_LAMP",      "UV lamp"),
    ("ALARM",        "Alarm beacon"),
]

# Setpoints the HMI may write
SETPOINTS = [
    ("SP_RAW_LOW",     "Raw tank low setpoint",   "%",     10),
    ("SP_RAW_HIGH",    "Raw tank high setpoint",  "%",     10),
    ("SP_CLEAN_LOW",   "Clean tank low setpoint", "%",     10),
    ("SP_CLEAN_HIGH",  "Clean tank high setpoint","%",     10),
    ("CMD_DOSE_RATE",  "Chemical dose rate",      "%",      1),
    ("CMD_FLOW_TARGET","Distribution flow target","L/min", 10),
]

# Default setpoint values written once at PLC start-up.
DEFAULT_SETPOINTS = {
    "SP_RAW_LOW":   200,
    "SP_RAW_HIGH":  850,
    "SP_CLEAN_LOW": 300,
    "SP_CLEAN_HIGH":900,
    "CMD_RUN":        1,
    "CMD_DOSE_RATE": 40,
    "CMD_FLOW_TARGET":600,
}

# Default TCP service coordinates (container-internal)
MODBUS_PORT = 502
DEFAULT_UNIT = 1


# --------------------------------------------------------------------------- #
# Small helpers for encoding flags into register banks
# --------------------------------------------------------------------------- #
def ascii_to_registers(text, length):
    """Pack an ASCII string into `length` 16-bit registers, 2 chars each.

    First character goes into the high byte so a Wireshark/hex view reads
    left-to-right. Unused space is zero-padded; the string is truncated to
    fit `length*2` characters.
    """
    data = text.encode("ascii", "replace")[: length * 2]
    data = data + b"\x00" * (length * 2 - len(data))
    regs = []
    for i in range(0, len(data), 2):
        regs.append((data[i] << 8) | data[i + 1])
    return regs


def registers_to_ascii(regs):
    """Inverse of ascii_to_registers: decode registers back to a string."""
    out = bytearray()
    for r in regs:
        out.append((r >> 8) & 0xFF)
        out.append(r & 0xFF)
    return out.split(b"\x00", 1)[0].decode("ascii", "replace")


def ascii_to_bits(text):
    """Return a list of 0/1 bits (MSB-first per byte) for a string.

    Used to spread a short secret across discrete inputs.
    """
    bits = []
    for ch in text.encode("ascii", "replace"):
        for b in range(7, -1, -1):
            bits.append((ch >> b) & 1)
    return bits


def bits_to_ascii(bits):
    """Inverse of ascii_to_bits."""
    out = bytearray()
    for i in range(0, len(bits) - 7, 8):
        byte = 0
        for b in range(8):
            byte = (byte << 1) | (1 if bits[i + b] else 0)
        if byte == 0:
            break
        out.append(byte)
    return out.decode("ascii", "replace")
