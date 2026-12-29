"""What guards every request: the session's CSRF token and the response
headers. Signing in is auth.py."""

from __future__ import annotations

import secrets

from flask import Flask, flash, redirect, request, session, url_for

EXPIRED = "This page had expired. Try again."


def csrf_token() -> str:
    """The session's token. Forms post it as a hidden _csrf field; the
    scripts send it as X-CSRF."""
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


def wants_json() -> bool:
    """A call from the scripts, which send X-CSRF on every request."""
    return "X-CSRF" in request.headers or request.path.startswith("/api/")


def _check_csrf():
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return None
    sent = request.headers.get("X-CSRF") or request.form.get("_csrf") or ""
    expected = session.get("_csrf", "")
    if expected and secrets.compare_digest(sent.encode(), expected.encode()):
        return None
    if wants_json():
        return {"error": "This page has expired. Reload it and try again."}, 400
    flash(EXPIRED, "error")
    # The forms that post without the scripts: sign-in and setup show
    # themselves again; sign-out has no page of its own.
    if request.endpoint in ("main.login", "setup.index"):
        return redirect(url_for(request.endpoint, **request.args))
    return redirect(url_for("main.overview"))


def _headers(response):
    # A page replayed from the browser's cache would show hostnames and
    # settings as they were before the last change.
    if response.mimetype == "text/html":
        response.headers["Cache-Control"] = "no-store"
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    return response


def init_app(app: Flask) -> None:
    app.before_request(_check_csrf)
    app.after_request(_headers)
