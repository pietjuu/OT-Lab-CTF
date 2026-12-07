#!/usr/bin/env bash
# Jumpbox entrypoint: provision the engineer account + artifacts from env (so
# flags stay runtime-configurable), start the root maintenance agent, run sshd.
set -e

USER_NAME="${CORP_SSH_USER:-engineer}"
USER_PASS="${CORP_SSH_PASS:-Summer2024!}"
HOME_DIR="/home/${USER_NAME}"

if ! id "$USER_NAME" >/dev/null 2>&1; then
  useradd -m -s /bin/bash "$USER_NAME"
fi
echo "${USER_NAME}:${USER_PASS}" | chpasswd

# --- foothold flag in the engineer's home ---------------------------------
echo "${FLAG_FOOTHOLD:-OTCTF{UNSET_FOOTHOLD}}" > "${HOME_DIR}/flag.txt"

cat > "${HOME_DIR}/README.txt" <<EOF
Blauwater engineering jumpbox
=============================
This workstation bridges the CORPORATE network and the plant OT network.

Handy tools already installed:
  nmap, tcpdump, mosquitto_sub / mosquitto_pub, curl, python3 (with pymodbus)

Notes:
  * The OT network is on a different subnet - check 'ip addr' and 'ip route'.
  * The PLC speaks Modbus/TCP on port 502; the HMI and SCADA are web apps.
  * Old engineering files (a logic backup, an incident capture) live in
    /opt/engineering.
  * A maintenance job talks to the PLC periodically. You can watch OT traffic
    leave this box with tcpdump.
EOF

# --- stego: logic backup with a base64 note (FLAG_STEGO) -------------------
mkdir -p /opt/engineering
cp /opt/seed/plant.st /opt/engineering/plant_backup.st
STEGO_B64="$(printf '%s' "${FLAG_STEGO:-OTCTF{UNSET_STEGO}}" | base64 | tr -d '\n')"
cat >> /opt/engineering/plant_backup.st <<EOF

(* ----------------------------------------------------------------
   engineer scratch note - DO NOT COMMIT
   personal reminder (base64): ${STEGO_B64}
   (production backup of PLC-01 logic, exported 2026-10-14)
   ---------------------------------------------------------------- *)
EOF

# --- forensic capture (FLAG_PCAP) -----------------------------------------
python3 /opt/seed/make_pcap.py /opt/engineering/capture.pcap \
  "${FLAG_PCAP:-OTCTF{UNSET_PCAP}}" >/dev/null 2>&1 || true

chown -R "${USER_NAME}:${USER_NAME}" "${HOME_DIR}" /opt/engineering
chmod 644 /opt/engineering/* 2>/dev/null || true

cat > /etc/motd <<EOF
================================================================
  Blauwater Engineering Jumpbox   (authorized use only)
  This host straddles the IT and OT networks. Tread carefully.
================================================================
EOF

# --- root-only maintenance agent (writes the transient sniff token) --------
# Keep the script + its env unreadable to the engineer user.
chmod 700 /opt/seed
if [ -n "${FLAG_MB_SNIFF:-}" ]; then
  FLAG_MB_SNIFF="${FLAG_MB_SNIFF}" PLC_HOST="${PLC_HOST:-plc}" \
    SNIFF_PERIOD="${SNIFF_PERIOD:-12}" \
    nohup python3 /opt/seed/maint_agent.py >/dev/null 2>&1 &
fi

echo "[jumpbox] ready: user=${USER_NAME}, OT maintenance agent running"
exec /usr/sbin/sshd -D -e
