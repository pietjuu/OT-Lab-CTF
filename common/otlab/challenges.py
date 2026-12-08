"""The CTF challenge catalogue for the Blauwater OT-Lab.

This module contains NO flag plaintext and NO hashes - only the human-facing
description, learning objective and progressive hints for each challenge. The
scoreboard renders this list and verifies submissions against a separately
generated hash file (services/scoreboard/flag_hashes.json).

Each challenge `id` must have a matching FLAG_<ID_UPPER> entry in .env.
"""

# Categories, in display order, with a one-line teaching summary.
CATEGORIES = [
    ("access", "Access & Pivot",
     "Work from the corporate network into the segmented OT network."),
    ("modbus", "Modbus",
     "Modbus/TCP has no authentication and no encryption. Learn what that means."),
    ("mqtt", "MQTT",
     "A common IT/OT-convergence protocol - and a common data-leak."),
    ("creative", "Forensics & Creative",
     "Capture data, analyse it offline, and think like an attacker."),
]

# id, category, title, points, target, objective, description, hints[]
CHALLENGES = [
    # ---------------------------- ACCESS --------------------------------- #
    dict(
        id="recon", category="access", title="Welcome to Blauwater", points=50,
        target="corporate web (IT)",
        objective="Enumerate the exposed IT surface of the plant.",
        description=(
            "The Blauwater facility exposes a small corporate web server. "
            "Scan the lab host, find the site, and look closely at what the "
            "server tells you - not every secret is in the visible page body."),
        hints=[
            "nmap -sV the lab host. Which TCP ports answer?",
            "Look at HTTP response *headers* and common files like /robots.txt, "
            "and view the page source / HTML comments.",
        ],
    ),
    dict(
        id="foothold", category="access", title="A Foothold", points=100,
        target="jumpbox (engineering workstation)",
        objective="Reuse leaked credentials to log into the engineering workstation.",
        description=(
            "Engineers are human. Somewhere on the corporate side a set of "
            "credentials was left where it should not have been. Find them and "
            "use them to SSH into the engineering jumpbox, then read the flag in "
            "the engineer's home directory."),
        hints=[
            "The corporate web server leaks more than one useful thing. Diff what "
            "you found during recon against a login you can reach.",
            "SSH is published on the lab host on a non-standard port - check your "
            "nmap output. Username and password both come from the IT side.",
            "Once in: `cat ~/flag.txt`.",
        ],
    ),
    dict(
        id="pivot", category="access", title="Crossing into OT", points=150,
        target="OT network (SCADA / HMI)",
        objective="Reach services that are only routable from inside the OT network.",
        description=(
            "The plant's control systems live on a separate network the Internet "
            "cannot reach directly. From the jumpbox you now straddle both "
            "networks. Discover the OT subnet, enumerate it, and prove you reached "
            "the control layer - the HMI greets OT-side clients with a flag header. "
            "(You can watch the plant on the corporate SCADA view without pivoting, "
            "but controlling it means getting into OT.)"),
        hints=[
            "On the jumpbox: `ip addr` / `ip route` show a second network. Sweep it "
            "with nmap.",
            "The HMI answers only on the OT subnet. Pull its HTTP response headers "
            "from the jumpbox: `curl -I http://<hmi-ip>:5000` - look for X-OT-Flag.",
        ],
    ),
    dict(
        id="hmi_admin", category="access", title="Operator Console", points=100,
        target="HMI",
        objective="Log into the HMI that controls the plant.",
        description=(
            "The HMI lets operators drive pumps and valves. It is protected by a "
            "login - the kind of login OT vendors ship with and nobody changes. "
            "Get in; the flag is shown once you are authenticated."),
        hints=[
            "Default / weak operator credentials. Try the obvious vendor defaults.",
            "The login page source and the docs/05-protocols-primer hint at the "
            "house style for OT default creds.",
        ],
    ),
    dict(
        id="plc_admin", category="access", title="The PLC's Web Panel", points=100,
        target="PLC (OpenPLC / soft-PLC status page)",
        objective="Access the PLC's management web interface.",
        description=(
            "The PLC itself exposes a web panel. In OpenPLC mode this is the "
            "OpenPLC runtime UI; in soft-PLC mode it is the PLC status page. Either "
            "way it ships with default credentials. Log in and read the flag."),
        hints=[
            "OpenPLC's well-known default login is openplc/openplc. The soft-PLC "
            "status page uses admin/admin.",
            "The panel is on the OT network only - reach it through your pivot.",
        ],
    ),

    dict(
        id="jb_backup", category="access", title="Backups Nobody Guards", points=150,
        target="jumpbox filesystem",
        objective="Find sensitive data left world-readable on the jumpbox.",
        description=(
            "Root on the jumpbox runs a little backup job. Like a lot of backup "
            "jobs, it wrote its output somewhere it should not have - readable by "
            "every user on the box, including you. Enumerate the filesystem for "
            "files you can read but were never meant to."),
        hints=[
            "After your foothold, check the usual backup spots: /var/backups, /tmp, "
            "/opt. Try `ls -la /var/backups`.",
            "Read the backup file - the flag is inside it in clear text.",
        ],
    ),

    # ---------------------------- MODBUS --------------------------------- #
    dict(
        id="mb_ascii", category="modbus", title="Registers Tell Tales", points=100,
        target="PLC Modbus/TCP :502",
        objective="Read holding registers and decode non-numeric data.",
        description=(
            "Not every Modbus register is a number. Read the holding-register bank "
            "the engineers used as a scratch note (around address 200) and decode "
            "the bytes."),
        hints=[
            "FC03 read-holding-registers, start 200, count 24, unit id 1.",
            "Each register is two ASCII characters (big-endian byte order). Convert "
            "register values to bytes and read them as text.",
        ],
    ),
    dict(
        id="mb_coils", category="modbus", title="A Message in Bits", points=150,
        target="PLC Modbus/TCP :502",
        objective="Enumerate coils and reconstruct data from bits.",
        description=(
            "Coils are single bits. A short message has been spread across the coil "
            "space starting at address 100 - one bit per coil. Read them and rebuild "
            "the bytes."),
        hints=[
            "FC01 read-coils, start 100, count 256.",
            "Group the bits into bytes (MSB first) and decode to ASCII. Stop at the "
            "first null byte.",
        ],
    ),
    dict(
        id="mb_sniff", category="modbus", title="Caught in the Act", points=200,
        target="OT network traffic",
        objective="Passively capture Modbus traffic and extract transient data.",
        description=(
            "A maintenance tool writes a diagnostic code into the PLC every few "
            "seconds, and the PLC clears it again immediately - so reading the "
            "register at rest shows nothing. Capture the traffic on the wire and "
            "pull the code out of a write request."),
        hints=[
            "On the jumpbox: tcpdump -i any -w cap.pcap 'tcp port 502'. Let it run a "
            "minute.",
            "Look for FC16 (write-multiple-registers, 0x10) to address 250. The "
            "payload bytes are ASCII. Wireshark decodes Modbus/TCP natively.",
        ],
    ),
    dict(
        id="mb_write", category="modbus", title="Write Access Is Impact", points=200,
        target="PLC Modbus/TCP :502",
        objective="Understand that an unauthenticated write can change physical state.",
        description=(
            "Modbus lets anyone write. Engineers hid a 'diagnostic unlock': write a "
            "specific magic value to holding register 300 and the PLC will publish "
            "something it normally keeps to itself."),
        hints=[
            "FC06 write-single-register to address 300. The magic value is a classic "
            "hacker number in hex (0x1337).",
            "After writing, read holding registers starting at 301 and decode ASCII.",
        ],
    ),
    dict(
        id="mb_safety", category="modbus", title="Bypassing the Interlock", points=250,
        target="PLC Modbus/TCP :502 + plant physics",
        objective="See how clearing a safety interlock leads to an unsafe state.",
        description=(
            "The raw-water tank has a high-level safety interlock (coil 11) that "
            "stops the intake pump before the tank overflows. Defeat the interlock "
            "AND drive the tank to overflow. When the plant latches its UNSAFE "
            "state it records a flag. (It is only a simulation - but in the real "
            "world this is how tanks flood.)"),
        hints=[
            "Force coil 11 (INTERLOCK) to 0 with FC05.",
            "Enter maintenance mode (coil 10 = 1), force the raw pump on (coil 12 = "
            "1) and the inlet valve open (coil 14 = 1), then watch the raw-tank "
            "sensor climb past 100%.",
            "Once PLANT_STATE (holding register 40) reads 3 (UNSAFE), read the flag "
            "from holding registers starting at 330.",
        ],
    ),

    dict(
        id="mb_endian", category="modbus", title="Byte Order Matters", points=150,
        target="PLC Modbus/TCP :502",
        objective="Decode register data stored with a swapped byte order.",
        description=(
            "Another note is stored in holding registers around address 400 - but "
            "this engineer's tool packed each 16-bit register the other way round. "
            "Read it the obvious way and you get gibberish; fix the byte order and "
            "it reads clean. This byte/word-order confusion is the single most "
            "common mistake in real Modbus integrations."),
        hints=[
            "FC03 read-holding-registers, start 400, count 24, unit id 1.",
            "Each register holds two ASCII characters, but low byte first "
            "(little-endian). Swap the two bytes of every register before decoding.",
        ],
    ),

    # ----------------------------- MQTT ---------------------------------- #
    dict(
        id="mqtt_wild", category="mqtt", title="Everyone's Listening", points=100,
        target="MQTT broker :1883",
        objective="Subscribe to an open broker and read retained messages.",
        description=(
            "The plant publishes telemetry to an MQTT broker that requires no "
            "authentication. Subscribe to everything and read what has been "
            "retained."),
        hints=[
            "From the jumpbox: mosquitto_sub -h <broker> -t '#' -v  (wildcard).",
            "Retained messages arrive immediately on subscribe. One topic under "
            "plant/maintenance carries a notice with a flag.",
        ],
    ),
    dict(
        id="mqtt_creds", category="mqtt", title="Secrets on the Bus", points=150,
        target="MQTT broker :1883",
        objective="Find credentials/secrets leaked over messaging.",
        description=(
            "Automation that posts secrets to a message bus is more common than you "
            "would like. A backup job publishes a retained configuration blob. Find "
            "it - it contains a flag (and a credential that is reused elsewhere)."),
        hints=[
            "Browse all retained topics. Look under a corporate/IT topic, not an OT "
            "one.",
            "The blob is JSON. The credential it leaks matches an account you may "
            "have already met.",
        ],
    ),

    dict(
        id="mqtt_cmd", category="mqtt", title="Talking Back to the Bus", points=200,
        target="MQTT broker :1883",
        objective="Use the broker to send a command, not just read data.",
        description=(
            "An open broker is not only a data leak - it is a control channel. The "
            "telemetry bridge listens for a 'diagnostic' command and answers on a "
            "response topic. Browse the topics to learn the interface, then invoke "
            "it: publishing is just as unauthenticated as subscribing."),
        hints=[
            "Subscribe to everything and look for a topic that documents a "
            "self-test / diagnostic request.",
            "Subscribe to '#' in one terminal, then in another publish the magic "
            "word to the request topic: `mosquitto_pub -h <broker> -t "
            "blauwater/plant/diag/request -m DIAG`. Watch the response topic.",
        ],
    ),

    # --------------------------- CREATIVE -------------------------------- #
    dict(
        id="pcap", category="creative", title="The Incident Capture", points=200,
        target="jumpbox:/opt/engineering/",
        objective="Perform offline protocol forensics on a packet capture.",
        description=(
            "An engineer kept a packet capture from a past 'incident' on the "
            "jumpbox. Somewhere in that capture, data was exfiltrated in plain "
            "sight. Find it."),
        hints=[
            "The capture is /opt/engineering/capture.pcap. Copy it off with scp and "
            "open it in Wireshark, or run `strings capture.pcap` / tshark on the box.",
            "Filter for mqtt and for modbus. The exfiltrated bytes are readable "
            "ASCII inside an MQTT PUBLISH payload.",
        ],
    ),
    dict(
        id="stego", category="creative", title="Backup of the Logic", points=150,
        target="jumpbox:/opt/engineering/",
        objective="Inspect a PLC program backup for hidden data.",
        description=(
            "Engineers back up PLC logic as text. A backup of the Blauwater control "
            "program sits on the jumpbox. The author left a note to themselves in a "
            "comment - encoded, but not encrypted."),
        hints=[
            "Read the .st (Structured Text) backup. Comments live between (* ... *).",
            "One comment is a long base64 string. Decode it: echo <b64> | base64 -d.",
        ],
    ),
    dict(
        id="web_source", category="creative", title="Hidden in the Markup", points=50,
        target="corporate web (IT)",
        objective="Read client-side source for developer leftovers.",
        description=(
            "Developers leave things in HTML that they forget the browser will "
            "happily show anyone. The corporate site's landing page is no exception "
            "- read the page source, not just the rendered page."),
        hints=[
            "View source (Ctrl-U in a browser) or `curl http://<host>:8080/`. Look "
            "at HTML comments: <!-- ... -->.",
            "There is a 'staging build' token left in a comment near the top of the "
            "page body.",
        ],
    ),
    dict(
        id="historian", category="creative", title="The Historian Export", points=100,
        target="jumpbox:/opt/engineering/",
        objective="Sift a data export for something that is not data.",
        description=(
            "Engineers export trend data from the historian to CSV all the time. One "
            "such export sits on the jumpbox. Most of it is exactly what it looks "
            "like - timestamps and tag values - but someone pasted something into it "
            "that does not belong."),
        hints=[
            "On the jumpbox: /opt/engineering/trend_export.csv. Open it, or "
            "`grep OTCTF /opt/engineering/*.csv`.",
            "Look past the numeric rows - check the header/footer comments and any "
            "note column.",
        ],
    ),
]

CHALLENGE_BY_ID = {c["id"]: c for c in CHALLENGES}

# Convenience: the uppercase env-var name that carries each flag's plaintext.
def env_var_for(challenge_id):
    return "FLAG_" + challenge_id.upper()


def total_points():
    return sum(c["points"] for c in CHALLENGES)
