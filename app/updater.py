"""The updater's container: its page, its log, and starting and stopping it."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request

from . import auth, ddns, store, updater_log

bp = Blueprint("updater", __name__)

LOG_LINES = 2000
RUNS_SHOWN = 20


def _log() -> str:
    try:
        return ddns.logs(LOG_LINES)
    except ddns.DockerUnavailable:
        return ""  # the page says so itself


def _syncs(limit: int) -> dict:
    """The newest of what the updater did, and of the syncs asked for here."""
    log = _log()
    runs = updater_log.runs(log)
    if log.count("\n") >= LOG_LINES:
        runs = runs[1:]  # cut off at the start
    manual = [run for run in map(updater_log.manual_run, store.sync_logs()) if run]
    if runs:
        manual = [run for run in manual if run["ts"] >= runs[0]["ts"]]
    runs = sorted(runs + manual, key=lambda run: run["ts"], reverse=True)
    return {"runs": runs[:limit], "more": len(runs) > limit, "limit": limit, "step": RUNS_SHOWN,
            "quiet": store.get_config()["QUIET"]}


@bp.get("/updater")
@auth.login_required
def index():
    return render_template(
        "updater.html",
        **_syncs(RUNS_SHOWN),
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


@bp.get("/updater/syncs")
@auth.login_required
def syncs():
    """The list alone, which the scripts ask for to keep it current."""
    limit = max(1, min(request.args.get("limit", RUNS_SHOWN, type=int), LOG_LINES))
    return jsonify(html=render_template("partials/syncs.html", **_syncs(limit)))


@bp.get("/api/logs")
@auth.login_required
def logs():
    """The updater's log and that of every sync asked for here, in order."""
    try:
        lines = ddns.logs(LOG_LINES).splitlines()
    except ddns.DockerUnavailable as exc:
        return {"logs": "", "error": str(exc)}, 503
    since = lines[0] if lines else ""
    manual = [line for log in store.sync_logs() for line in log.splitlines()]
    lines += [line for line in manual if line >= since]
    return jsonify(logs="\n".join(sorted(lines, key=lambda line: line.partition(" ")[0])))
