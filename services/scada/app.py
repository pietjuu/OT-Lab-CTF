#!/usr/bin/env python3
"""Blauwater SCADA dashboard (read-only plant monitoring).

Shows that the plant is running: a live process mimic, sensor stats, trends
and alarms. It only READS the PLC over Modbus - it sends no commands. This is
the one OT view intentionally exposed to the corporate side so operators (and
you) can always watch the process.
"""
import os

from flask import Flask, jsonify, render_template

from otlab import regmap as R
from otlab.modbus_util import PlcClient

app = Flask(__name__)
PLC_HOST = os.environ.get("PLC_HOST", "plc")
PLC_PORT = int(os.environ.get("PLC_PORT", R.MODBUS_PORT))
plc = PlcClient(PLC_HOST, PLC_PORT)


def read_state():
    sensors = plc.read_hr(R.HREG["SENS_TANK_RAW"], 8)
    coils = plc.read_coils(0, 28)   # actuators (0..6), modes (10..15), status (20..27)
    status = plc.read_hr(R.HREG["PLANT_STATE"], 5)
    if sensors is None or coils is None or status is None:
        return {"online": False}

    sens_out = []
    for i, (key, label, unit, scale, lo, hi) in enumerate(R.SENSORS):
        raw = sensors[i]
        val = raw / scale
        span = (hi - lo) or 1
        pct = max(0, min(100, round((val - lo) / span * 100)))
        sens_out.append({
            "key": key, "label": label, "unit": unit,
            "value": round(val, 2 if scale >= 100 else 1),
            "pct": pct, "min": lo, "max": hi,
        })

    act_out = [{"key": k, "label": lab, "on": bool(coils[R.COIL[k]])}
               for k, lab in R.ACTUATORS]

    alarm_bits = status[4]
    alarms = []
    for bit, name in [
        (R.ALARM_RAW_OVERFLOW, "Raw tank overflow"),
        (R.ALARM_CLEAN_OVERFLOW, "Clean tank overflow"),
        (R.ALARM_RAW_DRY, "Raw tank dry"),
        (R.ALARM_HIGH_TEMP, "High process temperature"),
        (R.ALARM_INTERLOCK_OFF, "Safety interlock DISABLED"),
    ]:
        if alarm_bits & bit:
            alarms.append(name)

    state = status[0]
    return {
        "online": True,
        "state": state,
        "state_name": R.STATE_NAME.get(state, "?"),
        "sensors": sens_out,
        "actuators": act_out,
        "tank_raw": round(sensors[0] / 10, 1),
        "tank_clean": round(sensors[1] / 10, 1),
        "scan_count": status[1],
        "pump_raw_starts": status[2],
        "uptime_s": status[3],
        "alarms": alarms,
        "interlock_ok": bool(coils[R.COIL["INTERLOCK"]]),
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/state")
def api_state():
    return jsonify(read_state())


@app.route("/healthz")
def healthz():
    return "ok", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8050)))
