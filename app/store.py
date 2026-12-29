"""Persistence: settings, the domain table, sync samples and the audit log.

SQLite in a volume, with the Cloudflare token encrypted at rest under a key
that lives beside it at 0600. Connections are per-thread because the monitor
runs alongside request handlers.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from . import schema

DATA_DIR = os.environ.get("CFDYN_DATA_DIR", "/data")
DB_PATH = os.path.join(DATA_DIR, "cfdyn.db")
KEY_PATH = os.path.join(DATA_DIR, "secret.key")

_local = threading.local()
_write_lock = threading.Lock()

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ddns_config (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS domains (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name      TEXT NOT NULL UNIQUE,
    zone_name TEXT NOT NULL DEFAULT '',
    zone_id   TEXT NOT NULL DEFAULT '',
    use_ip4   INTEGER NOT NULL DEFAULT 1,
    use_ip6   INTEGER NOT NULL DEFAULT 1,
    proxied   INTEGER NOT NULL DEFAULT 0,
    enabled   INTEGER NOT NULL DEFAULT 1,
    added_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS samples (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    ts     REAL NOT NULL,
    state  TEXT NOT NULL,
    ip4    TEXT NOT NULL DEFAULT '',
    ip6    TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS samples_ts ON samples (ts DESC);
CREATE TABLE IF NOT EXISTS events (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      REAL NOT NULL,
    level   TEXT NOT NULL,
    message TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_ts ON events (ts DESC);
CREATE TABLE IF NOT EXISTS syncs (
    id  INTEGER PRIMARY KEY AUTOINCREMENT,
    ts  REAL NOT NULL,
    log TEXT NOT NULL
);
"""


def connect() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is None:
        os.makedirs(DATA_DIR, exist_ok=True)
        conn = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        _local.conn = conn
    return conn


def init() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = connect()
    with _write_lock:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    _fernet()  # materialise the key on first boot


# --------------------------------------------------------------------------
# encryption
# --------------------------------------------------------------------------

def _fernet() -> Fernet:
    cached = getattr(_local, "fernet", None)
    if cached is not None:
        return cached
    env_key = os.environ.get("CFDYN_SECRET_KEY", "").strip()
    if env_key:
        key = env_key.encode()
    elif os.path.exists(KEY_PATH):
        with open(KEY_PATH, "rb") as fh:
            key = fh.read().strip()
    else:
        key = Fernet.generate_key()
        os.makedirs(DATA_DIR, exist_ok=True)
        fd = os.open(KEY_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(key)
    _local.fernet = Fernet(key)
    return _local.fernet


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken:
        return ""


# --------------------------------------------------------------------------
# settings / config key-value
# --------------------------------------------------------------------------

def _kv_get(table: str, key: str, default: Any = None) -> Any:
    row = connect().execute(f"SELECT value FROM {table} WHERE key = ?", (key,)).fetchone()
    if row is None:
        return default
    try:
        return json.loads(row["value"])
    except json.JSONDecodeError:
        return row["value"]


def _kv_set(table: str, key: str, value: Any) -> None:
    conn = connect()
    with _write_lock:
        conn.execute(
            f"INSERT INTO {table} (key, value) VALUES (?, ?) "
            f"ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )
        conn.commit()


def get_setting(key: str, default: Any = None) -> Any:
    return _kv_get("settings", key, default)


def set_setting(key: str, value: Any) -> None:
    _kv_set("settings", key, value)


def add_setting(key: str, value: Any) -> bool:
    """Save a setting only if it was never saved; False leaves the first one."""
    conn = connect()
    with _write_lock:
        added = conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO NOTHING",
            (key, json.dumps(value)),
        ).rowcount
        conn.commit()
    return added == 1


def get_config() -> dict[str, Any]:
    """Every upstream option, defaults filled in for anything never set."""
    config = schema.defaults()
    for row in connect().execute("SELECT key, value FROM ddns_config"):
        if row["key"] in config:
            try:
                config[row["key"]] = json.loads(row["value"])
            except json.JSONDecodeError:
                config[row["key"]] = row["value"]
    return config


def set_config(values: dict[str, Any]) -> None:
    conn = connect()
    with _write_lock:
        for key, value in values.items():
            conn.execute(
                "INSERT INTO ddns_config (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, json.dumps(value)),
            )
        conn.commit()


# --------------------------------------------------------------------------
# the Cloudflare token
# --------------------------------------------------------------------------

def set_token(token: str) -> None:
    set_setting("cf_token", encrypt(token))
    set_setting("cf_token_set_at", time.time())


def get_token() -> str:
    stored = get_setting("cf_token", "")
    return decrypt(stored) if stored else ""


def has_token() -> bool:
    return bool(get_setting("cf_token", ""))


def token_hint() -> str:
    """Last four characters, for confirming which token is in use without showing it."""
    token = get_token()
    return f"…{token[-4:]}" if len(token) >= 4 else ""


def clear_token() -> None:
    conn = connect()
    with _write_lock:
        conn.execute("DELETE FROM settings WHERE key IN ('cf_token', 'cf_token_set_at')")
        conn.commit()


# --------------------------------------------------------------------------
# domains
# --------------------------------------------------------------------------

def list_domains() -> list[dict]:
    rows = connect().execute(
        "SELECT * FROM domains ORDER BY zone_name, name"
    ).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "zone_name": r["zone_name"],
            "zone_id": r["zone_id"],
            "use_ip4": bool(r["use_ip4"]),
            "use_ip6": bool(r["use_ip6"]),
            "proxied": bool(r["proxied"]),
            "enabled": bool(r["enabled"]),
            "added_at": r["added_at"],
        }
        for r in rows
    ]


def add_domain(
    name: str,
    *,
    zone_name: str = "",
    zone_id: str = "",
    use_ip4: bool = True,
    use_ip6: bool = True,
    proxied: bool = False,
) -> None:
    name = schema.validate_domain(name)
    conn = connect()
    with _write_lock:
        conn.execute(
            "INSERT INTO domains (name, zone_name, zone_id, use_ip4, use_ip6, proxied, "
            "enabled, added_at) VALUES (?, ?, ?, ?, ?, ?, 1, ?) "
            "ON CONFLICT(name) DO UPDATE SET zone_name=excluded.zone_name, "
            "zone_id=excluded.zone_id, use_ip4=excluded.use_ip4, use_ip6=excluded.use_ip6, "
            "proxied=excluded.proxied, enabled=1",
            (name, zone_name, zone_id, int(use_ip4), int(use_ip6), int(proxied), time.time()),
        )
        conn.commit()


def update_domain(domain_id: int, **fields: Any) -> None:
    allowed = {"use_ip4", "use_ip6", "proxied", "enabled", "zone_id", "zone_name"}
    sets, params = [], []
    for key, value in fields.items():
        if key not in allowed:
            continue
        sets.append(f"{key} = ?")
        params.append(int(value) if key in {"use_ip4", "use_ip6", "proxied", "enabled"} else value)
    if not sets:
        return
    params.append(domain_id)
    conn = connect()
    with _write_lock:
        conn.execute(f"UPDATE domains SET {', '.join(sets)} WHERE id = ?", params)
        conn.commit()


def delete_domain(domain_id: int) -> None:
    conn = connect()
    with _write_lock:
        conn.execute("DELETE FROM domains WHERE id = ?", (domain_id,))
        conn.commit()


# --------------------------------------------------------------------------
# samples (the pulse rail) and events (the audit log)
# --------------------------------------------------------------------------

def add_sample(state: str, ip4: str = "", ip6: str = "", detail: str = "") -> None:
    conn = connect()
    with _write_lock:
        conn.execute(
            "INSERT INTO samples (ts, state, ip4, ip6, detail) VALUES (?, ?, ?, ?, ?)",
            (time.time(), state, ip4, ip6, detail),
        )
        # Keep roughly a week at one sample a minute; the rail only reads the tail.
        conn.execute(
            "DELETE FROM samples WHERE id NOT IN "
            "(SELECT id FROM samples ORDER BY ts DESC LIMIT 10080)"
        )
        conn.commit()


def recent_samples(limit: int = 120) -> list[dict]:
    rows = connect().execute(
        "SELECT ts, state, ip4, ip6, detail FROM samples ORDER BY ts DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in reversed(rows)]


def latest_sample() -> dict | None:
    row = connect().execute(
        "SELECT ts, state, ip4, ip6, detail FROM samples ORDER BY ts DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


def log_event(level: str, message: str) -> None:
    conn = connect()
    with _write_lock:
        conn.execute(
            "INSERT INTO events (ts, level, message) VALUES (?, ?, ?)",
            (time.time(), level, message),
        )
        conn.execute(
            "DELETE FROM events WHERE id NOT IN (SELECT id FROM events ORDER BY ts DESC LIMIT 500)"
        )
        conn.commit()


def recent_events(limit: int = 50) -> list[dict]:
    rows = connect().execute(
        "SELECT ts, level, message FROM events ORDER BY ts DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------
# syncs asked for in the console, whose container is gone once it has finished
# --------------------------------------------------------------------------

def add_sync(log: str) -> None:
    conn = connect()
    with _write_lock:
        conn.execute("INSERT INTO syncs (ts, log) VALUES (?, ?)", (time.time(), log))
        conn.execute("DELETE FROM syncs WHERE id NOT IN (SELECT id FROM syncs ORDER BY id DESC LIMIT 50)")
        conn.commit()


def sync_logs() -> list[str]:
    """Oldest first, each as Docker gave it, with timestamps."""
    return [row["log"] for row in connect().execute("SELECT log FROM syncs ORDER BY id")]
