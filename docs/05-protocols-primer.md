# Protocols & OT concepts primer

A short, practical primer on the protocols and ideas this lab exercises. If you're
new to OT/ICS, read this once before playing.

## IT vs OT

- **IT (Information Technology)** protects *data* — confidentiality, integrity,
  availability, roughly in that order.
- **OT (Operational Technology)** runs *physical processes* — pumps, valves,
  turbines, assembly lines. Its priorities invert to **safety → availability →
  integrity → confidentiality**. A plant that stops can be dangerous; patching is
  hard because you can't just reboot a running process.

Consequences you'll feel in this lab: protocols with **no authentication**, devices
that run for decades, "we'll segment it later" networks, and a strong aversion to
anything that might interrupt the process.

## The Purdue model (why segmentation matters)

A reference model for layering plant networks:

```
Level 4/5  Enterprise / IT        (email, ERP, the internet)   ← "corporate" here
Level 3.5  DMZ                     (jump hosts, historians)     ← the "jumpbox"
Level 3    Site operations        (SCADA, MES)                 ← "scada"
Level 2    Supervisory            (HMI)                        ← "hmi"
Level 1    Control                (PLCs)                       ← "plc"
Level 0    Process                (sensors, actuators)         ← "plantsim"
```

Traffic is supposed to be tightly controlled between levels. In this lab the OT
network is separated from IT, but a single **dual‑homed jumpbox** bridges them — a
very common real‑world weakness. Your whole attack is "the segmentation has one
hole, and I'm going through it."

## Modbus / TCP

Modbus is a 1979 serial protocol, later wrapped in TCP (port **502**). It is
everywhere in building automation, water, energy and manufacturing — and it has
**no authentication, no encryption, no sessions**. If you can reach port 502, you
can read and write.

**Data model — four tables:**

| Table | Size | Access | Typical use | Common function codes |
|-------|------|--------|-------------|-----------------------|
| Coils | 1 bit | read/write | digital outputs (pumps, valves) | FC01 read, FC05 write‑one, FC15 write‑many |
| Discrete inputs | 1 bit | read‑only | digital inputs (switches) | FC02 |
| Input registers | 16‑bit | read‑only | analog inputs (sensors) | FC04 |
| Holding registers | 16‑bit | read/write | setpoints, analog outputs, scratch | FC03 read, FC06 write‑one, FC16 write‑many |

> This lab uses **only coils and holding registers**, so the exact same map works on
> the Python soft‑PLC and on the real OpenPLC runtime (where they are `%QX` and
> `%QW`). See the [register map](07-register-map.md).

**Things to internalise:**
- Registers are **16‑bit integers**. Real values are *scaled* (e.g. 77.7 % is the
  integer `777`) or packed (two ASCII chars per register, floats across two
  registers). Decoding register *meaning* is half the game.
- A **unit id** (a.k.a. slave id) addresses a device behind a gateway; here it's `1`.
- **Addressing is a classic trap.** On the wire Modbus is 0‑based, but many tools
  (and old docs) use 1‑based "reference numbers" and 4xxxx/0xxxx prefixes. `mbpoll`
  is 1‑based; `pymodbus` is 0‑based. If you're "one off", that's why. This lab's
  addresses are the 0‑based wire addresses.
- **Writing is trivial and has physical impact.** FC05/FC06/FC16 let anyone flip a
  pump or move a setpoint. The `mb_write` and `mb_safety` challenges are about
  feeling that.
- Because there's no auth, **passive capture** (the `mb_sniff` challenge) reveals
  everything, including values that only exist for a moment on the wire.

## MQTT

MQTT is a lightweight **publish/subscribe** messaging protocol (port **1883** plain,
8883 TLS) that has become the glue of IT/OT **convergence** and IIoT — telemetry
from the plant to dashboards and cloud.

- Clients **publish** to **topics** (`blauwater/plant/telemetry/ph`) and **subscribe**
  to topics or wildcards: `+` (one level) and `#` (everything below). Subscribing to
  `#` on an open broker dumps the whole bus.
- **Retained messages:** a publisher can mark a message *retained*, and the broker
  delivers it to every new subscriber immediately. Great for "last known value" —
  and a great way to **leak secrets forever** if someone retains a config blob.
- Brokers often allow **anonymous** connections (this one does). No auth = anyone on
  the network reads and writes everything.

The `mqtt_wild` and `mqtt_creds` challenges show both failure modes: an open broker,
and sensitive data (a reused credential) published to it and retained.

## HMIs, SCADA and PLCs

- **PLC (Programmable Logic Controller):** the device that runs the control logic
  (here, over Modbus). Programmed in IEC 61131‑3 languages — this lab's OpenPLC mode
  runs **Structured Text** ([`plant.st`](../plc/openplc/program/plant.st)). PLCs
  often ship a **web panel** with default credentials (`plc_admin`).
- **HMI (Human‑Machine Interface):** the operator's screen to drive the process —
  start/stop, change setpoints, acknowledge alarms. It *writes* to the PLC. Weak or
  default logins are the norm (`hmi_admin`).
- **SCADA (Supervisory Control And Data Acquisition):** the broader monitoring layer
  — dashboards, trends, alarms across a site. The lab's SCADA view is **read‑only**;
  it shows the plant running but can't control it.

## Safety instrumented functions (the interlock)

Real plants have **safety** systems that are supposed to be independent of normal
control — a high‑level switch that cuts an intake pump *no matter what the logic
says*. In this lab the "interlock" is modelled as a writable coil (11) to make a
point: **if your safety depends on logic an attacker can rewrite, it isn't safety.**
The `mb_safety` challenge has you defeat it and overflow a tank — a simulation of how
real tanks flood (e.g. the kind of event seen in real water/oil incidents).

## Further reading (offline‑friendly keywords)

Modbus application protocol spec · OpenPLC project · IEC 61131‑3 · Purdue/ISA‑95 ·
MITRE ATT&CK for ICS · the classic ICS incidents (Stuxnet, the 2015/2016 Ukraine grid
attacks, Oldsmar water). Search these when you have a connection — they map directly
onto what you did here.
