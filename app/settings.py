"""What the settings window saves: the updater's options, the console's own
preferences, the password and the API token."""

from __future__ import annotations

from flask import Blueprint, jsonify, redirect, request, url_for

from . import auth, cloudflare, ddns, schema, store
from .monitor import monitor
from .templating import THEMES

bp = Blueprint("settings", __name__)

SWITCHES = ("auto_update_check", "auto_update_apply")
CHOICES = {"theme": THEMES, "ddns_network_mode": ("host", "bridge")}


# The settings had pages of their own once, and links to them still work:
# links.js opens the window from the fragment.
@bp.get("/settings")
@auth.login_required
def index():
    return redirect(url_for("main.overview", _anchor="settings"))


@bp.get("/account")
@auth.login_required
def account():
    return redirect(url_for("main.overview", _anchor="settings-token"))


@bp.post("/settings")
@auth.login_required
def save():
    """Saves the settings sent and leaves the rest alone. Nothing is saved when
    any of them is refused."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return {"error": "There was nothing to save."}, 400

    options, console = {}, {}
    for key, value in data.items():
        if key in schema.BY_KEY:
            try:
                options[key] = schema.coerce(schema.BY_KEY[key], value)
            except schema.ValidationError as exc:
                return {"error": str(exc)}, 400
        elif key in SWITCHES:
            console[key] = bool(value)
        elif key in CHOICES and value in CHOICES[key]:
            console[key] = value
        else:
            return {"error": f"{key} can't be set to that."}, 400

    # The network mode isn't in the environment config_drift() compares.
    mode_changed = console.get("ddns_network_mode") not in (
        None, store.get_setting("ddns_network_mode", "host"))
    store.set_config(options)
    for key, value in console.items():
        store.set_setting(key, value)
    if not options and not mode_changed:
        return jsonify(values={})  # the console's own; nothing for the updater
    apply = ddns.needs_applying() or (mode_changed and ddns.status()["exists"])
    return jsonify(values=options, apply=apply)


@bp.post("/settings/password")
@auth.login_required
def password():
    data = request.get_json(silent=True) or {}
    remaining = auth.lockout_remaining()
    if remaining:
        return {"error": f"Too many attempts. Try again in {remaining // 60 + 1} minutes."}, 429
    try:
        auth.change_password(str(data.get("current", "")), str(data.get("new", "")))
    except ValueError as exc:
        return {"error": str(exc)}, 400
    return jsonify(ok=True)


@bp.post("/settings/token")
@auth.login_required
def token():
    value = str((request.get_json(silent=True) or {}).get("token", "")).strip()
    try:
        cloudflare.verify_token(value)
    except cloudflare.CloudflareError as exc:
        return {"error": str(exc)}, 400
    store.set_token(value)
    cloudflare.zone_cache.invalidate()
    cloudflare.record_cache.invalidate()
    monitor.invalidate_records()
    # The token is a file the updater reads, so config_drift() can't see it.
    return jsonify(hint=store.token_hint(), apply=ddns.status()["exists"])


@bp.get("/settings/configuration")
@auth.login_required
def configuration():
    try:
        return jsonify(compose=ddns.preview()["compose"])
    except ddns.DockerUnavailable as exc:
        return {"error": str(exc)}, 503
