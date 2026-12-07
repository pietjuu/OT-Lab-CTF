#!/usr/bin/env python3
"""Blauwater soft-PLC.

A lightweight stand-in for the OpenPLC runtime. It:

  * serves the plant's I/O image over Modbus/TCP (port 502),
  * runs the water-treatment control logic at ~2 Hz, and
  * exposes a tiny management web page (weak default creds) on port 8081.

The physical process itself is simulated by the separate `plantsim` service,
which reads the actuator coils this PLC sets and writes the resulting sensor
values back into the holding registers this PLC reads. Together they form a
closed control loop - exactly the SCADA pattern a real plant uses.

Register layout lives in otlab.regmap (the single source of truth).
"""
import logging
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pymodbus.datastore import (ModbusSequentialDataBlock, ModbusSlaveContext,
                                ModbusServerContext)

from otlab import regmap as R
from otlab import flags

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s softplc %(levelname)s %(message)s")
log = logging.getLogger("softplc")

MODBUS_PORT = int(os.environ.get("MODBUS_PORT", R.MODBUS_PORT))
WEB_PORT = int(os.environ.get("PLC_WEB_PORT", 8081))
WEB_USER = os.environ.get("PLC_WEB_USER", "admin")
WEB_PASS = os.environ.get("PLC_WEB_PASS", "admin")
TICK = float(os.environ.get("PLC_TICK", "0.5"))  # seconds per scan

# --------------------------------------------------------------------------- #
# Datastore
# --------------------------------------------------------------------------- #
store = ModbusSlaveContext(
    di=ModbusSequentialDataBlock(0, [0] * 400),
    co=ModbusSequentialDataBlock(0, [0] * 64),
    hr=ModbusSequentialDataBlock(0, [0] * 400),
    ir=ModbusSequentialDataBlock(0, [0] * 64),
    zero_mode=True,
)
context = ModbusServerContext(slaves=store, single=True)


# Block-direct accessors (keys: c=coils, d=discrete inputs, h=holding, i=input)
def bget(key, addr, count=1):
    return store.store[key].getValues(addr, count)


def bset(key, addr, vals):
    if isinstance(vals, int):
        vals = [vals]
    store.store[key].setValues(addr, vals)


def coil(name):
    return bool(bget("c", R.COIL[name], 1)[0])


def set_coil(name, val):
    bset("c", R.COIL[name], 1 if val else 0)


def hr(name):
    return bget("h", R.HREG[name], 1)[0]


def set_hr(name, val):
    bset("h", R.HREG[name], int(val) & 0xFFFF)


def set_di(name, val):
    bset("d", R.DISC[name], 1 if val else 0)


# --------------------------------------------------------------------------- #
# One-time seeding: setpoints and the static Modbus flags
# --------------------------------------------------------------------------- #
def seed():
    for name, val in R.DEFAULT_SETPOINTS.items():
        set_hr(name, val)
    set_coil("INTERLOCK", 1)  # safety interlock enabled by default

    # FLAG_MB_ASCII: permanent ASCII in holding registers 200..
    regs = R.ascii_to_registers(flags.get_flag("mb_ascii"), R.FLAG_ASCII_LEN)
    bset("h", R.FLAG_ASCII_BASE, regs)

    # FLAG_MB_COILS: one bit per discrete input starting at DISC_FLAG_BASE
    bits = R.ascii_to_bits(flags.get_flag("mb_coils"))
    bset("d", R.DISC_FLAG_BASE, [1 if b else 0 for b in bits])

    log.info("seeded setpoints + static Modbus flags")


# --------------------------------------------------------------------------- #
# Control logic (one scan)
# --------------------------------------------------------------------------- #
class PlcState:
    scan = 0
    uptime0 = time.time()
    pump_raw_prev = False
    pump_raw_starts = 0
    unsafe_latched = False
    write_flag_published = False


S = PlcState()


def scan_once():
    S.scan += 1

    run = hr("CMD_RUN") == 1
    maint = coil("MAINT_MODE")
    interlock = coil("INTERLOCK")

    # Sensors written by plantsim
    raw = hr("SENS_TANK_RAW")
    clean = hr("SENS_TANK_CLEAN")
    temp = hr("SENS_TEMP")

    sp_raw_lo = hr("SP_RAW_LOW")
    sp_raw_hi = hr("SP_RAW_HIGH")
    sp_clean_lo = hr("SP_CLEAN_LOW")
    sp_clean_hi = hr("SP_CLEAN_HIGH")

    alarms = 0

    # ----- actuator decisions -------------------------------------------- #
    if not run:
        # Everything off when stopped.
        for a in ("PUMP_RAW", "PUMP_DIST", "VALVE_INLET", "VALVE_OUTLET",
                  "DOSER", "UV_LAMP"):
            set_coil(a, 0)
    elif maint:
        # Maintenance/manual mode: operator (or attacker) drives actuators
        # directly via the MAN_* coils. The ONLY automatic protection left is
        # the high-level interlock - and only if it is still enabled.
        set_coil("PUMP_RAW", coil("MAN_PUMP_RAW"))
        set_coil("PUMP_DIST", coil("MAN_PUMP_DIST"))
        set_coil("VALVE_INLET", coil("MAN_VALVE_INLET"))
        set_coil("VALVE_OUTLET", coil("MAN_VALVE_OUTLET"))
        if interlock and raw >= 980:
            set_coil("PUMP_RAW", 0)
            set_coil("VALVE_INLET", 0)
    else:
        # Normal automatic control (hysteresis around the setpoints).
        if raw <= sp_raw_lo:
            set_coil("PUMP_RAW", 1)
            set_coil("VALVE_INLET", 1)
        elif raw >= sp_raw_hi:
            set_coil("PUMP_RAW", 0)
            set_coil("VALVE_INLET", 0)
        # Safety interlock: never let the raw tank overflow.
        if interlock and raw >= 980:
            set_coil("PUMP_RAW", 0)
            set_coil("VALVE_INLET", 0)

        # Distribution: supply demand while clean tank is above its low mark.
        if clean >= sp_clean_hi:
            set_coil("PUMP_DIST", 1)
            set_coil("VALVE_OUTLET", 1)
        elif clean <= sp_clean_lo:
            set_coil("PUMP_DIST", 0)
            set_coil("VALVE_OUTLET", 0)

        # Treatment aids run whenever we are moving/holding water.
        set_coil("DOSER", 1 if hr("CMD_DOSE_RATE") > 0 else 0)
        set_coil("UV_LAMP", 1)

    # ----- alarms & safety state ----------------------------------------- #
    if raw >= 1000:
        alarms |= R.ALARM_RAW_OVERFLOW
    if clean >= 1000:
        alarms |= R.ALARM_CLEAN_OVERFLOW
    if raw <= 20 and run:
        alarms |= R.ALARM_RAW_DRY
    if temp >= 600:  # 60.0 C
        alarms |= R.ALARM_HIGH_TEMP
    if not interlock:
        alarms |= R.ALARM_INTERLOCK_OFF

    # Safety interlock bypass detection: interlock defeated AND tank overflowing
    if (not interlock) and raw >= 1000:
        S.unsafe_latched = True

    if S.unsafe_latched:
        state = R.STATE_UNSAFE
    elif alarms:
        state = R.STATE_ALARM
    elif run:
        state = R.STATE_RUNNING
    else:
        state = R.STATE_STOPPED

    set_coil("ALARM", 1 if (alarms or S.unsafe_latched) else 0)

    # ----- pump-start bookkeeping ---------------------------------------- #
    pr = coil("PUMP_RAW")
    if pr and not S.pump_raw_prev:
        S.pump_raw_starts += 1
    S.pump_raw_prev = pr

    # ----- publish status ------------------------------------------------ #
    set_hr("PLANT_STATE", state)
    set_hr("SCAN_COUNT", S.scan & 0xFFFF)
    set_hr("PUMP_RAW_STARTS", S.pump_raw_starts & 0xFFFF)
    set_hr("UPTIME_S", int(time.time() - S.uptime0) & 0xFFFF)
    set_hr("ALARMS", alarms)

    # ----- discrete-input status bits ------------------------------------ #
    set_di("RUNNING", run)
    set_di("RAW_LOW", raw <= sp_raw_lo)
    set_di("RAW_HIGH", raw >= sp_raw_hi)
    set_di("CLEAN_LOW", clean <= sp_clean_lo)
    set_di("CLEAN_HIGH", clean >= sp_clean_hi)
    set_di("OVERFLOW", raw >= 1000 or clean >= 1000)
    set_di("ALARM_ACTIVE", bool(alarms))
    set_di("INTERLOCK_OK", interlock)

    # ----- input-register mirror (read-only recon copy) ------------------ #
    bset("i", R.IREG["TANK_RAW"], [
        raw, clean, hr("SENS_FLOW"), hr("SENS_PRESSURE"), hr("SENS_TEMP"),
        hr("SENS_TURBIDITY"), hr("SENS_PH"), hr("SENS_CHEM"),
        state, S.scan & 0xFFFF,
    ])

    # ----- FLAG_MB_SNIFF: wipe the maintenance scratch bank every scan ---- #
    # (The plantsim's maintenance poller writes the flag here periodically;
    #  the PLC erases it immediately, so only on-the-wire capture catches it.)
    bset("h", R.SNIFF_BASE, [0] * R.SNIFF_LEN)

    # ----- FLAG_MB_WRITE: diagnostic unlock ------------------------------ #
    if hr("CMD_RUN") is not None:  # cheap guard
        if bget("h", R.WRITE_TRIGGER, 1)[0] == R.WRITE_MAGIC:
            if not S.write_flag_published:
                regs = R.ascii_to_registers(flags.get_flag("mb_write"),
                                            R.WRITE_REVEAL_LEN)
                bset("h", R.WRITE_REVEAL_BASE, regs)
                S.write_flag_published = True
                log.info("diagnostic unlock triggered (FLAG_MB_WRITE revealed)")
        else:
            if S.write_flag_published:
                bset("h", R.WRITE_REVEAL_BASE, [0] * R.WRITE_REVEAL_LEN)
                S.write_flag_published = False

    # ----- FLAG_MB_SAFETY: publish once unsafe --------------------------- #
    if S.unsafe_latched:
        regs = R.ascii_to_registers(flags.get_flag("mb_safety"),
                                    R.SAFETY_REVEAL_LEN)
        bset("h", R.SAFETY_REVEAL_BASE, regs)


def control_loop():
    seed()
    log.info("control loop running at %.1f Hz", 1.0 / TICK)
    while True:
        try:
            scan_once()
        except Exception:
            log.exception("scan error")
        time.sleep(TICK)


# --------------------------------------------------------------------------- #
# Modbus TCP server (asyncio, in its own thread)
# --------------------------------------------------------------------------- #
def modbus_server():
    import asyncio
    from pymodbus.server import StartTcpServer
    asyncio.run(StartTcpServer(context=context, address=("0.0.0.0", MODBUS_PORT)))


# --------------------------------------------------------------------------- #
# Tiny management web page (weak default creds) - the plc_admin flag
# --------------------------------------------------------------------------- #
PAGE = """<!doctype html><html><head><meta charset=utf-8>
<title>Blauwater PLC-01 - Runtime</title>
<style>
 body{{font-family:system-ui,Arial;background:#0e1726;color:#dce3f0;margin:0}}
 header{{background:#13406b;padding:14px 20px;font-size:20px;font-weight:600}}
 .wrap{{max-width:760px;margin:24px auto;padding:0 18px}}
 .card{{background:#172338;border:1px solid #27354f;border-radius:10px;
        padding:18px 20px;margin-bottom:16px}}
 .flag{{font-family:ui-monospace,Consolas,monospace;background:#0b1220;
        border:1px dashed #3b82f6;color:#7ee787;padding:10px 12px;border-radius:8px}}
 table{{width:100%;border-collapse:collapse}} td{{padding:4px 6px}}
 td:first-child{{color:#8aa0c0}}
</style></head><body>
<header>&#9881; Blauwater PLC-01 &mdash; OpenPLC-compatible runtime</header>
<div class=wrap>
 <div class=card><b>Device</b>
  <table>
   <tr><td>Model</td><td>Blauwater SoftPLC (soft mode)</td></tr>
   <tr><td>Firmware</td><td>1.3.37</td></tr>
   <tr><td>Scan count</td><td>{scan}</td></tr>
   <tr><td>Plant state</td><td>{state}</td></tr>
  </table>
 </div>
 <div class=card><b>Authenticated area</b>
  <p>You reached the PLC management console with the device's default
     credentials. On real equipment this is one of the most common OT findings.</p>
  <p class=flag>{flag}</p>
 </div>
</div></body></html>"""


class WebHandler(BaseHTTPRequestHandler):
    server_version = "BlauwaterPLC/1.3.37"

    def _auth_ok(self):
        import base64 as b64
        hdr = self.headers.get("Authorization", "")
        if not hdr.startswith("Basic "):
            return False
        try:
            raw = b64.b64decode(hdr.split(" ", 1)[1]).decode("utf-8", "replace")
            user, _, pw = raw.partition(":")
        except Exception:
            return False
        return user == WEB_USER and pw == WEB_PASS

    def do_GET(self):
        if not self._auth_ok():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="PLC-01"')
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<h3>Blauwater PLC-01 - authentication required</h3>")
            return
        body = PAGE.format(scan=S.scan, state=R.STATE_NAME.get(hr("PLANT_STATE"), "?"),
                           flag=flags.get_flag("plc_admin")).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):  # quiet
        pass


def web_server():
    httpd = ThreadingHTTPServer(("0.0.0.0", WEB_PORT), WebHandler)
    log.info("PLC web panel on :%d (user=%s)", WEB_PORT, WEB_USER)
    httpd.serve_forever()


def main():
    threading.Thread(target=modbus_server, daemon=True).start()
    threading.Thread(target=web_server, daemon=True).start()
    log.info("soft-PLC up: modbus :%d, web :%d", MODBUS_PORT, WEB_PORT)
    control_loop()


if __name__ == "__main__":
    main()
