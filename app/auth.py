"""The console's one account, and the session that is signed in to it.

The console holds a Cloudflare token that can rewrite DNS, so it is never left
open. One username and password, chosen during setup, with a lockout after
repeated failures.

The account is kept in the settings, the password under the key it has had
since 1.0: an install put back on an older version would otherwise find no
password and offer its setup to whoever came first.
"""

from __future__ import annotations

import functools
import hashlib
import hmac
import re
import time
from collections import defaultdict

from flask import flash, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import store
from .security import wants_json

MIN_PASSWORD_LENGTH = 10
MAX_ATTEMPTS = 8
LOCKOUT_SECONDS = 300
_USERNAME_RE = re.compile(r"[a-z0-9][a-z0-9._@+-]{0,79}")

_attempts: dict[str, list[float]] = defaultdict(list)


def is_configured() -> bool:
    return bool(store.get_setting("password_hash", ""))


def username() -> str:
    """Empty on an install from before there were usernames, until its owner
    signs in and so chooses one."""
    return store.get_setting("username", "")


def clean_username(raw: str) -> str:
    """As it is stored: lower case, so it can be typed in either."""
    name = raw.strip().lower()
    if not _USERNAME_RE.fullmatch(name):
        raise ValueError("Use letters, digits and . _ - @ + in the username, starting with a letter or digit.")
    return name


def _hash(password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Use at least {MIN_PASSWORD_LENGTH} characters for the password.")
    return generate_password_hash(password)


def create_account(name: str, password: str) -> bool:
    """The setup wizard's account. False when there is one already: another
    request may have made it after this one was let in, since a client can
    delay the rest of its request for as long as it likes."""
    name, hashed = clean_username(name), _hash(password)
    if not store.add_setting("password_hash", hashed):
        return False
    store.set_setting("username", name)
    store.set_setting("password_set_at", time.time())
    store.set_setting("account_created_at", time.time())
    return True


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


def _check_password(password: str) -> bool:
    if check_password_hash(store.get_setting("password_hash", ""), password):
        return True
    _attempts[_client_key()].append(time.time())
    return False


def verify(name: str, password: str) -> bool:
    """Whether this is the account. The right password for an account that has
    no username yet gives it this one; a name it can't have raises ValueError."""
    if not is_configured() or not _check_password(password):
        return False
    if not username():
        store.add_setting("username", clean_username(name))
    if not hmac.compare_digest(name.strip().lower().encode(), username().encode()):
        _attempts[_client_key()].append(time.time())
        return False
    _attempts.pop(_client_key(), None)
    return True


def change_password(current: str, new: str) -> None:
    """Every other session ends with the old password; this one goes on."""
    if not _check_password(current):
        raise ValueError("That isn't the current password.")
    _attempts.pop(_client_key(), None)
    store.set_setting("password_hash", _hash(new))
    store.set_setting("password_set_at", time.time())
    session["account"] = _account_key()


def _account_key() -> str:
    """Names the password a session was opened with, without giving away
    anything about it: the session cookie is signed, not encrypted."""
    return hashlib.blake2b(store.get_setting("password_hash", "").encode(), digest_size=16).hexdigest()


def login(permanent: bool = True) -> None:
    session.clear()
    session["account"] = _account_key()
    session["logged_in_at"] = time.time()
    session.permanent = permanent


def logout() -> None:
    session.clear()


def is_authenticated() -> bool:
    return is_configured() and hmac.compare_digest(str(session.get("account", "")), _account_key())


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if not is_configured():
            return redirect(url_for("setup.index"))
        if not is_authenticated():
            if wants_json():
                return {"error": "Sign in to continue."}, 401
            flash("Sign in to continue.", "info")
            return redirect(url_for("main.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped
