#!/bin/bash
# Headless OpenPLC bring-up for the Blauwater lab:
#   1. populate the persistent volume (as the stock start script does)
#   2. install + compile the Blauwater control program
#   3. seed the DB so the runtime auto-starts with Modbus on :502
#   4. run the OpenPLC webserver (which auto-starts the runtime)
set -e

# 1. persistent volume population (first run only; mirrors stock start_openplc.sh)
if [ -d /docker_persistent ]; then
  mkdir -p /docker_persistent/st_files
  cp -n /workdir/webserver/dnp3_default.cfg        /docker_persistent/dnp3.cfg          2>/dev/null || true
  cp -n /workdir/webserver/openplc_default.db      /docker_persistent/openplc.db        2>/dev/null || true
  cp -n /workdir/webserver/active_program_default  /docker_persistent/active_program    2>/dev/null || true
  cp -n /workdir/webserver/st_files_default/*       /docker_persistent/st_files/         2>/dev/null || true
  cp -n /dev/null /docker_persistent/persistent.file 2>/dev/null || true
  cp -n /dev/null /docker_persistent/mbconfig.cfg    2>/dev/null || true
fi

cd /workdir/webserver

# 2. install + compile the Blauwater program (idempotent)
#    Invoke exactly as the OpenPLC runtime does: ./scripts/compile_program.sh
#    called from the webserver dir (the script cd's into scripts/ itself).
cp -f /workdir/webserver/st_files_default/plant.st st_files/plant.st
echo "[openplc] compiling plant.st ..."
./scripts/compile_program.sh plant.st || {
  echo "[openplc] compile FAILED"; exit 1; }
echo "plant.st" > active_program

# 3. seed the database: auto-run, lean protocols, program row carrying the flag
MODBUS_PORT="${MODBUS_PORT:-502}" \
FLAG_PLC_ADMIN="${FLAG_PLC_ADMIN:-OTCTF{UNSET_PLC}}" \
python3 - <<'PY'
import os, sqlite3, time
c = sqlite3.connect("openplc.db"); cur = c.cursor()
def setting(k, v):
    cur.execute("INSERT INTO Settings(Key,Value) VALUES(?,?) "
                "ON CONFLICT(Key) DO UPDATE SET Value=excluded.Value", (k, v))
setting("Start_run_mode", "true")
setting("Modbus_port", os.environ.get("MODBUS_PORT", "502"))
setting("Dnp3_port", "disabled")
setting("Enip_port", "disabled")
setting("snap7", "false")           # keep it lean for the Raspberry Pi
desc = ("Blauwater PLC-01 water-treatment logic. "
        "Maintenance note left in the project: %s"
        % os.environ.get("FLAG_PLC_ADMIN"))
cur.execute("DELETE FROM Programs WHERE File='plant.st'")
cur.execute("INSERT INTO Programs(Name,Description,File,Date_upload) "
            "VALUES(?,?,?,?)", ("Blauwater Plant", desc, "plant.st",
                                int(time.time())))
c.commit(); c.close()
print("[openplc] seeded openplc.db (auto-run, Modbus :%s)"
      % os.environ.get("MODBUS_PORT", "502"))
PY

# 4. run the webserver (auto-starts the runtime because Start_run_mode=true)
echo "[openplc] starting runtime + web UI (login: openplc / openplc)"
exec "/workdir/.venv/bin/python3" webserver.py
