"""Signing in and out, the overview, and the error pages."""

from __future__ import annotations

import time

from flask import (
    Blueprint,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from . import auth, store
from .monitor import monitor
from .security import wants_json

bp = Blueprint("main", __name__)

SAMPLES_SHOWN = 90

# Every sample state in words, with the tone its label takes.
STATES = {
    "synced": ("In sync", "ok"),
    "drift": ("Records behind", "warn"),
    "error": ("Not working", "bad"),
    "stopped": ("Stopped", "idle"),
    "unknown": ("No address seen", "warn"),
    "idle": ("Not set up", "idle"),
}


def _local_path(target: str | None) -> str | None:
    """``target`` if it is a path on this site, else None. Browsers read
    ``//host`` and a leading slash plus backslash as another site, and they
    drop tabs and newlines first, so whitespace is refused too."""
    if not target or not target.startswith("/") or target[1:2] in ("/", "\\"):
        return None
    if any(ch.isspace() or ord(ch) < 32 for ch in target):
        return None
    return target


@bp.get("/healthz")
def healthz():
    from . import __version__

    return {"ok": True, "version": __version__, "time": time.time()}


# --------------------------------------------------------------------------
# signing in
# --------------------------------------------------------------------------

@bp.route("/login", methods=["GET", "POST"])
def login():
    if not auth.is_configured():
        return redirect(url_for("setup.index"))
    if auth.is_authenticated():
        return redirect(url_for("main.overview"))

    if request.method == "POST":
        remaining = auth.lockout_remaining()
        if remaining:
            flash(f"Too many attempts. Try again in {remaining // 60 + 1} minutes.", "error")
        else:
            try:
                if auth.verify(request.form.get("username", ""), request.form.get("password", "")):
                    auth.login()
                    return redirect(_local_path(request.args.get("next")) or url_for("main.overview"))
                flash("That username or password is wrong.", "error")
            except ValueError as exc:
                flash(str(exc), "error")
    return render_template("login.html", choosing=not auth.username())


@bp.post("/logout")
@auth.login_required
def logout():
    auth.logout()
    return redirect(url_for("main.login"))


# --------------------------------------------------------------------------
# overview
# --------------------------------------------------------------------------

@bp.get("/")
@auth.login_required
def overview():
    """The page, or with ?partial=1 its content alone, which the scripts ask
    for once a minute to keep it current."""
    if not store.get_setting("setup_complete", False):
        return redirect(url_for("setup.index", step="token"))
    context = {
        "sample": store.latest_sample() or {},
        "samples": store.recent_samples(SAMPLES_SHOWN),
        "samples_shown": SAMPLES_SHOWN,
        "sample_states": STATES,
        "domains": store.list_domains(),
        "events": store.recent_events(8),
        "last_applied": store.get_setting("last_applied", 0),
    }
    if request.args.get("partial"):
        return jsonify(html=render_template("partials/overview.html", **context))
    return render_template("overview.html", **context)


@bp.post("/api/sample")
@auth.login_required
def api_sample():
    return jsonify(monitor.sample())


# --------------------------------------------------------------------------
# errors
# --------------------------------------------------------------------------

@bp.app_errorhandler(404)
def not_found(_):
    if wants_json():
        return {"error": "There's nothing at that address."}, 404
    return render_template("error.html", code=404, message="There's no page at that address."), 404


@bp.app_errorhandler(500)
def server_error(exc):
    current_app.logger.exception("Unhandled error", exc_info=exc)
    if wants_json():
        return {"error": "Something went wrong. The details are in the console's own logs."}, 500
    return render_template("error.html", code=500,
                           message="Something broke on the way to that page. "
                                   "The details are in the console's own logs."), 500
