# Blauwater OT‑Lab‑CTF 🚰🚩

A small, self‑contained **Operational Technology (OT) / ICS security lab**, built
as a capture‑the‑flag, that runs on a single **Raspberry Pi 4 (4 GB)**.

You play the role of an attacker who lands on a water‑utility's corporate network
and has to **work inward** — through a jumpbox, across a network boundary, and
into the plant floor — learning how **Modbus/TCP**, **MQTT**, HMIs, SCADA and PLCs
behave (and fail) along the way. Everything is a realistic‑but‑tiny simulation of
the fictional **"Blauwater"** drinking‑water treatment plant.

> **This lab is for learning.** It is built to be *deliberately* insecure so you
> can practise recognising and exploiting real OT weaknesses in a safe place.

---

## ⚠️ Safety, ethics & scope

- **Run it only on an isolated network you own** (your Pi, a home lab, a VM).
  The services ship with default credentials and no authentication *on purpose*.
  Do not expose them to the internet.
- The "plant" is a **software simulation**. No real pumps, valves or chemicals are
  involved. The `mb_safety` challenge shows how an interlock bypass *would* flood a
  tank — the lesson is why those interlocks matter, not how to harm anything real.
- The techniques here are for **authorised testing and education only**. Attacking
  systems you do not own or have permission to test is illegal. Real ICS/SCADA
  networks run things people depend on — treat them with care.

---

## What you'll learn

- How to **enumerate and pivot** from IT into a segmented OT network.
- Reading and **writing** Modbus/TCP with no authentication — and why "write" means
  "physical impact".
- Pulling secrets off an **open MQTT broker** (retained messages, IT/OT data leaks).
- **Passive capture** of plant traffic and offline protocol forensics (Wireshark,
  `tcpdump`, `strings`).
- How **HMIs, SCADA views and PLC web panels** are typically (mis)configured.
- The difference between a **soft‑PLC** and a real **OpenPLC** runtime executing an
  IEC 61131‑3 Structured‑Text program.

---

## The scenario

**Blauwater** exposes a corporate website and an engineering jumpbox to the
"internet" (your Pi's host ports). The plant's control network — PLC, HMI, SCADA,
MQTT broker — lives on a **separate OT subnet that is not published**. The only way
in is to pivot through the dual‑homed jumpbox, exactly like a real flat‑ish OT
network.

```
            YOUR MACHINE (the "internet")
                       │  published host ports
      ┌────────────────┼───────────────────────────┐
      │        IT  —  blauwater_it  172.29.0.0/24   │
      │   :8080 corporate web     :8000 scoreboard  │
      │                                             │
      │            ┌──────────────┐                 │
      │            │   jumpbox     │  :2222 (ssh)   │  ← the ONLY dual‑homed host
      │            │ (engineering) │                 │     = your pivot
      │            └──────┬───────┘                 │
      └───────────────────┼─────────────────────────┘
                          │  (no routing between subnets except via the jumpbox)
      ┌───────────────────┼─────────────────────────┐
      │        OT  —  blauwater_ot  172.30.0.0/24   │
      │  plc:502 (Modbus) + web   hmi:5000          │
      │  scada:8050 (published)   mqtt:1883         │
      │  plantsim (physics)       mqtt_bridge       │
      └─────────────────────────────────────────────┘
```

**Published to the host:** `corporate :8080`, `scoreboard :8000`, `scada :8050`,
`jumpbox ssh :2222`. Everything else is reachable **only after you pivot**.

See [docs/01-architecture.md](docs/01-architecture.md) for the full breakdown.

---

## Quickstart

You need **Docker** and the **Docker Compose plugin**. On a Raspberry Pi follow
[docs/02-raspberry-pi-setup.md](docs/02-raspberry-pi-setup.md) first; on any other
Linux/macOS Docker host:

```bash
git clone https://github.com/pietjuu/OT-Lab-CTF.git
cd OT-Lab-CTF
cp .env.example .env          # copy the config (flags live here; .env is git‑ignored)
make up                       # build + start the soft‑PLC lab
```

Then open:

| URL | What |
|-----|------|
| http://localhost:8000 | **Scoreboard** — the 19 challenges + submit flags |
| http://localhost:8080 | **Corporate website** — your starting point (recon) |
| http://localhost:8050 | **SCADA** — watch the plant run (read‑only) |
| `ssh engineer@localhost -p 2222` | the **jumpbox** (you have to find the password) |

Stop / reset:

```bash
make down          # stop & remove containers
make reset         # also wipe scoreboard progress
make logs          # follow logs
make ps            # container status
```

> First `make up` builds a few images and, in OpenPLC mode, pulls/compiles the
> runtime — give it a few minutes on a Pi. Subsequent starts are fast.

---

## Choosing the PLC: soft‑PLC vs OpenPLC

The lab ships with two interchangeable PLC implementations, selected by a Docker
Compose profile (`COMPOSE_PROFILES` in `.env`). **The Modbus map, the challenges
and the flags are identical** either way.

| | `soft` (default) | `openplc` |
|---|---|---|
| What it is | A lightweight Python/pymodbus soft‑PLC | The **real OpenPLC v3 runtime** executing an IEC 61131‑3 **Structured‑Text** program ([`plant.st`](plc/openplc/program/plant.st)) |
| Image size / RAM | Tiny (~160 MB limit) | Larger (~700 MB limit) |
| Best for | **Raspberry Pi**, fast iteration, fully tested | Experiencing an authentic vendor PLC + its web UI |
| Start with | `make up` | `make up-openplc` |

OpenPLC mode needs a one‑time base‑image build — see
[plc/openplc/README.md](plc/openplc/README.md). On a 10 GB Pi, `soft` is the
recommended default.

---

## The CTF

**19 flags, 2650 points**, in four categories. Flags look like `OTCTF{...}`.
Submit them on the scoreboard (`:8000`), which stores only SHA‑256 hashes and shows
your progress and progressive hints.

| Category | Flags | Theme |
|---|---|---|
| **Access & Pivot** | 6 | Recon → leaked creds → foothold → cross into OT → HMI/PLC logins → a readable root backup |
| **Modbus** | 6 | ASCII in registers, bits in coils, byte‑order decode, sniffing transient writes, unauth write impact, safety‑interlock bypass |
| **MQTT** | 3 | Open broker, retained secrets, and a command channel you can publish to |
| **Forensics & Creative** | 4 | HTML‑comment leak, offline PCAP analysis, base64 "stego", a historian CSV export |

- Players: [docs/03-challenges.md](docs/03-challenges.md) (no spoilers).
- Instructors / answer key: [docs/04-walkthrough.md](docs/04-walkthrough.md)
  (**full solutions and flag values** — spoilers!).

### Where do I start, and from where do I play?
Start by scanning the host and browsing the **corporate website** (`:8080`). It
leaks what you need to SSH into the **jumpbox** (`:2222`). From the jumpbox you can
reach the OT network and do everything else. You *can* watch the plant on the
SCADA view without pivoting, but **controlling** it — and most Modbus/MQTT flags —
requires getting onto OT. That is the lesson.

### Playing "blind" (no answer key in `.env`)
The default flags double as the instructor key. To generate fresh random flags so
nobody can read them from the repo:

```bash
python3 scripts/gen_flags.py --randomize   # rewrites FLAG_* in .env
make reset && make up                      # restart with the new flags
```

---

## Documentation

| Doc | For |
|-----|-----|
| [01 · Architecture](docs/01-architecture.md) | Networks, services, data flow, flag design |
| [02 · Raspberry Pi setup](docs/02-raspberry-pi-setup.md) | Install on a Pi 4 (4 GB / 10 GB) |
| [03 · Challenges](docs/03-challenges.md) | Player challenge list (no spoilers) |
| [04 · Walkthrough](docs/04-walkthrough.md) | **Instructor answer key** (spoilers) |
| [05 · Protocols primer](docs/05-protocols-primer.md) | Modbus, MQTT & OT concepts |
| [06 · Tools cheat‑sheet](docs/06-tools-cheatsheet.md) | nmap, modbus, mqtt, capture tools |
| [07 · Register map](docs/07-register-map.md) | The Modbus map reference |
| [plc/openplc/README](plc/openplc/README.md) | Building & running the OpenPLC runtime |

---

## Troubleshooting

- **A service didn't come up:** `make ps`, then `docker compose logs <service>`.
- **Can't reach OT services from your laptop:** that's by design — pivot through the
  jumpbox (`ssh -p 2222`). Only `:8000/:8080/:8050/:2222` are published.
- **Out of disk on the Pi:** use `soft` mode, run `docker system prune -af`, and see
  the Pi setup doc. OpenPLC images are the biggest consumers.
- **Flags rejected after editing `.env`:** re‑hash with `make flags` (or
  `python3 scripts/gen_flags.py`) and `make reset`.

---

## Repository layout

```
common/otlab/     shared library: register map, challenges, flag helpers, modbus client
plc/softplc/      Python soft‑PLC (default)
plc/openplc/      OpenPLC runtime mode: Dockerfile, entrypoint, plant.st (Structured Text)
services/
  plantsim/       plant physics simulator + flag "field agent"
  hmi/            operator HMI (sends commands to the PLC)
  scada/          read‑only plant dashboard
  scoreboard/     CTF scoreboard
  corporate/      IT corporate website (recon start point)
  mqtt/           Mosquitto broker config
  mqtt_bridge/    publishes telemetry + the MQTT flags
jumpbox/          the dual‑homed pivot: tools, maintenance agent, PCAP generator
scripts/          flag hashing / randomising
docs/             all documentation
docker-compose.yml  Makefile  .env.example  requirements.txt
```

---

## Credits & licence

Built as an educational OT security lab. OpenPLC is © Thiago Alves and contributors
(GPLv3), used here as an optional authentic‑runtime mode. This repository is
released under the **MIT License** — see [LICENSE](LICENSE). Use responsibly.
