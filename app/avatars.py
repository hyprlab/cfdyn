"""The account's picture, as in Hyprapp: a small square JPEG in the database, so
it is backed up with everything else.

The browser crops and scales the picture before sending it (ui/js/avatar.js),
so the server needs no image library: it takes only a JPEG and reads its
dimensions, which keeps out scripts (SVG) and pictures that are small to send
but huge to draw.
"""

from __future__ import annotations

import base64
import hashlib

from flask import Blueprint, Response, abort, jsonify, request, url_for

from . import auth, store

bp = Blueprint("avatars", __name__)

MAX_BYTES = 256 * 1024
MAX_SIDE = 512
# Tables (DHT, DAC, DQT, DRI), application data and comments.
SEGMENTS = {0xC4, 0xCC, 0xDB, 0xDD, *range(0xE0, 0xF0), 0xFE}


def avatar_url() -> str | None:
    """The picture's address, which changes with the picture; None without one."""
    tag = store.get_setting("avatar_tag", "")
    return url_for("avatars.picture", v=tag) if tag else None


def jpeg_size(data: bytes) -> tuple[int, int] | None:
    """A JPEG's width and height, from its frame header; None for anything
    else, down to padding a browser would skip and so read a different header."""
    if not data.startswith(b"\xff\xd8"):
        return None
    at = 2
    while at + 9 <= len(data) and data[at] == 0xFF:
        marker = data[at + 1]
        # SOF0 to SOF15, less the three of that range that aren't frames.
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[at + 7 : at + 9]), int.from_bytes(data[at + 5 : at + 7])
        # Only the segments that may stand before the frame, each with a length.
        if marker not in SEGMENTS:
            return None
        at += 2 + int.from_bytes(data[at + 2 : at + 4])
    return None


@bp.post("/account/avatar")
@auth.login_required
def save():
    data = request.stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return {"error": "That picture is too large."}, 413
    size = jpeg_size(data)
    if not size or not all(0 < side <= MAX_SIDE for side in size):
        return {"error": f"The picture must be a JPEG of at most {MAX_SIDE} by {MAX_SIDE} pixels."}, 400
    store.set_setting("avatar", base64.b64encode(data).decode())
    store.set_setting("avatar_tag", hashlib.sha256(data).hexdigest()[:12])
    return jsonify(ok=True, url=avatar_url())


@bp.post("/account/avatar/delete")
@auth.login_required
def remove():
    store.set_setting("avatar_tag", "")
    store.set_setting("avatar", "")
    return jsonify(ok=True)


@bp.get("/account/avatar")
@auth.login_required
def picture():
    data = base64.b64decode(store.get_setting("avatar", ""))
    if not data:
        abort(404)
    response = Response(data, mimetype="image/jpeg")
    response.headers["Cache-Control"] = "private, max-age=31536000, immutable"
    return response
