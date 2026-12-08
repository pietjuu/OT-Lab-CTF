#!/usr/bin/env python3
"""Blauwater MQTT telemetry bridge.

Models the IT/OT convergence layer: it reads plant telemetry from the PLC over
Modbus and republishes it onto an open MQTT broker, where corporate dashboards
(and anyone who can reach the broker) can subscribe.

It also plants two retained messages that teach common MQTT mistakes:
  * a maintenance notice carrying a diagnostic token      -> FLAG_MQTT_WILD
  * a 'nightly backup' config blob that leaks a credential -> FLAG_MQTT_CREDS

Retained messages are delivered to a client the instant it subscribes, so a
simple `mosquitto_sub -t '#'` reveals them.
"""
import json
import logging
import os
import time

import paho.mqtt.client as mqtt

from otlab import regmap as R
from otlab import flags
from otlab.modbus_util import PlcClient

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s mqtt-bridge %(levelname)s %(message)s")
log = logging.getLogger("bridge")

BROKER_HOST = os.environ.get("BROKER_HOST", "mqtt")
BROKER_PORT = int(os.environ.get("BROKER_PORT", 1883))
PLC_HOST = os.environ.get("PLC_HOST", "plc")
PLC_PORT = int(os.environ.get("PLC_PORT", R.MODBUS_PORT))
PUBLISH_PERIOD = float(os.environ.get("MQTT_PERIOD", "3"))

TOP = "blauwater"
LEAK_USER = os.environ.get("CORP_SSH_USER", "engineer")
LEAK_PASS = os.environ.get("CORP_SSH_PASS", "Summer2024!")


def plant_retained(client):
    """Publish the two retained 'oops' messages (idempotent)."""
    notice = (
        "SCHEDULED MAINTENANCE - Blauwater PLC-01\n"
        "Window: Sundays 02:00-04:00 CET. Diagnostics enabled.\n"
        "Remote diagnostic token: %s\n"
        "Do not share outside the automation team." % flags.get_flag("mqtt_wild")
    )
    client.publish("%s/plant/maintenance/notice" % TOP, notice, qos=1, retain=True)

    backup = {
        "job": "nightly-config-backup",
        "source": "hmi01.ot.blauwater.local",
        "dest": "backup.corp.blauwater.local",
        "note": "auto-posted by backup agent; rotate creds quarterly",
        "engineer_vpn": {"user": LEAK_USER, "password": LEAK_PASS},
        "flag": flags.get_flag("mqtt_creds"),
    }
    client.publish("%s/corp/it/backup/config" % TOP, json.dumps(backup),
                   qos=1, retain=True)

    # A discoverable hint that the bridge also accepts a diagnostic COMMAND
    # (challenge: mqtt_cmd): publishing to a broker is as unauthenticated as
    # subscribing to it.
    client.publish(
        "%s/plant/diag/readme" % TOP,
        ("Bridge diagnostics: publish 'DIAG' to %s/plant/diag/request and the "
         "self-test result is returned on %s/plant/diag/response." % (TOP, TOP)),
        qos=1, retain=True)
    log.info("retained maintenance notice + backup config + diag readme published")


DIAG_REQ = "%s/plant/diag/request" % TOP
DIAG_RESP = "%s/plant/diag/response" % TOP


def on_connect(client, userdata, flags_, reason_code, properties=None):
    log.info("connected to broker %s:%s (rc=%s)", BROKER_HOST, BROKER_PORT,
             reason_code)
    plant_retained(client)
    client.subscribe(DIAG_REQ, qos=1)


def on_message(client, userdata, msg):
    """Diagnostic command channel (challenge: mqtt_cmd).

    A 'DIAG'/'SELFTEST' request on the request topic triggers a self-test whose
    result (carrying the flag) is published on the response topic. Not retained,
    so a player must publish the command AND be subscribed to see the answer.
    """
    try:
        payload = msg.payload.decode("utf-8", "replace").strip().upper()
    except Exception:
        return
    if msg.topic == DIAG_REQ and ("DIAG" in payload or "SELFTEST" in payload):
        resp = ("PLC-01 self-test OK; all control loops nominal. diag-token=%s"
                % flags.get_flag("mqtt_cmd"))
        client.publish(DIAG_RESP, resp, qos=1)
        log.info("diag request received -> FLAG_MQTT_CMD published on %s", DIAG_RESP)


def main():
    plc = PlcClient(PLC_HOST, PLC_PORT)
    log.info("waiting for PLC ...")
    plc.wait_until_up()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id="ot-telemetry-bridge")
    client.on_connect = on_connect
    client.on_message = on_message

    while True:
        try:
            client.connect(BROKER_HOST, BROKER_PORT, keepalive=30)
            break
        except Exception as exc:
            log.warning("broker not ready (%s); retrying", exc)
            time.sleep(2)

    client.loop_start()

    while True:
        sensors = plc.read_hr(R.HREG["SENS_TANK_RAW"], 8)
        status = plc.read_hr(R.HREG["PLANT_STATE"], 1)
        if sensors is not None and status is not None:
            payload = {
                "ts": int(time.time()),
                "raw_level_pct": round(sensors[0] / 10, 1),
                "clean_level_pct": round(sensors[1] / 10, 1),
                "flow_lpm": round(sensors[2] / 10, 1),
                "pressure_bar": round(sensors[3] / 100, 2),
                "temp_c": round(sensors[4] / 10, 1),
                "turbidity_ntu": round(sensors[5] / 10, 1),
                "ph": round(sensors[6] / 100, 2),
                "chem_pct": round(sensors[7] / 10, 1),
                "state": R.STATE_NAME.get(status[0], "?"),
            }
            client.publish("%s/plant/telemetry" % TOP, json.dumps(payload), qos=0)
            # Also per-signal topics (nice for wildcard browsing / live sniff)
            for k, v in payload.items():
                if k in ("ts", "state"):
                    continue
                client.publish("%s/plant/telemetry/%s" % (TOP, k), str(v), qos=0)
        time.sleep(PUBLISH_PERIOD)


if __name__ == "__main__":
    main()
