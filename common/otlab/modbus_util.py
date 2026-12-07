"""A small, forgiving Modbus/TCP client wrapper used by the field services
(plant simulator, HMI, SCADA dashboard, MQTT bridge).

It hides pymodbus connect/reconnect churn so services can start in any order
and simply retry until the PLC is up.
"""
import logging
import time

from pymodbus.client import ModbusTcpClient

from . import regmap

log = logging.getLogger("otlab.modbus")


class PlcClient:
    def __init__(self, host, port=regmap.MODBUS_PORT, unit=regmap.DEFAULT_UNIT,
                 timeout=2.0):
        self.host = host
        self.port = port
        self.unit = unit
        self.timeout = timeout
        self._c = None

    # -- connection management ------------------------------------------- #
    def _client(self):
        if self._c is None:
            self._c = ModbusTcpClient(self.host, port=self.port,
                                      timeout=self.timeout)
        if not self._c.connected:
            self._c.connect()
        return self._c

    def wait_until_up(self, tries=60, delay=1.0):
        """Block until the PLC answers a trivial read, or raise."""
        for _ in range(tries):
            try:
                if self.read_hr(regmap.HREG["PLANT_STATE"], 1) is not None:
                    return True
            except Exception:
                pass
            time.sleep(delay)
        raise RuntimeError("PLC at %s:%s never came up" % (self.host, self.port))

    def close(self):
        if self._c is not None:
            self._c.close()
            self._c = None

    # -- typed reads (return None on error) ------------------------------ #
    def read_hr(self, address, count):
        try:
            rr = self._client().read_holding_registers(address, count=count,
                                                        slave=self.unit)
            if rr.isError():
                return None
            return list(rr.registers)
        except Exception as exc:
            log.debug("read_hr(%s,%s) failed: %s", address, count, exc)
            self.close()
            return None

    def read_coils(self, address, count):
        try:
            rr = self._client().read_coils(address, count=count, slave=self.unit)
            if rr.isError():
                return None
            return [bool(b) for b in rr.bits[:count]]
        except Exception as exc:
            log.debug("read_coils failed: %s", exc)
            self.close()
            return None

    def read_di(self, address, count):
        try:
            rr = self._client().read_discrete_inputs(address, count=count,
                                                      slave=self.unit)
            if rr.isError():
                return None
            return [bool(b) for b in rr.bits[:count]]
        except Exception as exc:
            log.debug("read_di failed: %s", exc)
            self.close()
            return None

    def read_ir(self, address, count):
        try:
            rr = self._client().read_input_registers(address, count=count,
                                                      slave=self.unit)
            if rr.isError():
                return None
            return list(rr.registers)
        except Exception as exc:
            log.debug("read_ir failed: %s", exc)
            self.close()
            return None

    # -- typed writes (return True/False) -------------------------------- #
    def write_hr(self, address, values):
        if isinstance(values, int):
            values = [values]
        try:
            rr = self._client().write_registers(address, values, slave=self.unit)
            return not rr.isError()
        except Exception as exc:
            log.debug("write_hr failed: %s", exc)
            self.close()
            return False

    def write_coil(self, address, value):
        try:
            rr = self._client().write_coil(address, bool(value), slave=self.unit)
            return not rr.isError()
        except Exception as exc:
            log.debug("write_coil failed: %s", exc)
            self.close()
            return False

    def write_coils(self, address, values):
        try:
            rr = self._client().write_coils(address, [bool(v) for v in values],
                                            slave=self.unit)
            return not rr.isError()
        except Exception as exc:
            log.debug("write_coils failed: %s", exc)
            self.close()
            return False
