"""A thin read-only Cloudflare client.

cfdyn never writes DNS records; that is the updater's job. This client exists
so the console can check a token before anyone commits to it, offer a real list
of zones instead of a blank text box, and show what a record currently holds.
"""

from __future__ import annotations

import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import requests

API = "https://api.cloudflare.com/client/v4"
TIMEOUT = 12

# Permissions the updater needs, as they read in Cloudflare's token editor.
NEEDED_DNS = "Zone – DNS – Edit"
NEEDED_WAF = "Account – Account Filter Lists – Edit"


class CloudflareError(RuntimeError):
    """A request reached Cloudflare and came back unusable."""


class TokenInvalid(CloudflareError):
    """The token was rejected outright."""


def _request(token: str, path: str, params: dict | None = None) -> dict[str, Any]:
    try:
        response = requests.get(
            f"{API}{path}",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            params=params or {},
            timeout=TIMEOUT,
        )
    except requests.Timeout:
        raise CloudflareError("Cloudflare didn't answer in time. Check this machine's internet connection.") from None
    except requests.RequestException as exc:
        raise CloudflareError(f"Couldn't reach Cloudflare: {exc}") from None

    if response.status_code in (401, 403):
        raise TokenInvalid(
            "Cloudflare rejected this token. Check that it was copied whole and hasn't been revoked."
        )
    try:
        payload = response.json()
    except ValueError:
        raise CloudflareError(f"Cloudflare returned an unreadable response ({response.status_code}).") from None

    if not payload.get("success", False):
        errors = payload.get("errors") or []
        detail = "; ".join(e.get("message", "") for e in errors if e.get("message"))
        raise CloudflareError(detail or f"Cloudflare returned an error ({response.status_code}).")
    return payload


def verify_token(token: str) -> dict[str, Any]:
    """Confirm the token is live. Raises TokenInvalid if Cloudflare says no."""
    payload = _request(token, "/user/tokens/verify")
    result = payload.get("result", {})
    status = result.get("status", "unknown")
    if status != "active":
        raise TokenInvalid(f"This token is {status}. Create a new one in the Cloudflare dashboard.")
    return {"id": result.get("id", ""), "status": status}


def list_zones(token: str) -> list[dict[str, str]]:
    """Every zone the token can see, which is exactly the set it can edit."""
    zones: list[dict[str, str]] = []
    page = 1
    while True:
        payload = _request(token, "/zones", {"per_page": 50, "page": page})
        for zone in payload.get("result", []):
            zones.append(
                {
                    "id": zone["id"],
                    "name": zone["name"],
                    "status": zone.get("status", ""),
                    "account": (zone.get("account") or {}).get("name", ""),
                }
            )
        info = payload.get("result_info") or {}
        if page >= int(info.get("total_pages", 1) or 1):
            break
        page += 1
    zones.sort(key=lambda z: z["name"])
    return zones


def list_records(token: str, zone_id: str) -> list[dict[str, Any]]:
    """A and AAAA records in a zone."""
    records: list[dict[str, Any]] = []
    for record_type in ("A", "AAAA"):
        page = 1
        while True:
            payload = _request(
                token,
                f"/zones/{zone_id}/dns_records",
                {"type": record_type, "per_page": 100, "page": page},
            )
            for record in payload.get("result", []):
                records.append(
                    {
                        "name": record["name"],
                        "type": record["type"],
                        "content": record["content"],
                        "proxied": bool(record.get("proxied")),
                        "ttl": record.get("ttl", 1),
                        "comment": record.get("comment") or "",
                    }
                )
            info = payload.get("result_info") or {}
            if page >= int(info.get("total_pages", 1) or 1):
                break
            page += 1
    return records


def match_zone(hostname: str, zones: list[dict[str, str]]) -> dict[str, str] | None:
    """Find the zone a hostname belongs to, preferring the most specific match."""
    host = hostname.lower().lstrip("*.").rstrip(".")
    best = None
    for zone in zones:
        name = zone["name"].lower()
        if host == name or host.endswith("." + name):
            if best is None or len(name) > len(best["name"]):
                best = zone
    return best


# --------------------------------------------------------------------------
# address detection, mirroring upstream's default provider
# --------------------------------------------------------------------------

_TRACE = {
    4: "https://1.1.1.1/cdn-cgi/trace",
    6: "https://[2606:4700:4700::1111]/cdn-cgi/trace",
}


def detect_ip(family: int, timeout: int = 6) -> str:
    """Ask Cloudflare what address it sees us from. Empty string if unreachable.

    This is the console's own view, used to show the address and to compare it
    against what the records hold. It is deliberately the same method upstream
    uses by default (cloudflare.trace) so the two agree.
    """
    try:
        response = requests.get(_TRACE[family], timeout=timeout)
        response.raise_for_status()
    except requests.RequestException:
        return ""
    for line in response.text.splitlines():
        if line.startswith("ip="):
            address = line[3:].strip()
            if family == 4 and ":" in address:
                return ""
            if family == 6 and ":" not in address:
                return ""
            return address
    return ""


def detect_both(timeout: int = 6) -> tuple[str, str]:
    return detect_ip(4, timeout), detect_ip(6, timeout)


class ZoneCache:
    """Zones change rarely; refetching them on every page view does not."""

    def __init__(self, ttl: float = 300.0) -> None:
        self.ttl = ttl
        self._zones: list[dict[str, str]] = []
        self._fetched_at = 0.0

    def get(self, token: str, force: bool = False) -> list[dict[str, str]]:
        if force or not self._zones or time.time() - self._fetched_at > self.ttl:
            self._zones = list_zones(token)
            self._fetched_at = time.time()
        return self._zones

    def fresh(self) -> bool:
        return bool(self._zones) and time.time() - self._fetched_at <= self.ttl

    def cached(self) -> list[dict[str, str]]:
        """Whatever is on hand, without touching the network."""
        return self._zones

    def invalidate(self) -> None:
        self._zones = []
        self._fetched_at = 0.0


class RecordCache:
    """Per-zone A/AAAA records.

    Records change more often than zones (tracking them is the point of this
    tool), so this exists to keep page loads cheap, not to hide changes. Anything the
    user can do to ask for fresh data forces a refetch. The monitor reads the
    managed zones every five minutes, a little more often than they go stale.
    """

    AT_ONCE = 6

    def __init__(self, ttl: float = 420.0) -> None:
        self.ttl = ttl
        self._by_zone: dict[str, tuple[float, list[dict[str, Any]]]] = {}

    def get(self, token: str, zone_id: str, force: bool = False) -> list[dict[str, Any]]:
        entry = self._by_zone.get(zone_id)
        if force or entry is None or time.time() - entry[0] > self.ttl:
            records = list_records(token, zone_id)
            self._by_zone[zone_id] = (time.time(), records)
            return records
        return entry[1]

    def read(self, token: str, zone_ids: Iterable[str], force: bool = False) -> dict[str, str]:
        """Have the records of these zones on hand, read several at a time.
        Returns what went wrong, by zone; what was known of that zone stays."""
        def one(zone_id: str) -> tuple[str, str]:
            try:
                self.get(token, zone_id, force=force)
            except CloudflareError as exc:
                return zone_id, str(exc)
            return zone_id, ""

        with ThreadPoolExecutor(max_workers=self.AT_ONCE) as pool:
            return {zone_id: error for zone_id, error in pool.map(one, zone_ids) if error}

    def fresh(self, zone_id: str) -> bool:
        return time.time() - self.read_at(zone_id) <= self.ttl

    def read_at(self, zone_id: str) -> float:
        entry = self._by_zone.get(zone_id)
        return entry[0] if entry else 0.0

    def cached(self, zone_id: str) -> list[dict[str, Any]] | None:
        """Whatever is on hand for this zone, without touching the network."""
        entry = self._by_zone.get(zone_id)
        return entry[1] if entry else None

    def invalidate(self) -> None:
        self._by_zone.clear()


zone_cache = ZoneCache()
record_cache = RecordCache()
