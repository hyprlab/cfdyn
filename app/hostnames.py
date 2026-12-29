"""The hostnames cfdyn manages, and the records in Cloudflare it doesn't yet."""

from __future__ import annotations

import time

from flask import Blueprint, flash, jsonify, render_template, request

from . import auth, cloudflare, ddns, schema, store
from .monitor import monitor

bp = Blueprint("hostnames", __name__)

# How many zones to read automatically on a page view. Beyond this the page says
# what it skipped and leaves the rest to an explicit refresh, so an account with a
# lot of zones doesn't turn every page load into a hundred API calls.
AUTO_SCAN_ZONE_LIMIT = 12


# --------------------------------------------------------------------------
# reading Cloudflare
# --------------------------------------------------------------------------

def _read_zones() -> tuple[str, list[dict]]:
    token = store.get_token()
    if not token:
        return "", []
    try:
        return token, cloudflare.zone_cache.get(token)
    except cloudflare.CloudflareError as exc:
        flash(str(exc), "error")
        return token, []


def _scan_zones(token: str, zones: list[dict], *, force: bool = False) -> tuple[dict, list[str]]:
    """The A and AAAA records of each zone, by zone id, and the names of any
    zones deliberately left unread."""
    by_zone: dict[str, list[dict]] = {}
    skipped: list[str] = []
    managed_zone_ids = {d["zone_id"] for d in store.list_domains() if d["zone_id"]}

    for index, zone in enumerate(zones):
        zone_id = zone["id"]
        # Zones holding something we manage are always read; the rest fill in up
        # to the limit, or entirely when the user asked for a refresh.
        wanted = force or zone_id in managed_zone_ids or index < AUTO_SCAN_ZONE_LIMIT
        try:
            if wanted:
                records = cloudflare.record_cache.get(token, zone_id, force=force)
            else:
                records = cloudflare.record_cache.cached(zone_id)
                if records is None:
                    skipped.append(zone["name"])
                    continue
        except cloudflare.CloudflareError as exc:
            flash(f"Couldn't read {zone['name']}: {exc}", "error")
            continue
        by_zone[zone_id] = records
    return by_zone, skipped


def _unmanaged(zones: list[dict], by_zone: dict[str, list[dict]]) -> list[dict]:
    """Hostnames with records in Cloudflare that cfdyn isn't managing, by zone."""
    managed = {d["name"] for d in store.list_domains()}
    found = []
    for zone in zones:
        entries: dict[str, dict] = {}
        for record in by_zone.get(zone["id"], []):
            if record["name"] in managed:
                continue
            entry = entries.setdefault(
                record["name"], {"name": record["name"], "proxied": False, "content": {}}
            )
            entry["proxied"] = entry["proxied"] or record["proxied"]
            entry["content"][record["type"]] = record["content"]
        if entries:
            found.append({"zone": zone, "records": sorted(entries.values(), key=lambda e: e["name"])})
    return found


def _unmanaged_cached() -> list[dict]:
    zones = cloudflare.zone_cache.cached()
    by_zone = {z["id"]: cloudflare.record_cache.cached(z["id"]) or [] for z in zones}
    return _unmanaged(zones, by_zone)


def unmanaged_count() -> int:
    """For the sidebar: what is known without asking Cloudflare."""
    return sum(len(group["records"]) for group in _unmanaged_cached())


# --------------------------------------------------------------------------
# pages
# --------------------------------------------------------------------------

@bp.get("/hostnames")
@auth.login_required
def index():
    token, zones = _read_zones()
    by_zone, _ = _scan_zones(token, zones)
    live: dict[str, dict[str, str]] = {}
    for records in by_zone.values():
        for record in records:
            live.setdefault(record["name"], {})[record["type"]] = record["content"]

    domains = store.list_domains()
    zone = request.args.get("zone", "")
    if zone:
        domains = [d for d in domains if d["zone_name"] == zone]
    sample = store.latest_sample() or {}
    return render_template(
        "hostnames.html",
        domains=domains,
        zone=zone,
        live=live,
        detected={"A": sample.get("ip4", ""), "AAAA": sample.get("ip6", "")},
    )


@bp.get("/hostnames/unmanaged")
@auth.login_required
def unmanaged():
    token, zones = _read_zones()
    by_zone, skipped = _scan_zones(token, zones)
    return render_template(
        "unmanaged.html",
        available=_unmanaged(zones, by_zone),
        skipped_zones=skipped,
        last_sync=store.get_setting("cf_last_sync", 0),
    )


# --------------------------------------------------------------------------
# changes
# --------------------------------------------------------------------------

def _families(value) -> dict[str, bool]:
    if value not in ("both", "ip4", "ip6"):
        value = "both"
    return {"use_ip4": value in ("both", "ip4"), "use_ip6": value in ("both", "ip6")}


def _find(domain_id: int) -> dict | None:
    return next((d for d in store.list_domains() if d["id"] == domain_id), None)


def _body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


GONE = {"error": "That hostname is no longer in the list. Reload the page."}, 404


@bp.post("/hostnames")
@auth.login_required
def add():
    data = _body()
    try:
        name = schema.validate_domain(str(data.get("name", "")))
    except schema.ValidationError as exc:
        return {"error": str(exc)}, 400
    if any(d["name"] == name for d in store.list_domains()):
        return {"error": f"{name} is already in the list."}, 400

    token = store.get_token()
    try:
        zones = cloudflare.zone_cache.get(token) if token else []
    except cloudflare.CloudflareError as exc:
        return {"error": str(exc)}, 502
    zone = cloudflare.match_zone(name, zones)
    if zone is None:
        return {"error": f"{name} isn't in a zone this token can edit. Check the spelling, "
                         "or add the zone to the token."}, 400

    store.add_domain(name, zone_name=zone["name"], zone_id=zone["id"],
                     proxied=bool(data.get("proxied")), **_families(data.get("families")))
    monitor.invalidate_records()
    return jsonify(name=name)


@bp.post("/hostnames/<int:domain_id>")
@auth.login_required
def update(domain_id: int):
    """Changes only what is sent: the form sends everything, a row's switch
    just whether the hostname is kept updated."""
    if _find(domain_id) is None:
        return GONE
    data = _body()
    fields = {key: bool(data[key]) for key in ("proxied", "enabled") if key in data}
    if "families" in data:
        fields.update(_families(data["families"]))
    store.update_domain(domain_id, **fields)
    monitor.invalidate_records()
    return jsonify(apply=ddns.needs_applying())


@bp.post("/hostnames/<int:domain_id>/delete")
@auth.login_required
def delete(domain_id: int):
    """Answers with what was removed, which is what Undo sends to restore()."""
    domain = _find(domain_id)
    if domain is None:
        return GONE
    store.delete_domain(domain_id)
    monitor.invalidate_records()
    return jsonify(removed=domain, apply=ddns.needs_applying())


@bp.post("/hostnames/restore")
@auth.login_required
def restore():
    data = _body()
    try:
        name = schema.validate_domain(str(data.get("name", "")))
    except schema.ValidationError as exc:
        return {"error": str(exc)}, 400
    store.add_domain(
        name,
        zone_name=str(data.get("zone_name", "")),
        zone_id=str(data.get("zone_id", "")),
        use_ip4=bool(data.get("use_ip4")),
        use_ip6=bool(data.get("use_ip6")),
        proxied=bool(data.get("proxied")),
    )
    if not data.get("enabled", True):
        # Adding always starts a hostname active.
        added = next(d for d in store.list_domains() if d["name"] == name)
        store.update_domain(added["id"], enabled=False)
    monitor.invalidate_records()
    return jsonify(ok=True)


@bp.post("/hostnames/import")
@auth.login_required
def import_records():
    """Take on records that already exist in Cloudflare, each with the proxy
    setting it has there and, unless told otherwise, the record types."""
    data = _body()
    wanted = data.get("names")
    known = {
        record["name"]: (group["zone"], record)
        for group in _unmanaged_cached()
        for record in group["records"]
    }
    names = [n for n in wanted if n in known] if isinstance(wanted, list) else []
    if not names:
        return {"error": "Those records have changed. Reload the page and choose again."}, 400

    families = data.get("families", "match")
    for name in names:
        zone, record = known[name]
        if families == "match":
            use = {"use_ip4": "A" in record["content"], "use_ip6": "AAAA" in record["content"]}
        else:
            use = _families(families)
        store.add_domain(name, zone_name=zone["name"], zone_id=zone["id"],
                         proxied=record["proxied"], **use)
    monitor.invalidate_records()
    return jsonify(added=len(names))


@bp.post("/hostnames/refresh")
@auth.login_required
def refresh():
    """Re-read every zone the token can edit, ignoring anything cached."""
    token = store.get_token()
    if not token:
        return {"error": "Add a Cloudflare API token first."}, 400

    cloudflare.zone_cache.invalidate()
    cloudflare.record_cache.invalidate()
    monitor.invalidate_records()
    try:
        zones = cloudflare.zone_cache.get(token, force=True)
    except cloudflare.CloudflareError as exc:
        return {"error": str(exc)}, 502
    # A zone that can't be read is reported by a flash on the page that follows.
    _scan_zones(token, zones, force=True)
    store.set_setting("cf_last_sync", time.time())
    return jsonify(zones=len(zones), unmanaged=unmanaged_count())
