#!/usr/bin/env python3
"""Blauwater corporate web site (IT / internet-facing).

This is the player's entry point. It teaches basic recon:
  * the recon flag is served in an HTTP response *header* (not the page body)
  * robots.txt points at a /backup/ directory that should never have shipped
  * /backup/deploy_notes.txt leaks the engineer's SSH credentials, which open
    the jumpbox (challenge: foothold)
"""
import os

from flask import Flask, Response, render_template

from otlab import flags

app = Flask(__name__)

SSH_USER = os.environ.get("CORP_SSH_USER", "engineer")
SSH_PASS = os.environ.get("CORP_SSH_PASS", "Summer2024!")
SSH_PORT = os.environ.get("PORT_JUMPBOX_SSH", "2222")


@app.after_request
def headers(resp):
    resp.headers["Server"] = "Blauwater-CMS/1.4"
    resp.headers["X-Powered-By"] = "PHP/5.6.40"           # red herring
    resp.headers["X-Debug-Token"] = flags.get_flag("recon")  # recon flag
    return resp


@app.route("/")
def index():
    # a 'staging build' token is left in an HTML comment (challenge: web_source)
    return render_template("index.html", build_token=flags.get_flag("web_source"))


@app.route("/robots.txt")
def robots():
    body = "User-agent: *\nDisallow: /backup/\nDisallow: /admin/\n"
    return Response(body, mimetype="text/plain")


@app.route("/backup/")
def backup_index():
    return render_template("backup.html")


@app.route("/backup/deploy_notes.txt")
def deploy_notes():
    body = (
        "Blauwater deployment notes - INTERNAL\n"
        "=====================================\n\n"
        "Engineering jumpbox (bridges corporate + OT):\n"
        "  host    : exposed on the lab host, SSH port %s\n"
        "  user    : %s\n"
        "  password: %s\n\n"
        "From the jumpbox you can reach the plant OT network for maintenance.\n"
        "TODO: rotate this password, move OT off the flat network, remove this file.\n"
    ) % (SSH_PORT, SSH_USER, SSH_PASS)
    return Response(body, mimetype="text/plain")


@app.route("/healthz")
def healthz():
    return "ok", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
