# Challenges (player guide)

**19 flags · 2650 points.** Flags are of the form `OTCTF{...}`. Submit them on the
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

## Access & Pivot (650 pts)

| # | Flag id | Title | Pts | Target | Objective |
|---|---------|-------|----:|--------|-----------|
| 1 | `recon` | Welcome to Blauwater | 50 | corporate web (IT) | Enumerate the exposed IT surface of the plant |
| 2 | `foothold` | A Foothold | 100 | jumpbox | Reuse leaked credentials to log into the engineering workstation |
| 3 | `pivot` | Crossing into OT | 150 | OT network | Reach services only routable from inside OT |
| 4 | `hmi_admin` | Operator Console | 100 | HMI | Log into the HMI that controls the plant |
| 5 | `plc_admin` | The PLC's Web Panel | 100 | PLC web | Access the PLC's management web interface |
| 6 | `jb_backup` | Backups Nobody Guards | 150 | jumpbox FS | Find sensitive data left world‑readable on the jumpbox |

## Modbus (1050 pts)

| # | Flag id | Title | Pts | Target | Objective |
|---|---------|-------|----:|--------|-----------|
| 7 | `mb_ascii` | Registers Tell Tales | 100 | PLC :502 | Read holding registers and decode non‑numeric data |
| 8 | `mb_coils` | A Message in Bits | 150 | PLC :502 | Enumerate coils and reconstruct data from bits |
| 9 | `mb_sniff` | Caught in the Act | 200 | OT traffic | Passively capture Modbus traffic and extract a transient value |
| 10 | `mb_write` | Write Access Is Impact | 200 | PLC :502 | See how an unauthenticated write changes device state |
| 11 | `mb_safety` | Bypassing the Interlock | 250 | PLC :502 + physics | Defeat a safety interlock and drive the plant unsafe |
| 12 | `mb_endian` | Byte Order Matters | 150 | PLC :502 | Decode register data stored with a swapped byte order |

## MQTT (450 pts)

| # | Flag id | Title | Pts | Target | Objective |
|---|---------|-------|----:|--------|-----------|
| 13 | `mqtt_wild` | Everyone's Listening | 100 | MQTT :1883 | Subscribe to an open broker and read retained messages |
| 14 | `mqtt_creds` | Secrets on the Bus | 150 | MQTT :1883 | Find credentials/secrets leaked over messaging |
| 15 | `mqtt_cmd` | Talking Back to the Bus | 200 | MQTT :1883 | Use the broker to send a command, not just read data |

## Forensics & Creative (500 pts)

| # | Flag id | Title | Pts | Target | Objective |
|---|---------|-------|----:|--------|-----------|
| 16 | `pcap` | The Incident Capture | 200 | jumpbox:/opt/engineering | Offline protocol forensics on a packet capture |
| 17 | `stego` | Backup of the Logic | 150 | jumpbox:/opt/engineering | Inspect a PLC program backup for hidden data |
| 18 | `web_source` | Hidden in the Markup | 50 | corporate web (IT) | Read client‑side source for developer leftovers |
| 19 | `historian` | The Historian Export | 100 | jumpbox:/opt/engineering | Sift a data export for something that isn't data |

---

New to these protocols? Read the [protocols primer](05-protocols-primer.md) and keep
the [tools cheat‑sheet](06-tools-cheatsheet.md) and [register map](07-register-map.md)
open while you play. Good hunting. 🚩
