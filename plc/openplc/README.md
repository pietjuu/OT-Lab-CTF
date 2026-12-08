# OpenPLC mode — authentic PLC runtime

By default the lab runs a lightweight Python **soft‑PLC**. This directory is the
optional **`openplc` mode**: the plant is controlled by the real
[OpenPLC v3](https://github.com/thiagoralves/OpenPLC_v3) runtime executing an
IEC 61131‑3 **Structured‑Text** program, [`program/plant.st`](program/plant.st),
with the genuine OpenPLC web UI.

The Modbus map, the challenges and the flags are **identical** to soft mode — only
the thing executing the control logic changes.

> **Which should I use?** On a Raspberry Pi, **soft mode is the recommended, fully
> tested default** and is much lighter. Use OpenPLC mode when you specifically want
> the experience of a real vendor runtime and its web UI.
>
> **Note:** OpenPLC v3 is end‑of‑life (superseded by OpenPLC Runtime v4). It is used
> here as the "authentic legacy PLC" option — which is itself realistic for OT.

---

## Step 1 — build the OpenPLC base image (one time)

OpenPLC mode builds on a base image tagged `openplc:v3`. You build that once from the
upstream repository. This needs internet access (apt, pip, git submodules) and, on a
Pi, **10–20 minutes** and a couple of GB — it compiles the runtime and the MatIEC ST
compiler for your architecture (arm64 works).

```bash
git clone https://github.com/thiagoralves/OpenPLC_v3.git
cd OpenPLC_v3
docker build -t openplc:v3 .
cd ..
```

That upstream `Dockerfile` runs `./install.sh docker`, which installs dependencies,
builds the runtime into `/workdir`, creates the Python virtualenv at `/workdir/.venv`
and prepares the `*_default` seed files the Blauwater entrypoint expects.

> Prefer a different tag or a pre‑built image? Pass it through:
> `OPENPLC_BASE=myrepo/openplc:mytag make up-openplc` (the lab's
> [`Dockerfile`](Dockerfile) takes an `OPENPLC_BASE` build arg).

## Step 2 — run the lab in OpenPLC mode

```bash
make up-openplc        # == COMPOSE_PROFILES=openplc docker compose up -d --build
make ps
```

This builds [`plc/openplc/Dockerfile`](Dockerfile) (a thin layer over `openplc:v3`
that adds `plant.st` and the headless entrypoint) and starts it as the `plc` service.
Everything else (plantsim, HMI, SCADA, MQTT, jumpbox, scoreboard) is unchanged.

- **PLC web UI / `plc_admin` flag:** reachable on the OT network at `http://plc:8080`
  — default OpenPLC login **`openplc` / `openplc`**. The Blauwater program name/notes
  (carrying the flag) are visible in the Programs page.
- **Modbus/TCP:** `plc:502`, auto‑started.

Switch back to soft mode anytime with `make up` (set `COMPOSE_PROFILES=soft`).

---

## How the headless bring‑up works

[`entrypoint.sh`](entrypoint.sh) makes the interactive OpenPLC runtime boot
unattended and run our program:

1. **Populate the persistent volume** (`/docker_persistent`) exactly as upstream's
   generated `start_openplc.sh` does (seed DB, configs, `st_files`).
2. **Install + compile** `plant.st` via the stock `./scripts/compile_program.sh`
   (run from `/workdir/webserver`, exactly as the runtime invokes it).
3. **Seed `openplc.db`** so the runtime auto‑starts with the right settings:
   `Start_run_mode=true`, `Modbus_port=502`, DNP3/EtherNet‑IP/snap7 disabled (lean
   for the Pi), and a `Programs` row whose description carries the `plc_admin` flag.
4. **Run the web server** with the runtime's own venv
   (`/workdir/.venv/bin/python3 webserver.py`), which auto‑starts the control runtime
   because `Start_run_mode=true`.

The flags themselves are **not** in `plant.st` — they're materialised at runtime by
the plant simulator's field agent into Modbus registers/coils, so they behave the
same in both PLC modes. See [docs/01-architecture.md](../../docs/01-architecture.md).

## The control program

[`program/plant.st`](program/plant.st) implements the same logic as the soft‑PLC:
hysteresis control around the setpoints, maintenance/manual mode, the safety
interlock, alarms, and the latched UNSAFE state. Located variables map 1:1 to the
[register map](../../docs/07-register-map.md):

- coils → `%QX` (`%QX0.0`=coil 0 … `%QX3.3`=coil 27)
- holding registers → `%QW` (`%QW0‑6` setpoints, `%QW20‑27` sensors, `%QW40‑44` status)

The closed loop works because OpenPLC exposes `%QW` holding registers for external
read **and** write: the plant simulator writes sensor registers, the ST program reads
them each 100 ms scan, computes actuators/status, and the HMI/SCADA read/write the
same map — standard OpenPLC/SCADA integration.

---

## Validation status (be honest with yourself)

The **soft‑PLC path is fully tested end‑to‑end** (all 19 flags, closed control loop,
segmentation, dashboards). OpenPLC mode is built on the **authentic upstream runtime**
and its integration here has been **statically validated** against the OpenPLC v3
source: the DB schema and settings keys, the `compile_program.sh` invocation, the
`st_files_default` placement, the venv/webserver launch path, and every `%QX`/`%QW`
address versus the register map. The one thing that can only be confirmed on *your*
build is the first live boot (compile + auto‑run) on your hardware — so when you first
run `make up-openplc`, sanity‑check with:

```bash
docker compose logs plc | grep -Ei 'compil|modbus|seeded|runtime'   # compile + seed OK?
# from the jumpbox:
curl -s -u openplc:openplc http://plc:8080/ | head        # web UI up
python3 -c "from pymodbus.client import ModbusTcpClient as C;\
k=C('plc',port=502);k.connect();print(k.read_holding_registers(20,8,slave=1).registers)"  # sensors non-zero => loop running
```

If the sensor registers (20..27) are changing, the closed loop is running and all the
Modbus challenges resolve exactly as in soft mode.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `openplc:v3: pull access denied` / image not found | You skipped Step 1 — build the base image first. |
| Base build fails on the Pi | Ensure 64‑bit OS and internet; it needs apt/pip/git. Retry; it's long. |
| `compile FAILED` in `plc` logs | The ST compiler couldn't build `plant.st` — check the logs; ensure the base image built cleanly. |
| Modbus `:502` refused | Give it ~20 s after start; confirm `Start_run_mode=true` seeded (see logs). |
| Pi runs out of RAM/disk | Use soft mode (`make up`); OpenPLC is the heavy option. |
