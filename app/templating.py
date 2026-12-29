"""What every template can use: globals, filters, the shell's own state, and
the versioned URLs of the static files they link."""

from __future__ import annotations

import datetime as dt
import os
import posixpath
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from flask import Flask, current_app, g, url_for

from . import account, auth, cloudflare, ddns, icons, schema, store
from .security import csrf_token

APP_NAME = "cfdyn"
SOURCE_URL = "https://github.com/hyprlab/cfdyn"
UPSTREAM_URL = "https://github.com/favonia/cloudflare-ddns"
THEMES = ("system", "light", "dark")


# --------------------------------------------------------------------------
# static files
# --------------------------------------------------------------------------

def static_url(filename: str) -> str:
    """Static URL with an mtime cache-buster, so an update is never served
    from a stale browser cache."""
    try:
        version = int(os.path.getmtime(os.path.join(current_app.static_folder, filename)))
    except OSError:
        version = 0
    return url_for("static", filename=filename, v=version)


# import ... from "./x.js" or "../ui/js/x.js", the only forms the modules use.
_IMPORT_RE = re.compile(
    r"""^\s*import\s+(?:[^"';]+?\s+from\s+)?["'](\.{1,2}/[\w./-]+\.js)["']""", re.M
)
_ENTRY = "js/app.js"
_JS_FOLDERS = ("js", "ui/js")  # the app's modules, and the UI kit's


@lru_cache(maxsize=4)
def _js_assets(static: str, base: str, stamp: tuple) -> tuple[dict, tuple[str, ...]]:
    """The import map, and the versioned URLs of the entry module and all it
    imports. Cached until a module changes."""
    versioned = {rel: f"{base}{rel}?v={int(mtime)}" for rel, mtime in stamp}
    graph: list[str] = []
    queue = [_ENTRY]
    while queue:
        rel = queue.pop(0)
        if rel in graph or rel not in versioned:
            continue
        graph.append(rel)
        here = posixpath.dirname(rel)
        source = (Path(static) / rel).read_text(encoding="utf-8")
        queue += [posixpath.normpath(posixpath.join(here, spec)) for spec in _IMPORT_RE.findall(source)]
    import_map = {"imports": {f"{base}{rel}": url for rel, url in versioned.items()}}
    return import_map, tuple(versioned[rel] for rel in graph)


def _js() -> tuple[dict, tuple[str, ...]]:
    static = Path(current_app.static_folder)
    stamp = tuple(
        sorted(
            (path.relative_to(static).as_posix(), path.stat().st_mtime)
            for folder in _JS_FOLDERS
            for path in (static / folder).glob("*.js")
        )
    )
    return _js_assets(str(static), url_for("static", filename=""), stamp)


def js_import_map() -> dict:
    """Every module's plain URL mapped to its versioned one: a module imports
    another by a relative path, which has no version on it."""
    return _js()[0]


def js_preloads() -> tuple[str, ...]:
    return _js()[1]


# --------------------------------------------------------------------------
# filters
# --------------------------------------------------------------------------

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
    return dt.datetime.fromtimestamp(seconds).strftime("%b %-d, %Y, %H:%M")


def _isotime(value) -> str:
    """For <time datetime>, which times.js shows in the reader's own zone."""
    return dt.datetime.fromtimestamp(float(value), dt.timezone.utc).isoformat(timespec="seconds")


def _shortid(value) -> str:
    text = str(value or "").rpartition(":")[2]
    return text[:12] if text else "—"


# --------------------------------------------------------------------------
# the shell
# --------------------------------------------------------------------------

def _shell() -> dict:
    """What the sidebar and the notices show on every page, read once per
    request from the database and the updater's container, never Cloudflare."""
    if "shell" not in g:
        g.shell = _read_shell()
    return g.shell


def _read_shell() -> dict:
    from .hostnames import unmanaged_count

    status = ddns.status()
    domains = store.list_domains()
    return {
        "status": status,
        "drift": status["exists"] and ddns.needs_applying(),
        "domain_count": len(domains),
        "zones": sorted(Counter(d["zone_name"] for d in domains if d["zone_name"]).items()),
        "unmanaged": unmanaged_count(),
        "zone_names": [z["name"] for z in cloudflare.zone_cache.cached()],
        "update_available": store.get_setting("update_available", False),
        "deletes_on_stop": bool(store.get_config()["DELETE_ON_STOP"]),
    }


def _settings_values() -> dict:
    """The stored values the settings window's sections open with."""
    return {
        "config": store.get_config(),
        "options": schema.OPTIONS,
        "token_hint": store.token_hint(),
        "token_set_at": store.get_setting("cf_token_set_at", 0),
        "auto_update_check": store.get_setting("auto_update_check", True),
        "auto_update_apply": store.get_setting("auto_update_apply", False),
        "network_mode": store.get_setting("ddns_network_mode", "host"),
    }


def init_app(app: Flask, version: str) -> None:
    @app.context_processor
    def inject_globals():
        return {
            "app_name": APP_NAME,
            "app_version": version,
            "source_url": SOURCE_URL,
            "upstream_url": UPSTREAM_URL,
            "csrf_token": csrf_token,
            "authenticated": auth.is_authenticated(),
            "current_user": account.current_user(),
            "theme": store.get_setting("theme", "system"),
            "themes": THEMES,
            "option_groups": schema.GROUPS,
            "shell_state": _shell,
            "settings_values": _settings_values,
            "ddns_image": ddns.image_ref(),
        }

    # Globals rather than context: the UI kit imports some of its macros
    # without the page's context.
    app.add_template_global(static_url)
    app.add_template_global(icons.icon)
    app.add_template_global(js_import_map)
    app.add_template_global(js_preloads)
    app.add_template_filter(_timeago, "timeago")
    app.add_template_filter(_clock, "clock")
    app.add_template_filter(_isotime, "isotime")
    app.add_template_filter(_shortid, "shortid")
