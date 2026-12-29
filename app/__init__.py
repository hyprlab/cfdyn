"""Application factory."""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import secrets

from flask import Flask

from . import store

__version__ = "1.3.0"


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

    from . import account, avatars, hostnames, security, settings, setup, sync, templating, updater, views

    security.init_app(app)
    templating.init_app(app, __version__)
    for module in (views, setup, account, avatars, hostnames, settings, updater, sync):
        app.register_blueprint(module.bp)

    from .monitor import monitor

    monitor.start()
    return app
