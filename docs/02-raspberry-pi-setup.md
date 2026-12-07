# Running on a Raspberry Pi 4 (4 GB / 10 GB)

This lab is designed to fit a **Raspberry Pi 4 with 4 GB RAM and ~10 GB of free
storage**. The default **soft‑PLC** mode uses ≈ 1.5 GB RAM and a couple of GB of
images. Follow this guide and you'll be up in a few minutes.

> TL;DR: install Docker, clone the repo, `cp .env.example .env`, `make up`.

## 1. Operating system

Use **Raspberry Pi OS (64‑bit)** — Bookworm or newer, the *Lite* image is plenty
(no desktop needed). Flash it with Raspberry Pi Imager, enable SSH, and boot.

Check you're on 64‑bit (needed for the container images):

```bash
uname -m        # expect: aarch64
```

Update the base system:

```bash
sudo apt-get update && sudo apt-get -y upgrade
```

## 2. Install Docker + Compose

The official convenience script works on Pi OS:

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"      # run docker without sudo
# log out and back in (or: newgrp docker) so the group takes effect
docker --version
docker compose version               # the Compose *plugin* ships with Docker now
```

If `docker compose` is missing, install the plugin:

```bash
sudo apt-get install -y docker-compose-plugin
```

## 3. Get the lab

```bash
git clone https://github.com/pietjuu/OT-Lab-CTF.git
cd OT-Lab-CTF
cp .env.example .env
```

`.env` holds the ports, the (intentionally weak) credentials and the flags. It is
git‑ignored. You can edit ports if 8000/8080/8050/2222 clash with something.

## 4. Start it (soft‑PLC — recommended on the Pi)

```bash
make up            # == docker compose up -d --build
make ps            # watch everything reach "running"
```

First build pulls `python:3.11-slim`, `eclipse-mosquitto:2` and a Debian base for
the jumpbox, then builds the small app image. On a Pi 4 this is a few minutes and a
few hundred MB of downloads; later starts are seconds.

Find your Pi's IP (`hostname -I`) and browse from your laptop:

- `http://<pi-ip>:8080` — corporate site (start here)
- `http://<pi-ip>:8000` — scoreboard
- `http://<pi-ip>:8050` — SCADA
- `ssh engineer@<pi-ip> -p 2222` — the jumpbox (password is part of the game)

## 5. Optional: authentic OpenPLC mode

OpenPLC mode runs a real vendor runtime and is heavier. It needs a one‑time base
image built from the upstream OpenPLC repository (internet required for that build).
Full instructions: [plc/openplc/README.md](../plc/openplc/README.md). Then:

```bash
make up-openplc
```

On a 10 GB Pi, build the OpenPLC base once, then you can switch freely. If disk is
tight, stick with `soft` — the challenges and flags are identical.

## Resource notes for the Pi

- **RAM:** soft mode ≈ 1.5 GB; OpenPLC mode ≈ 2 GB. Both fit 4 GB. Per‑service
  `mem_limit`s in `docker-compose.yml` keep any one service from running away.
- **Disk:** keep an eye on it with `df -h` and `docker system df`. Reclaim space:
  ```bash
  docker system prune -af        # removes unused images/layers
  ```
- **SD‑card wear / performance:** an external USB‑SSD boot drive makes builds and
  Docker much happier than an SD card, but an SD card works for `soft` mode.
- **Headless:** everything is a web app or SSH — no GUI needed on the Pi.
- **Temperature:** building images spins the CPU up; a heatsink/fan is nice but not
  required for the short build.

## Stopping, resetting, updating

```bash
make down            # stop & remove containers (keeps images + scoreboard progress)
make reset           # also wipe scoreboard progress volume
git pull && make up  # update to a newer version of the lab
```

## Common Pi gotchas

| Symptom | Fix |
|---------|-----|
| `permission denied` on docker | You didn't re‑login after `usermod -aG docker`. `newgrp docker` or re‑login. |
| `exec format error` pulling images | You're on 32‑bit OS. Reflash the **64‑bit** image. |
| Build dies with "no space left on device" | `docker system prune -af`; use `soft` mode; consider USB‑SSD boot. |
| Ports already in use | Edit `PORT_*` in `.env`, `make reset && make up`. |
| Can't reach `:5000/:502/:1883` from laptop | Working as intended — those are OT‑only. Pivot via the jumpbox. |
