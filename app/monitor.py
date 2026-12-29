"""Background sampler.

Once a minute this records one observation: what address the world sees us at,
whether the updater is running, and whether the DNS records agree. Those
samples are what the dashboard's pulse rail draws, and they're cfdyn's own
measurement rather than a guess parsed out of somebody else's log format.
"""

from __future__ import annotations

import threading
import time

from . import cloudflare, ddns, store

SAMPLE_INTERVAL = 60.0
RECORD_CHECK_INTERVAL = 300.0
UPDATE_CHECK_INTERVAL = 24 * 3600.0

# Sample states, worst to best. The dashboard colors ticks from these.
STOPPED = "stopped"
IDLE = "idle"          # nothing configured yet
ERROR = "error"        # updater exited or Docker is unreachable
DRIFT = "drift"        # records don't match the detected address
SYNCED = "synced"
UNKNOWN = "unknown"    # couldn't detect an address this cycle


class Monitor:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._last_record_check = 0.0
        self._records: dict[str, dict[str, str]] = {}
        self._lock = threading.Lock()

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="cfdyn-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        # Let the web server bind before doing network work.
        self._stop.wait(3)
        while not self._stop.is_set():
            try:
                self.sample()
            except Exception as exc:  # a monitor must never take the app down
                store.log_event("error", f"Monitor cycle failed: {exc}")
            try:
                self._maybe_auto_update()
            except Exception as exc:
                store.log_event("error", f"Automatic update check failed: {exc}")
            self._stop.wait(SAMPLE_INTERVAL)

    # -- one observation ---------------------------------------------------

    def sample(self) -> dict:
        ip4, ip6 = cloudflare.detect_both()
        state = self._classify(ip4, ip6)
        store.add_sample(state, ip4, ip6)
        return {"state": state, "ip4": ip4, "ip6": ip6}

    def _classify(self, ip4: str, ip6: str) -> str:
        domains = [d for d in store.list_domains() if d["enabled"]]
        if not store.has_token() or not domains:
            return IDLE

        status = ddns.status()
        if not status["docker"]:
            return ERROR
        if not status["exists"]:
            return STOPPED
        if not status["running"]:
            # @once schedules exit cleanly; that isn't a failure.
            if status.get("exit_code") == 0 and str(
                store.get_config().get("UPDATE_CRON", "")
            ).strip() == "@once":
                return SYNCED
            return ERROR if status.get("exit_code") not in (0, None) else STOPPED

        if not ip4 and not ip6:
            return UNKNOWN

        matches = self._records_match(ip4, ip6, domains)
        if matches is None:
            return SYNCED  # can't check right now; the updater is up, take its word
        return SYNCED if matches else DRIFT

    def _records_match(self, ip4: str, ip6: str, domains: list[dict]) -> bool | None:
        """Compare live DNS against the detected address. None when unchecked."""
        now = time.time()
        if now - self._last_record_check > RECORD_CHECK_INTERVAL:
            if not self._refresh_records(domains):
                return None
            self._last_record_check = now
        with self._lock:
            records = dict(self._records)
        if not records:
            return None

        for domain in domains:
            entry = records.get(domain["name"])
            if entry is None:
                return False
            if domain["use_ip4"] and ip4 and entry.get("A") and entry["A"] != ip4:
                return False
            if domain["use_ip6"] and ip6 and entry.get("AAAA") and entry["AAAA"] != ip6:
                return False
        return True

    def _refresh_records(self, domains: list[dict]) -> bool:
        token = store.get_token()
        if not token:
            return False
        zone_ids = {d["zone_id"] for d in domains if d["zone_id"]}
        if not zone_ids:
            return False
        collected: dict[str, dict[str, str]] = {}
        # Through the cache, so the pages have these at hand too.
        if cloudflare.record_cache.read(token, zone_ids, force=True):
            return False
        for zone_id in zone_ids:
            for record in cloudflare.record_cache.cached(zone_id) or []:
                # A proxied record answers with Cloudflare's address, so its
                # content is the origin and still the right thing to compare.
                collected.setdefault(record["name"], {})[record["type"]] = record["content"]
        with self._lock:
            self._records = collected
        return True

    def invalidate_records(self) -> None:
        with self._lock:
            self._records = {}
        self._last_record_check = 0.0

    # -- upstream updates --------------------------------------------------

    def _maybe_auto_update(self) -> None:
        if not store.get_setting("auto_update_check", True):
            return
        last = float(store.get_setting("last_update_check", 0) or 0)
        if time.time() - last < UPDATE_CHECK_INTERVAL:
            return
        if not ddns.available():
            return
        result = ddns.check_for_update()
        # Record it either way, or the Updater page would keep reporting "current"
        # after a background check found something.
        store.set_setting("update_available", result["update_available"])
        if result["update_available"] and store.get_setting("auto_update_apply", False):
            ddns.apply_config(pull=True)
            store.set_setting("update_available", False)
            store.log_event("info", "Applied a new upstream image automatically.")


monitor = Monitor()
