#!/usr/bin/env python3
"""Generate the scoreboard's flag-hash file from .env (and optionally randomize).

Usage:
    python3 scripts/gen_flags.py                 # read .env -> write hashes
    python3 scripts/gen_flags.py --randomize     # replace flags in .env, then hash
    python3 scripts/gen_flags.py --env path/.env --out services/scoreboard/flag_hashes.json

The scoreboard container is built with ONLY the resulting flag_hashes.json, so
flag plaintext never lands in the thing players submit to.
"""
import argparse
import hashlib
import json
import os
import secrets
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "common"))

from otlab import challenges  # noqa: E402


def sha256(text):
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def parse_env(path):
    env = {}
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def randomize_env(path):
    """Rewrite every FLAG_* line in .env with a fresh random token."""
    words = [
        "pump", "valve", "tank", "coil", "scan", "relay", "drift", "purge",
        "setpoint", "ladder", "rung", "sensor", "bus", "poll", "latch",
    ]
    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()
    out = []
    changed = 0
    for line in lines:
        s = line.strip()
        if s.startswith("FLAG_") and "=" in s:
            key = s.split("=", 1)[0].strip()
            token = "%s_%s_%s" % (
                secrets.choice(words),
                secrets.choice(words),
                secrets.token_hex(3),
            )
            out.append("%s=OTCTF{%s}\n" % (key, token))
            changed += 1
        else:
            out.append(line)
    with open(path, "w", encoding="utf-8") as fh:
        fh.writelines(out)
    print("Randomized %d flags in %s" % (changed, path))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--env", default=os.path.join(ROOT, ".env"))
    ap.add_argument("--out",
                    default=os.path.join(ROOT, "services", "scoreboard",
                                         "flag_hashes.json"))
    ap.add_argument("--randomize", action="store_true",
                    help="replace every FLAG_* in .env with a random value first")
    args = ap.parse_args()

    if not os.path.exists(args.env):
        example = os.path.join(ROOT, ".env.example")
        sys.exit("No %s found. Run: cp %s %s" % (args.env, example, args.env))

    if args.randomize:
        randomize_env(args.env)

    env = parse_env(args.env)

    hashes = {}
    missing = []
    for c in challenges.CHALLENGES:
        var = challenges.env_var_for(c["id"])
        val = env.get(var)
        if not val:
            missing.append(var)
            continue
        hashes[c["id"]] = sha256(val)

    if missing:
        sys.exit("Missing flags in %s: %s" % (args.env, ", ".join(missing)))

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(hashes, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("Wrote %d flag hashes -> %s" % (len(hashes), args.out))
    print("Total points available: %d" % challenges.total_points())


if __name__ == "__main__":
    main()
