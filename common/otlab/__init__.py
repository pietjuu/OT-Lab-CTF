"""otlab - shared helpers for the Blauwater OT-Lab-CTF.

This package is the single source of truth for:
  * the Modbus register map (regmap.py) used by the PLC, plant simulator,
    HMI, SCADA dashboard and the Modbus challenges, and
  * the CTF challenge catalogue (challenges.py) used by the scoreboard and docs.

Nothing in this package contains flag plaintext. Flags are injected into the
individual *target* services at runtime through environment variables (see
.env.example) so that the scoreboard only ever handles SHA-256 hashes.
"""

__all__ = ["regmap", "challenges", "flags"]
