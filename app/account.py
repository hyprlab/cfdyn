"""Settings > Account: the name, the username and the password."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from . import auth, store
from .avatars import avatar_url

bp = Blueprint("account", __name__)

MAX_NAME = 120


def current_user() -> dict:
    """The account as the UI kit draws it: its card in the sidebar, and
    Settings > Account."""
    name, username = store.get_setting("account_name", ""), auth.username()
    return {
        "display_name": name or username,
        "name": name,
        "username": username,
        "avatar_url": avatar_url(),
        # An account from before usernames only knows when its password was last set.
        "created_at": store.get_setting("account_created_at", 0) or store.get_setting("password_set_at", 0),
    }


@bp.post("/account")
@auth.login_required
def save():
    """Saves the name or the username, whichever is sent."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data.keys() & {"name", "username"}:
        return {"error": "There was nothing to save."}, 400
    if "username" in data:
        try:
            store.set_setting("username", auth.clean_username(str(data["username"])))
        except ValueError as exc:
            return {"error": str(exc)}, 400
    if "name" in data:
        store.set_setting("account_name", str(data["name"] or "").strip()[:MAX_NAME])
    user = current_user()
    return jsonify({key: user[key] for key in ("display_name", "name", "username")})


@bp.post("/account/password")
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
