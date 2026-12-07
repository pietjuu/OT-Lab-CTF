#!/usr/bin/env python3
"""Blauwater HMI - operator control console (OT network only).

Lets an authenticated operator drive the plant: start/stop, change setpoints,
enter maintenance mode and force individual actuators. Every command is a
Modbus write to the PLC.

Security lessons baked in on purpose:
  * weak default credentials (challenge: hmi_admin)
  * reachable only from inside the OT network, and it advertises an
    X-OT-Flag header to anything that can reach it (challenge: pivot)
  * a 'safety interlock' switch an operator (or attacker) can simply turn off
"""
import os
import secrets

from flask import (Flask, jsonify, redirect, render_template, request,
                   session, url_for)

from otlab import regmap as R
from otlab import flags
from otlab.modbus_util import PlcClient

app = Flask(__name__)
app.secret_key = os.environ.get("HMI_SECRET", secrets.token_hex(16))

PLC_HOST = os.environ.get("PLC_HOST", "plc")
PLC_PORT = int(os.environ.get("PLC_PORT", R.MODBUS_PORT))
HMI_USER = os.environ.get("HMI_USER", "operator")
HMI_PASS = os.environ.get("HMI_PASS", "operator")

plc = PlcClient(PLC_HOST, PLC_PORT)

# Names the HMI is allowed to write (whitelist)
WRITABLE_COILS = {"MAINT_MODE", "INTERLOCK", "MAN_PUMP_RAW", "MAN_PUMP_DIST",
                  "MAN_VALVE_INLET", "MAN_VALVE_OUTLET"}
SETPOINT_SCALE = {k: sc for (k, _l, _u, sc) in R.SETPOINTS}


@app.after_request
def add_ot_flag_header(resp):
    # Anything that can reach the HMI is already inside OT -> prove the pivot.
    resp.headers["X-OT-Flag"] = flags.get_flag("pivot")
    resp.headers["Server"] = "Blauwater-HMI/2.1"
    return resp


def authed():
    return session.get("auth") is True


@app.route("/")
def index():
    if not authed():
        return render_template("login.html", error=None)
    return render_template("panel.html",
                           flag=flags.get_flag("hmi_admin"),
                           sensors=R.SENSORS, setpoints=R.SETPOINTS)


@app.route("/login", methods=["POST"])
def login():
    u = request.form.get("username", "")
    p = request.form.get("password", "")
    if u == HMI_USER and p == HMI_PASS:
        session["auth"] = True
        return redirect(url_for("index"))
    return render_template("login.html", error="Invalid credentials"), 401


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/api/state")
def api_state():
    if not authed():
        return jsonify({"error": "auth"}), 401
    sensors = plc.read_hr(R.HREG["SENS_TANK_RAW"], 8)
    coils = plc.read_coils(0, 16)
    status = plc.read_hr(R.HREG["PLANT_STATE"], 5)
    setp = plc.read_hr(R.HREG["SP_RAW_LOW"], 7)
    if sensors is None or coils is None or status is None:
        return jsonify({"online": False})
    sens = {}
    for i, (key, label, unit, scale, lo, hi) in enumerate(R.SENSORS):
        sens[key] = {"label": label, "unit": unit,
                     "value": round(sensors[i] / scale, 2 if scale >= 100 else 1)}
    return jsonify({
        "online": True,
        "state": status[0], "state_name": R.STATE_NAME.get(status[0], "?"),
        "running": setp[4] == 1,  # SP_RAW_LOW..+7 covers CMD_RUN at index 4
        "sensors": sens,
        "coils": {k: bool(coils[R.COIL[k]]) for k in
                  ["PUMP_RAW", "PUMP_DIST", "VALVE_INLET", "VALVE_OUTLET",
                   "DOSER", "UV_LAMP", "MAINT_MODE", "INTERLOCK",
                   "MAN_PUMP_RAW", "MAN_PUMP_DIST", "MAN_VALVE_INLET",
                   "MAN_VALVE_OUTLET"]},
        "setpoints": {
            "SP_RAW_LOW": setp[0] / 10, "SP_RAW_HIGH": setp[1] / 10,
            "SP_CLEAN_LOW": setp[2] / 10, "SP_CLEAN_HIGH": setp[3] / 10,
            "CMD_DOSE_RATE": setp[5], "CMD_FLOW_TARGET": setp[6] / 10,
        },
    })


@app.route("/api/command", methods=["POST"])
def api_command():
    if not authed():
        return jsonify({"error": "auth"}), 401
    data = request.get_json(force=True, silent=True) or {}
    action = data.get("action")

    if action == "set_run":
        ok = plc.write_hr(R.HREG["CMD_RUN"], 1 if data.get("on") else 0)
    elif action == "write_coil":
        name = data.get("name")
        if name not in WRITABLE_COILS:
            return jsonify({"error": "coil not writable"}), 400
        ok = plc.write_coil(R.COIL[name], bool(data.get("on")))
    elif action == "set_setpoint":
        name = data.get("name")
        if name not in SETPOINT_SCALE:
            return jsonify({"error": "unknown setpoint"}), 400
        raw = int(float(data.get("value", 0)) * SETPOINT_SCALE[name])
        ok = plc.write_hr(R.HREG[name], max(0, min(0xFFFF, raw)))
    else:
        return jsonify({"error": "unknown action"}), 400
    return jsonify({"ok": bool(ok)})


@app.route("/healthz")
def healthz():
    return "ok", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
