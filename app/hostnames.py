"""The hostnames cfdyn manages, and the records in Cloudflare it doesn't yet."""

from __future__ import annotations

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
#
# A page never waits for Cloudflare. It opens with what is on hand, however old,
# and says so; its script then asks for the rest (reading.js).
# --------------------------------------------------------------------------

def _managed_zone_ids() -> set[str]:
    return {d["zone_id"] for d in store.list_domains() if d["zone_id"]}


def _wanted(zones: list[dict]) -> list[dict]:
    """Zones holding something we manage, and the rest up to the limit."""
    managed = _managed_zone_ids()
    return [z for i, z in enumerate(zones) if z["id"] in managed or i < AUTO_SCAN_ZONE_LIMIT]


def _scanned() -> bool:
    """Whether every zone a page view reads has been read lately."""
    zones = cloudflare.zone_cache.cached()
    return cloudflare.zone_cache.fresh() and all(cloudflare.record_cache.fresh(z["id"]) for z in _wanted(zones))


def _errors(failed: dict[str, str]) -> list[str]:
    names = {z["id"]: z["name"] for z in cloudflare.zone_cache.cached()}
    names.update({d["zone_id"]: d["zone_name"] for d in store.list_domains() if d["zone_id"]})
    return [f"Couldn't read {names.get(zone_id, 'a zone')}: {error}" for zone_id, error in failed.items()]


def _read_at(zone_ids) -> float:
    """When the oldest of these was read, 0 if one never was."""
    return min((cloudflare.record_cache.read_at(zone_id) for zone_id in zone_ids), default=0.0)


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

def detected() -> dict[str, str]:
    """This network's address, by the type of record that holds it."""
    sample = store.latest_sample() or {}
    return {"A": sample.get("ip4", ""), "AAAA": sample.get("ip6", "")}


def _live(domains: list[dict]) -> dict[int, dict[str, str] | None]:
    """Each hostname's records as they were last read, None while they never were."""
    cache = cloudflare.record_cache
    live = {}
    # For a hostname whose zone was never found.
    everywhere = [r for z in cloudflare.zone_cache.cached() for r in cache.cached(z["id"]) or []]
    for d in domains:
        records = cache.cached(d["zone_id"]) if d["zone_id"] else everywhere
        live[d["id"]] = None if records is None else {
            r["type"]: r["content"] for r in records if r["name"] == d["name"]}
    return live


def live_html(domains: list[dict], now: dict[str, str]) -> dict[int, str]:
    live = _live(domains)
    return {d["id"]: render_template("partials/host_live.html", d=d, rec=live[d["id"]], detected=now)
            for d in domains}


@bp.get("/hostnames")
@auth.login_required
def index():
    domains = store.list_domains()
    zone = request.args.get("zone", "")
    zone_ids = _managed_zone_ids()
    return render_template(
        "hostnames.html",
        domains=[d for d in domains if d["zone_name"] == zone] if zone else domains,
        zone=zone,
        live=_live(domains),
        detected=detected(),
        read_at=_read_at(zone_ids),
        reading=store.has_token() and not all(map(cloudflare.record_cache.fresh, zone_ids)),
        scanned=not store.has_token() or _scanned(),
    )


@bp.get("/hostnames/live")
@auth.login_required
def live():
    """What the list's rows were waiting for: only the zones they are in."""
    failed = cloudflare.record_cache.read(store.get_token(), _managed_zone_ids())
    return jsonify(hosts=live_html(store.list_domains(), detected()), errors=_errors(failed))


def _unmanaged_page() -> dict:
    zones = cloudflare.zone_cache.cached()
    wanted = _wanted(zones)
    return {
        "available": _unmanaged_cached(),
        "skipped_zones": [z["name"] for z in zones if z not in wanted and cloudflare.record_cache.cached(z["id"]) is None],
        "read_at": _read_at(z["id"] for z in wanted),
    }


@bp.get("/hostnames/unmanaged")
@auth.login_required
def unmanaged():
    return render_template("unmanaged.html", **_unmanaged_page(),
                           reading=store.has_token() and not _scanned())


@bp.get("/hostnames/unmanaged/list")
@auth.login_required
def unmanaged_list():
    """The page's content, read now where it has to be."""
    token, errors = store.get_token(), []
    if token:
        try:
            zones = cloudflare.zone_cache.get(token)
            errors = _errors(cloudflare.record_cache.read(token, [z["id"] for z in _wanted(zones)]))
        except cloudflare.CloudflareError as exc:
            errors = [str(exc)]
    return jsonify(html=render_template("partials/unmanaged.html", **_unmanaged_page(), reading=False),
                   unmanaged=unmanaged_count(), errors=errors)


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

    monitor.invalidate_records()
    try:
        zones = cloudflare.zone_cache.get(token, force=True)
    except cloudflare.CloudflareError as exc:
        return {"error": str(exc)}, 502
    for error in _errors(cloudflare.record_cache.read(token, [z["id"] for z in zones], force=True)):
        flash(error, "error")  # on the page that follows
    return jsonify(zones=len(zones), unmanaged=unmanaged_count())
