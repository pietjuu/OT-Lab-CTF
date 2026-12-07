#!/usr/bin/env python3
"""Engineering maintenance agent (runs on the jumpbox as root).

Every few seconds it writes a diagnostic token (FLAG_MB_SNIFF) into the PLC and
clears it again immediately. Because this traffic originates on the jumpbox, a
player who has a shell here can capture it with tcpdump on the OT interface -
but cannot simply read the flag, because this process runs as root and the
token comes from its (root-only) environment, not its command line.

Self-contained (no otlab import) so the jumpbox image stays minimal.
"""
import os
import time

from pymodbus.client import ModbusTcpClient

PLC_HOST = os.environ.get("PLC_HOST", "plc")
PLC_PORT = int(os.environ.get("PLC_PORT", "502"))
SNIFF_BASE = 250
LEN = 24
PERIOD = float(os.environ.get("SNIFF_PERIOD", "12"))
FLAG = os.environ.get("FLAG_MB_SNIFF", "OTCTF{UNSET_SNIFF}")


def to_regs(text, n):
    d = text.encode("ascii", "replace")[: n * 2]
    d = d + b"\x00" * (n * 2 - len(d))
    return [(d[i] << 8) | d[i + 1] for i in range(0, len(d), 2)]


def main():
    c = ModbusTcpClient(PLC_HOST, port=PLC_PORT, timeout=2)
    payload = to_regs(FLAG, LEN)
    while True:
        try:
            if c.connect():
                c.write_registers(SNIFF_BASE, payload, slave=1)
                time.sleep(0.2)
                c.write_registers(SNIFF_BASE, [0] * LEN, slave=1)
        except Exception:
            try:
                c.close()
            except Exception:
                pass
        time.sleep(PERIOD)


if __name__ == "__main__":
    main()
