"""Application factory."""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import secrets

from flask import Flask

from . import store

__version__ = "1.1.3"


def _session_secret() -> str:
    """A stable signing key, so sessions survive a restart."""
    key = os.environ.get("CFDYN_SESSION_SECRET", "").strip()
    if key:
        return key
    key = store.get_setting("session_secret", "")
    if not key:
        key = secrets.token_urlsafe(48)
        store.set_setting("session_secret", key)
    return key


def _timeago(value) -> str:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return "never"
    if seconds <= 0:
        return "never"
    delta = max(0, int(dt.datetime.now(dt.timezone.utc).timestamp() - seconds))
    if delta < 10:
        return "just now"
    if delta < 60:
        return f"{delta}s ago"
    if delta < 3600:
        return f"{delta // 60}m ago"
    if delta < 86400:
        return f"{delta // 3600}h ago"
    return f"{delta // 86400}d ago"


def _clock(value) -> str:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return "—"
    if seconds <= 0:
        return "—"
    return dt.datetime.fromtimestamp(seconds).strftime("%d %b %Y, %H:%M")


def _shortid(value) -> str:
    text = str(value or "")
    if ":" in text:
        text = text.split(":", 1)[1]
    return text[:12] if text else "—"


def create_app() -> Flask:
    store.init()

    app = Flask(__name__)
    secret = _session_secret()
    app.config.update(
        SECRET_KEY=secret,
        # Named after the secret key, so each install has its own. Browsers share
        # cookies between the ports of one host: under Flask's default name, any
        # other app at the same address signed this one out when it set its own.
        SESSION_COOKIE_NAME=f"cfdyn_session_{hashlib.blake2b(secret.encode(), digest_size=4).hexdigest()}",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        # Left off by default: most installs are reached over plain HTTP on a LAN,
        # and a secure cookie there would lock the user out of their own console.
        SESSION_COOKIE_SECURE=os.environ.get("CFDYN_HTTPS", "").lower() in ("1", "true", "yes"),
        PERMANENT_SESSION_LIFETIME=dt.timedelta(days=14),
        MAX_CONTENT_LENGTH=512 * 1024,
        TEMPLATES_AUTO_RELOAD=False,
    )

    app.jinja_env.filters["timeago"] = _timeago
    app.jinja_env.filters["clock"] = _clock
    app.jinja_env.filters["shortid"] = _shortid

    from .views import bp

    app.register_blueprint(bp)

    @app.context_processor
    def _globals():
        from . import auth, ddns

        return {
            "version": __version__,
            "authenticated": auth.is_authenticated(),
            "setup_complete": store.get_setting("setup_complete", False),
            "upstream_url": "https://github.com/favonia/cloudflare-ddns",
            "ddns_image": ddns.image_ref(),
        }

    from .monitor import monitor

    monitor.start()
    return app
