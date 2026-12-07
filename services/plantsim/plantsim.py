#!/usr/bin/env python3
"""Blauwater plant physics simulator.

Acts as the 'field' side of the plant: it reads the actuator coils the PLC
sets, integrates a simple but believable water-treatment process, and writes
the resulting sensor values back into the PLC's holding registers. The PLC
reads those sensors and closes the control loop.

It also runs a 'maintenance poller' that writes a diagnostic code (the
FLAG_MB_SNIFF flag) into a scratch register every few seconds. The PLC wipes
that register on its next scan, so the only reliable way to recover the code
is to capture it on the wire (challenge: mb_sniff).
"""
import logging
import os
import random
import time

from otlab import regmap as R
from otlab import flags
from otlab.modbus_util import PlcClient

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s plantsim %(levelname)s %(message)s")
log = logging.getLogger("plantsim")

PLC_HOST = os.environ.get("PLC_HOST", "plc")
PLC_PORT = int(os.environ.get("PLC_PORT", R.MODBUS_PORT))
TICK = float(os.environ.get("SIM_TICK", "1.0"))
SNIFF_PERIOD = float(os.environ.get("SNIFF_PERIOD", "15"))

# Flow rates, in level-units (0..1000 == 0..100%) per tick
RAW_IN = 35.0     # raw-water intake while pump+inlet valve on
TREAT = 22.0      # raw -> clean transfer while running
DIST = 26.0       # clean -> distribution while dist pump+outlet valve on


class Plant:
    def __init__(self):
        self.raw = 400.0
        self.clean = 520.0
        self.chem = 820.0
        self.temp = 200.0       # 20.0 C
        self.ph = 710.0         # 7.10
        self.turb = 120.0       # NTU*10
        self.flow = 0.0
        self.pressure = 0.0

    def step(self, coils, state, dose_rate):
        pump_raw = coils["PUMP_RAW"]
        valve_in = coils["VALVE_INLET"]
        pump_dist = coils["PUMP_DIST"]
        valve_out = coils["VALVE_OUTLET"]
        doser = coils["DOSER"]
        uv = coils["UV_LAMP"]

        running = state in (R.STATE_RUNNING, R.STATE_ALARM, R.STATE_UNSAFE)

        inflow = RAW_IN if (pump_raw and valve_in) else 0.0
        treat = TREAT if (running and self.raw > 30 and self.clean < 1000) else 0.0
        dist = DIST if (pump_dist and valve_out) else 0.0

        self.raw = max(0.0, min(1100.0, self.raw + inflow - treat))
        self.clean = max(0.0, min(1000.0, self.clean + treat - dist))

        # Chemical consumption / slow refill
        if doser and dose_rate > 0 and self.chem > 0:
            self.chem = max(0.0, self.chem - dose_rate * 0.02)
        else:
            self.chem = min(1000.0, self.chem + 0.05)

        # Turbidity: good treatment (chem + uv) drives it down, else it rises
        if treat and doser and self.chem > 0:
            target_turb = 40.0 + (0 if uv else 60.0)
        else:
            target_turb = 450.0
        self.turb += (target_turb - self.turb) * 0.08

        # pH drifts toward neutral, nudged by dose
        target_ph = 700.0 + (dose_rate - 40) * 0.5
        self.ph += (target_ph - self.ph) * 0.05

        # Temperature: ambient with slight UV warming + noise
        target_temp = 200.0 + (25.0 if uv else 0.0)
        self.temp += (target_temp - self.temp) * 0.05 + random.uniform(-2, 2)

        # Derived signals
        self.flow = min(2000.0, (treat + dist) * 3.0 + random.uniform(-3, 3))
        self.pressure = min(1000.0, self.clean * 0.8 + (260 if pump_dist else 0))

    def sensors(self):
        return {
            "SENS_TANK_RAW": int(self.raw),
            "SENS_TANK_CLEAN": int(self.clean),
            "SENS_FLOW": int(max(0, self.flow)),
            "SENS_PRESSURE": int(max(0, self.pressure)),
            "SENS_TEMP": int(self.temp),
            "SENS_TURBIDITY": int(self.turb),
            "SENS_PH": int(self.ph),
            "SENS_CHEM": int(self.chem),
        }


def main():
    plc = PlcClient(PLC_HOST, PLC_PORT)
    log.info("waiting for PLC at %s:%d ...", PLC_HOST, PLC_PORT)
    plc.wait_until_up()
    log.info("PLC is up - starting physics loop")

    plant = Plant()
    sniff_regs = R.ascii_to_registers(flags.get_flag("mb_sniff"), R.SNIFF_LEN)
    last_sniff = 0.0

    while True:
        # Read actuator coils 0..6
        raw_coils = plc.read_coils(0, 7)
        state_hr = plc.read_hr(R.HREG["PLANT_STATE"], 1)
        dose_hr = plc.read_hr(R.HREG["CMD_DOSE_RATE"], 1)
        if raw_coils is None or state_hr is None:
            time.sleep(TICK)
            continue

        coils = {
            "PUMP_RAW": raw_coils[R.COIL["PUMP_RAW"]],
            "PUMP_DIST": raw_coils[R.COIL["PUMP_DIST"]],
            "VALVE_INLET": raw_coils[R.COIL["VALVE_INLET"]],
            "VALVE_OUTLET": raw_coils[R.COIL["VALVE_OUTLET"]],
            "DOSER": raw_coils[R.COIL["DOSER"]],
            "UV_LAMP": raw_coils[R.COIL["UV_LAMP"]],
        }
        dose_rate = dose_hr[0] if dose_hr else 40

        plant.step(coils, state_hr[0], dose_rate)

        s = plant.sensors()
        # Write the sensor block in address order (SENS_TANK_RAW..SENS_CHEM)
        base = R.HREG["SENS_TANK_RAW"]
        ordered = [
            s["SENS_TANK_RAW"], s["SENS_TANK_CLEAN"], s["SENS_FLOW"],
            s["SENS_PRESSURE"], s["SENS_TEMP"], s["SENS_TURBIDITY"],
            s["SENS_PH"], s["SENS_CHEM"],
        ]
        plc.write_hr(base, ordered)

        # Maintenance poller -> transient flag on the wire (challenge mb_sniff)
        now = time.time()
        if now - last_sniff >= SNIFF_PERIOD:
            plc.write_hr(R.SNIFF_BASE, sniff_regs)
            last_sniff = now
            log.info("maintenance diagnostic written (raw=%.0f%% clean=%.0f%%)",
                     plant.raw / 10, plant.clean / 10)

        time.sleep(TICK)


if __name__ == "__main__":
    main()
