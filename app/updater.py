"""The updater's container: its page, its log, and starting and stopping it."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request

from . import auth, ddns, store

bp = Blueprint("updater", __name__)

LOG_LINES = 300


@bp.get("/updater")
@auth.login_required
def index():
    try:
        logs = ddns.logs(LOG_LINES)
    except ddns.DockerUnavailable:
        logs = ""  # the page says so itself
    return render_template(
        "updater.html",
        logs=logs,
        events=store.recent_events(20),
        last_applied=store.get_setting("last_applied", 0),
        last_update_check=store.get_setting("last_update_check", 0),
    )


def _check() -> str:
    result = ddns.check_for_update()
    store.set_setting("update_available", result["update_available"])
    if result["update_available"]:
        return "A newer image is available"
    if not result["has_container"]:
        return f"Pulled {ddns.image_ref()}"
    return "The updater is on the newest image"


def _update() -> str:
    ddns.apply_config(pull=True)
    store.set_setting("update_available", False)
    return "Updated to the newest image"


def _run(action, message: str):
    def run() -> str:
        action()
        return message
    return run


# Each does its work and says what happened.
ACTIONS = {
    "apply": _run(lambda: ddns.apply_config(), "The updater is running the current settings"),
    "start": _run(lambda: ddns.start(), "Updater started"),
    "stop": _run(lambda: ddns.stop(), "Updater stopped"),
    "restart": _run(lambda: ddns.restart(), "Updater restarted"),
    "remove": _run(lambda: ddns.remove(), "Container removed"),
    "check": _check,
    "update": _update,
}


@bp.post("/updater/<action>")
@auth.login_required
def act(action: str):
    if action not in ACTIONS:
        return {"error": "The updater can't do that."}, 404
    try:
        return jsonify(message=ACTIONS[action]())
    except (ddns.DockerUnavailable, RuntimeError, OSError) as exc:
        return {"error": str(exc)}, 502


@bp.get("/api/logs")
@auth.login_required
def logs():
    tail = request.args.get("tail", LOG_LINES, type=int)
    try:
        return jsonify(logs=ddns.logs(max(1, min(tail, 2000))))
    except ddns.DockerUnavailable as exc:
        return {"logs": "", "error": str(exc)}, 503
