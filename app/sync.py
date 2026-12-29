"""Syncing on request: every hostname from the topbar, or one from its row.

cfdyn never writes DNS itself. The updater has no way to be told "now", so a
sync is a second, short-lived container of the same image that checks once and
exits (ddns.run_once), beside the one that keeps the schedule.
"""

from __future__ import annotations

import threading

from flask import Blueprint, jsonify, render_template, request

from . import auth, cloudflare, ddns, store, updater_log
from .monitor import monitor

bp = Blueprint("sync", __name__)

LOG_LINES = 2000   # of the updater's log, read for what it did
ACTIVITY_SHOWN = 10

# One at a time. Rows clicked one after the other wait their turn.
_lock = threading.Lock()
TURN = 45.0


class SyncFailed(RuntimeError):
    """The updater ran and couldn't do it."""


def _sync(domains: list[dict], *, waf_lists: bool) -> dict:
    """Run the updater once over ``domains`` and return what it did."""
    if not _lock.acquire(timeout=TURN):
        raise SyncFailed("Another sync is still running. Try again in a moment.")
    try:
        log, exit_code = ddns.run_once(domains, waf_lists=waf_lists)
    finally:
        _lock.release()
    store.add_sync(log)
    run = updater_log.manual_run(log)
    what = domains[0]["name"] if len(domains) == 1 else "every hostname"
    if run is None or not run["records"] or (exit_code and not run["problems"]):
        said = (run["problems"] or run["other"][-1:]) if run else []
        reason = said[0] if said else "The updater stopped without saying why."
        store.log_event("error", f"Couldn't sync {what}: {reason}")
        raise SyncFailed(f"Couldn't sync {what}: {reason}")
    store.log_event("warn" if run["problems"] else "info", f"Synced on request: {run['summary']}.")
    return run


def history() -> list[dict]:
    """What the updater did, and the syncs asked for here, newest first."""
    try:
        log = ddns.logs(LOG_LINES)
    except ddns.DockerUnavailable:
        log = ""  # the page says so itself
    runs = updater_log.runs(log)
    if log.count("\n") >= LOG_LINES:
        runs = runs[1:]  # cut off at the start
    manual = [run for run in map(updater_log.manual_run, store.sync_logs()) if run]
    if runs:
        manual = [run for run in manual if run["ts"] >= runs[0]["ts"]]
    return sorted(runs + manual, key=lambda run: run["ts"], reverse=True)


def _reread(zone_ids: set[str]) -> dict[str, dict[str, str]]:
    """The records of these zones as they are after a sync, by hostname."""
    monitor.invalidate_records()
    token = store.get_token()
    live: dict[str, dict[str, str]] = {}
    for zone_id in zone_ids:
        try:
            for record in cloudflare.record_cache.get(token, zone_id, force=True):
                live.setdefault(record["name"], {})[record["type"]] = record["content"]
        except cloudflare.CloudflareError:
            continue  # the sync itself is done; the next page view reads it
    return live


def _find(domain_id: int) -> dict | None:
    return next((d for d in store.list_domains() if d["id"] == domain_id), None)


GONE = {"error": "That hostname is no longer in the list. Reload the page."}, 404
ERRORS = (ddns.DockerUnavailable, RuntimeError, OSError)


@bp.post("/sync")
@auth.login_required
def everything():
    domains = [d for d in store.list_domains() if d["enabled"] and (d["use_ip4"] or d["use_ip6"])]
    if not domains:
        return {"error": "There's no hostname to sync. Add one first."}, 400
    try:
        run = _sync(domains, waf_lists=True)
    except ERRORS as exc:
        return {"error": str(exc)}, 502
    _reread({d["zone_id"] for d in domains if d["zone_id"]})
    monitor.sample()
    return jsonify(message=run["summary"])


@bp.post("/hostnames/<int:domain_id>/sync")
@auth.login_required
def one(domain_id: int):
    """One hostname, paused or not: its button is a clear enough request."""
    domain = _find(domain_id)
    if domain is None:
        return GONE
    try:
        run = _sync([domain], waf_lists=False)
    except ERRORS as exc:
        return {"error": str(exc)}, 502
    live = _reread({domain["zone_id"]} - {""})
    sample = store.latest_sample() or {}
    detected = {"A": run["addresses"].get("IPv4") or sample.get("ip4", ""),
                "AAAA": run["addresses"].get("IPv6") or sample.get("ip6", "")}
    return jsonify(
        message=run["summary"],
        live=render_template("partials/host_live.html", d=domain, detected=detected,
                             rec=live.get(domain["name"], {})) if live else None,
    )


@bp.get("/hostnames/<int:domain_id>/syncs")
@auth.login_required
def activity(domain_id: int):
    """What the updater did with one hostname, for the panel it is edited in."""
    domain = _find(domain_id)
    if domain is None:
        return GONE
    limit = max(1, min(request.args.get("limit", ACTIVITY_SHOWN, type=int), LOG_LINES))
    found = updater_log.for_hostname(history(), domain["name"])
    return jsonify(html=render_template(
        "partials/host_syncs.html", activity=found[:limit], more=len(found) > limit,
        older=limit + ACTIVITY_SHOWN * 2, quiet=store.get_config()["QUIET"]))
