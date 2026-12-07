# Tools cheat‑sheet

Quick reference for the tools you'll use in this lab. The **jumpbox** already has
`nmap`, `tcpdump`, `mosquitto_sub/pub`, `curl`, `ssh/scp`, `base64`, `strings` and
`python3` + `pymodbus`. Run most things *from the jumpbox* (it's on the OT network).

Placeholders: `<HOST>` = lab host IP, OT hostnames `plc` / `hmi` / `mqtt` / `scada`.

## Recon — nmap

```bash
nmap -sV -p- <HOST>               # full TCP + service/version on the lab host
nmap -sn 172.30.0.0/24            # host discovery (ping sweep) on the OT subnet
nmap -sV -p 502,1883,5000,8080 plc hmi mqtt   # targeted service scan
nmap -p 502 --script modbus-discover plc      # NSE: enumerate Modbus unit ids
ip -br addr ; ip route            # which networks am I on? (find the OT subnet)
```

## HTTP — curl

```bash
curl -I http://<HOST>:8080/                 # headers only (secrets hide here)
curl http://<HOST>:8080/robots.txt          # disallowed paths = a map
curl -s URL | grep -o 'OTCTF{[^}]*}'        # pull a flag out of any response
# cookie-based login (HMI):
curl -s -c jar -d 'username=operator&password=operator' http://hmi:5000/login
curl -s -b jar http://hmi:5000/
curl -s -u admin:admin http://plc:8080/     # HTTP basic auth (PLC panel)
```

## Modbus/TCP — pymodbus (0‑based addresses, unit id 1)

```python
from pymodbus.client import ModbusTcpClient
c = ModbusTcpClient('plc', port=502); c.connect()

c.read_holding_registers(200, 24, slave=1).registers   # FC03 read 24 regs @200
c.read_coils(100, 256, slave=1).bits                    # FC01 read 256 coils @100
c.write_register(300, 0x1337, slave=1)                  # FC06 write one reg
c.write_coil(11, False, slave=1)                        # FC05 write one coil
c.write_registers(20, [500, 900], slave=1)              # FC16 write many regs
```

Decode helpers:
```python
# registers -> ASCII (2 chars per register, big-endian)
b"".join(v.to_bytes(2,'big') for v in regs).split(b'\x00')[0].decode()
# coil bits -> bytes (MSB first)
out=bytearray()
for i in range(0,len(bits),8):
    byte=0
    for k in range(8):
        if bits[i+k]: byte |= 1<<(7-k)
    out.append(byte)
```

> **Other Modbus tools** (not pre‑installed, for reference): `mbpoll` (note it uses
> **1‑based** references — register 200 is `-r 201`), the Metasploit
> `auxiliary/scanner/scada/modbusclient` and `modbus_findunitid` modules, and
> Wireshark's native Modbus dissector.

## MQTT — mosquitto clients

```bash
mosquitto_sub -h mqtt -t '#' -v              # subscribe to EVERYTHING (verbose)
mosquitto_sub -h mqtt -t '#' -v -W 3         # ...and exit after 3 s (retained msgs land instantly)
mosquitto_sub -h mqtt -t 'blauwater/corp/#' -v   # just the corporate topics
mosquitto_pub -h mqtt -t test -m hello       # publish (the broker is anonymous)
```
`+` = single‑level wildcard, `#` = multi‑level (must be last). Retained messages
arrive the moment you subscribe.

## Packet capture — tcpdump / tshark / strings

On the jumpbox, `tcpdump` is capability‑enabled for the `engineer` user (no `sudo`):

```bash
tcpdump -i any -w /tmp/cap.pcap 'tcp port 502'    # capture Modbus; Ctrl-C or kill to stop
tcpdump -i any 'tcp port 1883' -A                 # watch MQTT live, ASCII
strings /tmp/cap.pcap | grep -o 'OTCTF{[^}]*}'    # quick flag grab from a capture
tshark -r /tmp/cap.pcap -Y modbus                 # filter Modbus (if tshark present)
tshark -r /tmp/cap.pcap -Y mqtt -T fields -e mqtt.msg
```
Copy a capture to your laptop for Wireshark:
```bash
scp -P 2222 engineer@<HOST>:/opt/engineering/capture.pcap .
```
Useful Wireshark display filters: `modbus`, `mqtt`, `tcp.port == 502`,
`Follow → TCP Stream`.

## SSH / files

```bash
ssh engineer@<HOST> -p 2222            # the foothold
scp -P 2222 engineer@<HOST>:/opt/engineering/capture.pcap .   # pull a file off
ls -la /opt/engineering               # the engineer's old files live here
```

## Encoding / decoding

```bash
echo 'T1RDVEZ7...' | base64 -d         # decode base64 (the stego challenge)
echo -n 'OTCTF{x}' | sha256sum         # how the scoreboard stores flags
xxd file | less                        # hex dump when bytes look odd
```

## Mindset

1. **Enumerate before exploiting** — know every host, port and service first.
2. **Read the whole response** — headers, comments, `robots.txt`, error pages.
3. **Reuse what you find** — one credential often opens several doors.
4. **In OT, writing = physical impact.** Think before you flip a coil on a real plant.
