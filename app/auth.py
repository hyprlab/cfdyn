"""Session auth.

The console holds a Cloudflare token that can rewrite DNS, so it is never left
open. One password, chosen during setup, with a lockout after repeated failures.
"""

from __future__ import annotations

import functools
import time
from collections import defaultdict

from flask import flash, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import store

MIN_PASSWORD_LENGTH = 10
MAX_ATTEMPTS = 8
LOCKOUT_SECONDS = 300

_attempts: dict[str, list[float]] = defaultdict(list)


def is_configured() -> bool:
    return bool(store.get_setting("password_hash", ""))


def _hash(password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
    return generate_password_hash(password)


def set_first_password(password: str) -> bool:
    """The setup wizard's password. False when there is one already: another
    request may have set it after this one was let in, since a client can
    delay the rest of its request for as long as it likes."""
    if not store.add_setting("password_hash", _hash(password)):
        return False
    store.set_setting("password_set_at", time.time())
    return True


def set_password(password: str) -> None:
    store.set_setting("password_hash", _hash(password))
    store.set_setting("password_set_at", time.time())


def _client_key() -> str:
    # The socket address, not X-Forwarded-For: the console has no trusted proxy
    # configured, so any client could send a fresh header per guess and never
    # reach the lockout.
    return request.remote_addr or "unknown"


def lockout_remaining() -> int:
    key = _client_key()
    now = time.time()
    _attempts[key] = [t for t in _attempts[key] if now - t < LOCKOUT_SECONDS]
    if len(_attempts[key]) < MAX_ATTEMPTS:
        return 0
    return int(LOCKOUT_SECONDS - (now - _attempts[key][0]))


def verify(password: str) -> bool:
    stored = store.get_setting("password_hash", "")
    if not stored:
        return False
    if check_password_hash(stored, password):
        _attempts.pop(_client_key(), None)
        return True
    _attempts[_client_key()].append(time.time())
    return False


def change_password(current: str, new: str) -> None:
    if not verify(current):
        raise ValueError("That isn't the current password.")
    set_password(new)


def login(permanent: bool = True) -> None:
    session.clear()
    session["authenticated"] = True
    session["logged_in_at"] = time.time()
    session.permanent = permanent


def logout() -> None:
    session.clear()


def is_authenticated() -> bool:
    return bool(session.get("authenticated"))


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if not is_configured():
            return redirect(url_for("main.setup"))
        if not is_authenticated():
            if request.accept_mimetypes.best == "application/json" or request.path.startswith("/api/"):
                return {"error": "Sign in to continue."}, 401
            flash("Sign in to continue.", "info")
            return redirect(url_for("main.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped
