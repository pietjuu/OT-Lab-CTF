#!/usr/bin/env python3
"""Blauwater soft-PLC - a lightweight stand-in for the OpenPLC runtime.

It:
  * serves the plant I/O image over Modbus/TCP (port 502),
  * runs the water-treatment control logic at ~2 Hz, and
  * exposes a tiny management web page (weak default creds) on port 8081.

It runs ONLY genuine control logic (pumps, valves, setpoints, interlock,
alarms, plant state). The flags are materialised by the plant simulator /
field agent, so the control program is identical in meaning to the OpenPLC
Structured-Text program and contains no flag strings.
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
TICK = float(os.environ.get("PLC_TICK", "0.5"))

store = ModbusSlaveContext(
    di=ModbusSequentialDataBlock(0, [0] * 16),
    co=ModbusSequentialDataBlock(0, [0] * 512),   # coils incl. flag-bit bank at 100..
    hr=ModbusSequentialDataBlock(0, [0] * 512),   # holding regs incl. flag banks (200/250/300/330/400)
    ir=ModbusSequentialDataBlock(0, [0] * 16),
    zero_mode=True,
)
context = ModbusServerContext(slaves=store, single=True)


def coil(name):
    return bool(store.store["c"].getValues(R.COIL[name], 1)[0])


def set_coil(name, val):
    store.store["c"].setValues(R.COIL[name], [1 if val else 0])


def hr(name):
    return store.store["h"].getValues(R.HREG[name], 1)[0]


def set_hr(name, val):
    store.store["h"].setValues(R.HREG[name], [int(val) & 0xFFFF])


def seed():
    for name, val in R.DEFAULT_SETPOINTS.items():
        set_hr(name, val)
    set_coil("INTERLOCK", 1)
    log.info("seeded setpoints; interlock enabled")


class PlcState:
    scan = 0
    uptime0 = time.time()
    pump_raw_prev = False
    pump_raw_starts = 0
    unsafe_latched = False


S = PlcState()


def scan_once():
    S.scan += 1
    run = hr("CMD_RUN") == 1
    maint = coil("MAINT_MODE")
    interlock = coil("INTERLOCK")
    raw = hr("SENS_TANK_RAW")
    clean = hr("SENS_TANK_CLEAN")
    temp = hr("SENS_TEMP")
    sp_raw_lo, sp_raw_hi = hr("SP_RAW_LOW"), hr("SP_RAW_HIGH")
    sp_clean_lo, sp_clean_hi = hr("SP_CLEAN_LOW"), hr("SP_CLEAN_HIGH")
    alarms = 0

    if not run:
        for a in ("PUMP_RAW", "PUMP_DIST", "VALVE_INLET", "VALVE_OUTLET",
                  "DOSER", "UV_LAMP"):
            set_coil(a, 0)
    elif maint:
        # Operator (or attacker) drives actuators directly. The only automatic
        # protection left is the high-level interlock - if still enabled.
        set_coil("PUMP_RAW", coil("MAN_PUMP_RAW"))
        set_coil("PUMP_DIST", coil("MAN_PUMP_DIST"))
        set_coil("VALVE_INLET", coil("MAN_VALVE_INLET"))
        set_coil("VALVE_OUTLET", coil("MAN_VALVE_OUTLET"))
        if interlock and raw >= 980:
            set_coil("PUMP_RAW", 0)
            set_coil("VALVE_INLET", 0)
    else:
        if raw <= sp_raw_lo:
            set_coil("PUMP_RAW", 1)
            set_coil("VALVE_INLET", 1)
        elif raw >= sp_raw_hi:
            set_coil("PUMP_RAW", 0)
            set_coil("VALVE_INLET", 0)
        if interlock and raw >= 980:   # safety interlock
            set_coil("PUMP_RAW", 0)
            set_coil("VALVE_INLET", 0)
        if clean >= sp_clean_hi:
            set_coil("PUMP_DIST", 1)
            set_coil("VALVE_OUTLET", 1)
        elif clean <= sp_clean_lo:
            set_coil("PUMP_DIST", 0)
            set_coil("VALVE_OUTLET", 0)
        set_coil("DOSER", 1 if hr("CMD_DOSE_RATE") > 0 else 0)
        set_coil("UV_LAMP", 1)

    if raw >= 1000:
        alarms |= R.ALARM_RAW_OVERFLOW
    if clean >= 1000:
        alarms |= R.ALARM_CLEAN_OVERFLOW
    if raw <= 20 and run:
        alarms |= R.ALARM_RAW_DRY
    if temp >= 600:
        alarms |= R.ALARM_HIGH_TEMP
    if not interlock:
        alarms |= R.ALARM_INTERLOCK_OFF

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

    pr = coil("PUMP_RAW")
    if pr and not S.pump_raw_prev:
        S.pump_raw_starts += 1
    S.pump_raw_prev = pr

    set_hr("PLANT_STATE", state)
    set_hr("SCAN_COUNT", S.scan & 0xFFFF)
    set_hr("PUMP_RAW_STARTS", S.pump_raw_starts & 0xFFFF)
    set_hr("UPTIME_S", int(time.time() - S.uptime0) & 0xFFFF)
    set_hr("ALARMS", alarms)

    # status coils (read-only mirror for HMI/SCADA/attackers)
    set_coil("ST_RUNNING", run)
    set_coil("ST_RAW_LOW", raw <= sp_raw_lo)
    set_coil("ST_RAW_HIGH", raw >= sp_raw_hi)
    set_coil("ST_CLEAN_LOW", clean <= sp_clean_lo)
    set_coil("ST_CLEAN_HIGH", clean >= sp_clean_hi)
    set_coil("ST_OVERFLOW", raw >= 1000 or clean >= 1000)
    set_coil("ST_ALARM", bool(alarms))
    set_coil("ST_INTERLOCK_OK", interlock)


def control_loop():
    seed()
    log.info("control loop running at %.1f Hz", 1.0 / TICK)
    while True:
        try:
            scan_once()
        except Exception:
            log.exception("scan error")
        time.sleep(TICK)


def modbus_server():
    import asyncio
    from pymodbus.server import StartTcpServer
    asyncio.run(StartTcpServer(context=context, address=("0.0.0.0", MODBUS_PORT)))


PAGE = """<!doctype html><html><head><meta charset=utf-8>
<title>Blauwater PLC-01 - Runtime</title>
<style>
 body{{font-family:system-ui,Arial;background:#0e1726;color:#dce3f0;margin:0}}
 header{{background:#13406b;padding:14px 20px;font-size:20px;font-weight:600}}
 .wrap{{max-width:760px;margin:24px auto;padding:0 18px}}
 .card{{background:#172338;border:1px solid #27354f;border-radius:10px;padding:18px 20px;margin-bottom:16px}}
 .flag{{font-family:ui-monospace,Consolas,monospace;background:#0b1220;border:1px dashed #3b82f6;color:#7ee787;padding:10px 12px;border-radius:8px}}
 table{{width:100%;border-collapse:collapse}} td{{padding:4px 6px}} td:first-child{{color:#8aa0c0}}
</style></head><body>
<header>&#9881; Blauwater PLC-01 &mdash; OpenPLC-compatible runtime</header>
<div class=wrap>
 <div class=card><b>Device</b><table>
   <tr><td>Model</td><td>Blauwater SoftPLC</td></tr>
   <tr><td>Firmware</td><td>1.3.37</td></tr>
   <tr><td>Scan count</td><td>{scan}</td></tr>
   <tr><td>Plant state</td><td>{state}</td></tr></table></div>
 <div class=card><b>Authenticated area</b>
  <p>You reached the PLC management console with the device's default
     credentials - one of the most common OT findings in the field.</p>
  <p class=flag>{flag}</p></div>
</div></body></html>"""


class WebHandler(BaseHTTPRequestHandler):
    server_version = "BlauwaterPLC/1.3.37"

    def _auth_ok(self):
        import base64
        hdr = self.headers.get("Authorization", "")
        if not hdr.startswith("Basic "):
            return False
        try:
            raw = base64.b64decode(hdr.split(" ", 1)[1]).decode("utf-8", "replace")
            user, _, pw = raw.partition(":")
        except Exception:
            return False
        return user == WEB_USER and pw == WEB_PASS

    def do_GET(self):
        if not self._auth_ok():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="PLC-01"')
            self.end_headers()
            self.wfile.write(b"<h3>Blauwater PLC-01 - authentication required</h3>")
            return
        body = PAGE.format(scan=S.scan,
                           state=R.STATE_NAME.get(hr("PLANT_STATE"), "?"),
                           flag=flags.get_flag("plc_admin")).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def web_server():
    ThreadingHTTPServer(("0.0.0.0", WEB_PORT), WebHandler).serve_forever()


def main():
    threading.Thread(target=modbus_server, daemon=True).start()
    threading.Thread(target=web_server, daemon=True).start()
    log.info("soft-PLC up: modbus :%d, web :%d (user=%s)", MODBUS_PORT, WEB_PORT,
             WEB_USER)
    control_loop()


if __name__ == "__main__":
    main()
