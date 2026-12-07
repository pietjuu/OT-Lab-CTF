#!/usr/bin/env python3
"""Generate the 'incident' capture left on the jumpbox (challenge: pcap).

Crafts a small but realistic capture: an MQTT session in which a rogue backup
agent PUBLISHes a token (the flag) to an odd topic, plus some ordinary
Modbus/TCP traffic for cover. The flag is readable ASCII inside the MQTT
PUBLISH payload, so it falls out of `strings`, tshark, or Wireshark's
Follow-TCP-Stream.

Usage: make_pcap.py <out.pcap> [flag]
"""
import os
import struct
import sys

from scapy.all import Ether, IP, TCP, Raw, wrpcap

HMI = "172.30.0.50"
BROKER = "172.30.0.40"
PLC = "172.30.0.10"
MAC_A = "02:42:ac:1e:00:32"
MAC_B = "02:42:ac:1e:00:28"
MAC_C = "02:42:ac:1e:00:0a"


def mqtt_connect(client_id):
    # CONNECT: fixed hdr 0x10, var hdr (protocol name/level/flags/keepalive), payload = client id
    var = b"\x00\x04MQTT\x04\x02\x00\x3c"
    payload = struct.pack(">H", len(client_id)) + client_id.encode()
    body = var + payload
    return b"\x10" + struct.pack("B", len(body)) + body


def mqtt_connack():
    return b"\x20\x02\x00\x00"


def mqtt_publish(topic, message):
    # PUBLISH QoS0: fixed hdr 0x30, remaining length, topic, message
    body = struct.pack(">H", len(topic)) + topic.encode() + message.encode()
    rl = len(body)
    # remaining length (single byte is fine for our short payloads)
    return b"\x30" + struct.pack("B", rl) + body


def modbus_write(txid, start, values):
    # Modbus/TCP FC16 write-multiple-registers request
    data = b"".join(struct.pack(">H", v) for v in values)
    pdu = b"\x10" + struct.pack(">HHB", start, len(values), len(data)) + data
    mbap = struct.pack(">HHHB", txid, 0, len(pdu) + 1, 1)
    return mbap + pdu


def modbus_write_resp(txid, start, qty):
    pdu = b"\x10" + struct.pack(">HH", start, qty)
    mbap = struct.pack(">HHHB", txid, 0, len(pdu) + 1, 1)
    return mbap + pdu


def seg(src, dst, smac, dmac, sport, dport, seq, ack, payload, flags="PA"):
    return (Ether(src=smac, dst=dmac) / IP(src=src, dst=dst) /
            TCP(sport=sport, dport=dport, seq=seq, ack=ack, flags=flags) /
            Raw(load=payload))


def build(flag):
    pkts = []
    # --- MQTT session HMI -> broker :1883 ---
    s, a = 1000, 5000
    pkts.append(seg(HMI, BROKER, MAC_A, MAC_B, 51044, 1883, s, a,
                    mqtt_connect("backup-agent")))
    s += len(mqtt_connect("backup-agent"))
    pkts.append(seg(BROKER, HMI, MAC_B, MAC_A, 1883, 51044, a, s, mqtt_connack()))
    a += len(mqtt_connack())
    # normal-looking telemetry publish
    tel = mqtt_publish("blauwater/plant/telemetry/raw_level", "41.7")
    pkts.append(seg(HMI, BROKER, MAC_A, MAC_B, 51044, 1883, s, a, tel)); s += len(tel)
    # the rogue exfil publish carrying the flag
    exf = mqtt_publish("blauwater/plant/diag/_bk", "backup token=" + flag)
    pkts.append(seg(HMI, BROKER, MAC_A, MAC_B, 51044, 1883, s, a, exf)); s += len(exf)

    # --- Modbus/TCP cover traffic HMI -> PLC :502 ---
    s2, a2 = 2000, 6000
    w = modbus_write(1, 20, [417, 638, 144, 760, 206, 40, 702, 820])
    pkts.append(seg(HMI, PLC, MAC_A, MAC_C, 49200, 502, s2, a2, w)); s2 += len(w)
    r = modbus_write_resp(1, 20, 8)
    pkts.append(seg(PLC, HMI, MAC_C, MAC_A, 502, 49200, a2, s2, r)); a2 += len(r)
    return pkts


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "capture.pcap"
    flag = sys.argv[2] if len(sys.argv) > 2 else os.environ.get(
        "FLAG_PCAP", "OTCTF{UNSET_PCAP}")
    wrpcap(out, build(flag))
    print("wrote %s (%d packets)" % (out, len(build(flag))))


if __name__ == "__main__":
    main()
