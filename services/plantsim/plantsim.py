#!/usr/bin/env python3
"""Blauwater plant physics simulator + field agent.

Two jobs:

1. PHYSICS - reads the actuator coils the PLC sets, integrates a believable
   water-treatment process, and writes the resulting sensor values back into
   the PLC holding registers. The PLC reads those sensors and closes the loop.

2. FIELD AGENT - materialises the Modbus flags so they stay runtime-configurable
   in BOTH PLC modes (OpenPLC's compiled program never contains a flag string):
     * seeds FLAG_MB_ASCII (holding regs) and FLAG_MB_COILS (coil bits) at start
     * writes FLAG_MB_SNIFF to a scratch bank every ~15 s and clears it in the
       same breath -> readable only by capturing the wire
     * watches the diagnostic-unlock register -> publishes FLAG_MB_WRITE
     * watches for the latched UNSAFE state -> publishes FLAG_MB_SAFETY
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

RAW_IN = 35.0
TREAT = 22.0
DIST = 26.0


class Plant:
    def __init__(self):
        self.raw = 400.0
        self.clean = 520.0
        self.chem = 820.0
        self.temp = 200.0
        self.ph = 710.0
        self.turb = 120.0
        self.flow = 0.0
        self.pressure = 0.0

    def step(self, coils, state, dose_rate):
        running = state in (R.STATE_RUNNING, R.STATE_ALARM, R.STATE_UNSAFE)
        inflow = RAW_IN if (coils["PUMP_RAW"] and coils["VALVE_INLET"]) else 0.0
        treat = TREAT if (running and self.raw > 30 and self.clean < 1000) else 0.0
        dist = DIST if (coils["PUMP_DIST"] and coils["VALVE_OUTLET"]) else 0.0

        self.raw = max(0.0, min(1100.0, self.raw + inflow - treat))
        self.clean = max(0.0, min(1000.0, self.clean + treat - dist))

        if coils["DOSER"] and dose_rate > 0 and self.chem > 0:
            self.chem = max(0.0, self.chem - dose_rate * 0.02)
        else:
            self.chem = min(1000.0, self.chem + 0.05)

        if treat and coils["DOSER"] and self.chem > 0:
            target_turb = 40.0 + (0 if coils["UV_LAMP"] else 60.0)
        else:
            target_turb = 450.0
        self.turb += (target_turb - self.turb) * 0.08
        self.ph += ((700.0 + (dose_rate - 40) * 0.5) - self.ph) * 0.05
        self.temp += ((200.0 + (25.0 if coils["UV_LAMP"] else 0.0)) - self.temp) * 0.05 \
            + random.uniform(-2, 2)
        self.flow = min(2000.0, (treat + dist) * 3.0 + random.uniform(-3, 3))
        self.pressure = min(1000.0, self.clean * 0.8 + (260 if coils["PUMP_DIST"] else 0))

    def sensor_block(self):
        return [int(self.raw), int(self.clean), int(max(0, self.flow)),
                int(max(0, self.pressure)), int(self.temp), int(self.turb),
                int(self.ph), int(self.chem)]


class FieldAgent:
    """Materialises the Modbus flags against the PLC over Modbus."""

    def __init__(self, plc):
        self.plc = plc
        self.write_published = False
        self.safety_published = False

    def seed(self):
        self.plc.write_hr(R.FLAG_ASCII_BASE,
                          R.ascii_to_registers(flags.get_flag("mb_ascii"),
                                               R.FLAG_ASCII_LEN))
        bits = R.ascii_to_bits(flags.get_flag("mb_coils"))
        self.plc.write_coils(R.COIL_FLAG_BASE, [1 if b else 0 for b in bits])
        # mb_endian: same ASCII-in-registers idea, but each register's two bytes
        # are swapped (little-endian within the register), so a naive big-endian
        # read comes out scrambled -> teaches Modbus byte order.
        be = R.ascii_to_registers(flags.get_flag("mb_endian"), R.ENDIAN_LEN)
        swapped = [((r & 0xFF) << 8) | ((r >> 8) & 0xFF) for r in be]
        self.plc.write_hr(R.ENDIAN_BASE, swapped)
        log.info("seeded FLAG_MB_ASCII (hr %d), FLAG_MB_COILS (coils %d..%d), "
                 "FLAG_MB_ENDIAN (hr %d, byte-swapped)",
                 R.FLAG_ASCII_BASE, R.COIL_FLAG_BASE, R.COIL_FLAG_BASE + len(bits),
                 R.ENDIAN_BASE)

    def poll_triggers(self):
        trig = self.plc.read_hr(R.WRITE_TRIGGER, 1)
        if trig is not None:
            if trig[0] == R.WRITE_MAGIC and not self.write_published:
                self.plc.write_hr(R.WRITE_REVEAL_BASE,
                                  R.ascii_to_registers(flags.get_flag("mb_write"),
                                                       R.WRITE_REVEAL_LEN))
                self.write_published = True
                log.info("diagnostic unlock -> FLAG_MB_WRITE published")
            elif trig[0] != R.WRITE_MAGIC and self.write_published:
                self.plc.write_hr(R.WRITE_REVEAL_BASE, [0] * R.WRITE_REVEAL_LEN)
                self.write_published = False

        state = self.plc.read_hr(R.HREG["PLANT_STATE"], 1)
        if state is not None and state[0] == R.STATE_UNSAFE and not self.safety_published:
            self.plc.write_hr(R.SAFETY_REVEAL_BASE,
                              R.ascii_to_registers(flags.get_flag("mb_safety"),
                                                   R.SAFETY_REVEAL_LEN))
            self.safety_published = True
            log.info("UNSAFE latched -> FLAG_MB_SAFETY published")


def main():
    plc = PlcClient(PLC_HOST, PLC_PORT)
    log.info("waiting for PLC at %s:%d ...", PLC_HOST, PLC_PORT)
    plc.wait_until_up()
    log.info("PLC is up - seeding flags and starting physics loop")

    plant = Plant()
    agent = FieldAgent(plc)
    agent.seed()

    while True:
        raw_coils = plc.read_coils(0, 7)
        state_hr = plc.read_hr(R.HREG["PLANT_STATE"], 1)
        dose_hr = plc.read_hr(R.HREG["CMD_DOSE_RATE"], 1)
        if raw_coils is None or state_hr is None:
            time.sleep(TICK)
            continue

        coils = {k: raw_coils[R.COIL[k]] for k in
                 ("PUMP_RAW", "PUMP_DIST", "VALVE_INLET", "VALVE_OUTLET",
                  "DOSER", "UV_LAMP")}
        plant.step(coils, state_hr[0], dose_hr[0] if dose_hr else 40)
        plc.write_hr(R.HREG["SENS_TANK_RAW"], plant.sensor_block())

        agent.poll_triggers()
        time.sleep(TICK)


if __name__ == "__main__":
    main()
