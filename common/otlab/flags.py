"""Flag helpers.

Flag *plaintext* is only ever read from environment variables, which
docker-compose injects into the individual target services from your local
.env file. This module is imported by target services (plant simulator,
jumpbox tooling, mqtt bridge, soft-PLC, ...) so they can embed the specific
flag(s) they are responsible for.

The scoreboard does NOT use this module; it only ever sees SHA-256 hashes.
"""
import hashlib
import os

from . import challenges


def sha256(text):
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def get_flag(challenge_id, default=None):
    """Return the plaintext flag for a challenge from the environment.

    Falls back to a clearly-marked placeholder so a mis-configured service
    still starts (and the placeholder never validates on the scoreboard).
    """
    var = challenges.env_var_for(challenge_id)
    val = os.environ.get(var)
    if val:
        return val.strip()
    if default is not None:
        return default
    return "OTCTF{UNSET_%s}" % challenge_id.upper()


def all_flags_from_env():
    """Return {challenge_id: plaintext} for every flag present in the env."""
    out = {}
    for c in challenges.CHALLENGES:
        var = challenges.env_var_for(c["id"])
        if os.environ.get(var):
            out[c["id"]] = os.environ[var].strip()
    return out
