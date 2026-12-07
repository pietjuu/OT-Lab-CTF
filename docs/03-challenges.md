# Challenges (player guide)

**14 flags · 2000 points.** Flags are of the form `OTCTF{...}`. Submit them on the
**scoreboard** at `:8000`, which tracks your score and offers progressive hints for
every challenge. This page has **no solutions** — if you want the answer key, that's
the instructor's [walkthrough](04-walkthrough.md) (spoilers).

## Rules of engagement

- Everything you need is inside the lab. No external services, no brute‑forcing
  required (weak/default creds are *findable*, not guessable‑by‑force).
- Start on the **corporate website** (`:8080`) and the host's open ports. Work your
  way in. Most of the plant is only reachable **after you pivot** through the
  jumpbox.
- You may watch the plant on **SCADA** (`:8050`) without pivoting, but controlling it
  — and most Modbus/MQTT flags — means getting onto the OT network.
- The scoreboard's hints unlock the intended path without giving away the flag.

## How to begin

1. Treat the lab host as your target. **Scan it** — which ports answer?
2. Browse the corporate site. Look past the page body: **headers**, `robots.txt`,
   "files that shouldn't have shipped".
3. Something there gets you a **login** on the engineering jumpbox.
4. From the jumpbox you'll find a **second network**. Enumerate it — that's OT.
5. From OT: talk Modbus to the PLC, subscribe to MQTT, read the HMI/PLC web panels,
   and dig through the engineer's old files.

---

## Access & Pivot (500 pts)

| # | Flag id | Title | Pts | Target | Objective |
|---|---------|-------|----:|--------|-----------|
| 1 | `recon` | Welcome to Blauwater | 50 | corporate web (IT) | Enumerate the exposed IT surface of the plant |
| 2 | `foothold` | A Foothold | 100 | jumpbox | Reuse leaked credentials to log into the engineering workstation |
| 3 | `pivot` | Crossing into OT | 150 | OT network | Reach services only routable from inside OT |
| 4 | `hmi_admin` | Operator Console | 100 | HMI | Log into the HMI that controls the plant |
| 5 | `plc_admin` | The PLC's Web Panel | 100 | PLC web | Access the PLC's management web interface |

## Modbus (900 pts)

| # | Flag id | Title | Pts | Target | Objective |
|---|---------|-------|----:|--------|-----------|
| 6 | `mb_ascii` | Registers Tell Tales | 100 | PLC :502 | Read holding registers and decode non‑numeric data |
| 7 | `mb_coils` | A Message in Bits | 150 | PLC :502 | Enumerate coils and reconstruct data from bits |
| 8 | `mb_sniff` | Caught in the Act | 200 | OT traffic | Passively capture Modbus traffic and extract a transient value |
| 9 | `mb_write` | Write Access Is Impact | 200 | PLC :502 | See how an unauthenticated write changes device state |
| 10 | `mb_safety` | Bypassing the Interlock | 250 | PLC :502 + physics | Defeat a safety interlock and drive the plant unsafe |

## MQTT (250 pts)

| # | Flag id | Title | Pts | Target | Objective |
|---|---------|-------|----:|--------|-----------|
| 11 | `mqtt_wild` | Everyone's Listening | 100 | MQTT :1883 | Subscribe to an open broker and read retained messages |
| 12 | `mqtt_creds` | Secrets on the Bus | 150 | MQTT :1883 | Find credentials/secrets leaked over messaging |

## Forensics & Creative (350 pts)

| # | Flag id | Title | Pts | Target | Objective |
|---|---------|-------|----:|--------|-----------|
| 13 | `pcap` | The Incident Capture | 200 | jumpbox:/opt/engineering | Offline protocol forensics on a packet capture |
| 14 | `stego` | Backup of the Logic | 150 | jumpbox:/opt/engineering | Inspect a PLC program backup for hidden data |

---

New to these protocols? Read the [protocols primer](05-protocols-primer.md) and keep
the [tools cheat‑sheet](06-tools-cheatsheet.md) and [register map](07-register-map.md)
open while you play. Good hunting. 🚩
