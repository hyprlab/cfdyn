"""HTTP routes."""

from __future__ import annotations

import time

from flask import (
    Blueprint,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from . import auth, cloudflare, ddns, schema, store
from .monitor import monitor

bp = Blueprint("main", __name__)

SETUP_STEPS = ("password", "token", "hostnames", "schedule", "review")


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _draft() -> dict:
    return session.setdefault("setup", {})


def _save_draft(**values) -> None:
    draft = _draft()
    draft.update(values)
    session["setup"] = draft
    session.modified = True


def _local_path(target: str | None) -> str | None:
    """``target`` if it is a path on this site, else None. Browsers read
    ``//host`` and a leading slash plus backslash as another site, and they
    drop tabs and newlines first, so whitespace is refused too."""
    if not target or not target.startswith("/") or target[1:2] in ("/", "\\"):
        return None
    if any(ch.isspace() or ord(ch) < 32 for ch in target):
        return None
    return target


def _zones_or_flash(token: str) -> list[dict]:
    try:
        return cloudflare.zone_cache.get(token)
    except cloudflare.CloudflareError as exc:
        flash(str(exc), "error")
        return []


def _dashboard_state() -> dict:
    """One bundle of live state, shared by the dashboard and the polling endpoint."""
    status = ddns.status()
    sample = store.latest_sample() or {}
    samples = store.recent_samples(90)
    drift = False
    if status.get("exists"):
        try:
            drift = ddns.config_drift()
        except ddns.DockerUnavailable:
            drift = False
    return {
        "status": status,
        "sample": sample,
        "samples": samples,
        "config_drift": drift,
        "domain_count": len([d for d in store.list_domains() if d["enabled"]]),
        "has_token": store.has_token(),
        "last_applied": store.get_setting("last_applied", 0),
        "last_update_check": store.get_setting("last_update_check", 0),
    }


# --------------------------------------------------------------------------
# health & auth
# --------------------------------------------------------------------------

@bp.get("/healthz")
def healthz():
    from . import __version__

    return {"ok": True, "version": __version__, "time": time.time()}


@bp.route("/login", methods=["GET", "POST"])
def login():
    if not auth.is_configured():
        return redirect(url_for("main.setup"))
    if auth.is_authenticated():
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        remaining = auth.lockout_remaining()
        if remaining:
            flash(f"Too many attempts. Try again in {remaining // 60 + 1} minutes.", "error")
        elif auth.verify(request.form.get("password", "")):
            auth.login()
            return redirect(_local_path(request.args.get("next")) or url_for("main.dashboard"))
        else:
            flash("That password doesn't match.", "error")
    return render_template("login.html")


@bp.post("/logout")
@auth.login_required
def logout():
    auth.logout()
    return redirect(url_for("main.login"))


# --------------------------------------------------------------------------
# first-run setup
# --------------------------------------------------------------------------

@bp.route("/setup", methods=["GET", "POST"])
def setup():
    if store.get_setting("setup_complete", False) and not auth.is_authenticated():
        return redirect(url_for("main.login"))

    step = request.args.get("step", "password")
    if step not in SETUP_STEPS:
        step = "password"
    # Don't let anyone skip ahead past the password on a fresh install.
    if not auth.is_configured() and step != "password":
        step = "password"
    # Once a password exists, an abandoned wizard must not let a visitor set a
    # new one: continuing needs a signed-in session, and changing the password
    # goes through Account, which asks for the current one.
    if auth.is_configured():
        if not auth.is_authenticated():
            flash("Sign in to continue.", "info")
            return redirect(url_for("main.login"))
        if step == "password":
            return redirect(url_for("main.setup", step="token"))

    draft = _draft()

    if request.method == "POST":
        return _handle_setup_post(step, draft)

    context = {"step": step, "steps": SETUP_STEPS, "draft": draft}
    if step == "hostnames":
        token = draft.get("token") or store.get_token()
        zones = _zones_or_flash(token) if token else []
        context["zones"] = zones
        context["records"] = _wizard_records(token, zones)
        context["selected"] = draft.get("hostnames", [])
    if step == "schedule":
        context["config"] = {**schema.defaults(), **draft.get("config", {})}
    if step == "review":
        context["summary"] = _wizard_summary(draft)
    return render_template("setup.html", **context)


def _wizard_records(token: str, zones: list[dict]) -> dict[str, list[dict]]:
    """Existing A/AAAA records per zone, so the picker shows real hostnames."""
    out: dict[str, list[dict]] = {}
    if not token:
        return out
    for zone in zones[:10]:  # a picker, not an audit; keep first-run fast
        try:
            records = cloudflare.list_records(token, zone["id"])
        except cloudflare.CloudflareError:
            continue
        seen: dict[str, dict] = {}
        for record in records:
            entry = seen.setdefault(
                record["name"], {"name": record["name"], "types": set(), "proxied": False}
            )
            entry["types"].add(record["type"])
            entry["proxied"] = entry["proxied"] or record["proxied"]
        out[zone["id"]] = sorted(
            ({**e, "types": sorted(e["types"])} for e in seen.values()), key=lambda e: e["name"]
        )
    return out


def _wizard_summary(draft: dict) -> dict:
    hostnames = draft.get("hostnames", [])
    config = {**schema.defaults(), **draft.get("config", {})}
    domains = [
        {
            "name": h["name"],
            "use_ip4": h.get("use_ip4", True),
            "use_ip6": h.get("use_ip6", True),
            "proxied": h.get("proxied", False),
            "enabled": True,
        }
        for h in hostnames
    ]
    env = schema.render_env(config)
    env.update(schema.compile_domain_env(domains))
    env["CLOUDFLARE_API_TOKEN_FILE"] = ddns.TOKEN_PATH_IN_DDNS
    return {"hostnames": hostnames, "config": config, "env": env, "image": ddns.image_ref()}


def _handle_setup_post(step: str, draft: dict):
    if step == "password":
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        if password != confirm:
            flash("The two passwords don't match.", "error")
            return redirect(url_for("main.setup", step="password"))
        try:
            first = auth.set_first_password(password)
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("main.setup", step="password"))
        if not first:
            flash("Sign in to continue.", "info")
            return redirect(url_for("main.login"))
        auth.login()
        return redirect(url_for("main.setup", step="token"))

    if not auth.is_authenticated():
        return redirect(url_for("main.login"))

    if step == "token":
        token = request.form.get("token", "").strip()
        try:
            cloudflare.verify_token(token)
        except cloudflare.CloudflareError as exc:
            flash(str(exc), "error")
            return redirect(url_for("main.setup", step="token"))
        _save_draft(token=token)
        cloudflare.zone_cache.invalidate()
        zones = _zones_or_flash(token)
        if not zones:
            flash(
                "That token works, but it can't see any zones. Give it Zone – DNS – Edit on the "
                "zones you want to manage.",
                "warn",
            )
            return redirect(url_for("main.setup", step="token"))
        flash(f"Token accepted. It can edit {len(zones)} zone{'s' if len(zones) != 1 else ''}.", "success")
        return redirect(url_for("main.setup", step="hostnames"))

    if step == "hostnames":
        hostnames = _parse_hostname_form()
        if not hostnames:
            flash("Pick at least one hostname to keep updated.", "error")
            return redirect(url_for("main.setup", step="hostnames"))
        _save_draft(hostnames=hostnames)
        return redirect(url_for("main.setup", step="schedule"))

    if step == "schedule":
        config, errors = _parse_config_form(request.form, only={"UPDATE_CRON", "TTL", "IP6_PROVIDER"})
        if errors:
            for message in errors.values():
                flash(message, "error")
            return redirect(url_for("main.setup", step="schedule"))
        _save_draft(config=config)
        return redirect(url_for("main.setup", step="review"))

    if step == "review":
        return _finish_setup(draft)

    return redirect(url_for("main.setup"))


def _parse_hostname_form() -> list[dict]:
    """Collect checked existing records plus anything typed in by hand."""
    token = _draft().get("token") or store.get_token()
    zones = cloudflare.zone_cache.get(token) if token else []
    chosen: dict[str, dict] = {}

    for name in request.form.getlist("hostname"):
        try:
            clean = schema.validate_domain(name)
        except schema.ValidationError:
            continue
        chosen[clean] = {"name": clean, "use_ip4": True, "use_ip6": True, "proxied": False}

    for line in request.form.get("extra_hostnames", "").replace(",", "\n").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            clean = schema.validate_domain(line)
        except schema.ValidationError as exc:
            flash(str(exc), "warn")
            continue
        chosen.setdefault(clean, {"name": clean, "use_ip4": True, "use_ip6": True, "proxied": False})

    proxied = set(request.form.getlist("proxied"))
    families = request.form.get("families", "both")
    for name, entry in chosen.items():
        entry["proxied"] = name in proxied
        entry["use_ip4"] = families in ("both", "ip4")
        entry["use_ip6"] = families in ("both", "ip6")
        zone = cloudflare.match_zone(name, zones)
        entry["zone_id"] = zone["id"] if zone else ""
        entry["zone_name"] = zone["name"] if zone else ""
    return list(chosen.values())


def _parse_config_form(form, only: set[str] | None = None) -> tuple[dict, dict]:
    config: dict = {}
    errors: dict[str, str] = {}
    for option in schema.OPTIONS:
        if only is not None and option.key not in only:
            continue
        if option.type == "bool":
            raw = option.key in form
        elif f"{option.key}__custom" in form and form.get(option.key) == "__custom__":
            raw = form.get(f"{option.key}__custom", "")
        else:
            raw = form.get(option.key, "")
            if only is None and option.key not in form:
                continue
        try:
            config[option.key] = schema.coerce(option, raw)
        except schema.ValidationError as exc:
            errors[option.key] = f"{option.label}: {exc}"
    return config, errors


def _finish_setup(draft: dict):
    token = draft.get("token", "")
    hostnames = draft.get("hostnames", [])
    if not token or not hostnames:
        flash("Setup is missing a step. Start again from the token.", "error")
        return redirect(url_for("main.setup", step="token"))

    store.set_token(token)
    store.set_config({**schema.defaults(), **draft.get("config", {})})
    for entry in hostnames:
        store.add_domain(
            entry["name"],
            zone_name=entry.get("zone_name", ""),
            zone_id=entry.get("zone_id", ""),
            use_ip4=entry.get("use_ip4", True),
            use_ip6=entry.get("use_ip6", True),
            proxied=entry.get("proxied", False),
        )
    store.set_setting("setup_complete", True)
    session.pop("setup", None)

    try:
        ddns.apply_config(pull=True)
    except (ddns.DockerUnavailable, RuntimeError) as exc:
        flash(f"Saved, but the updater didn't start: {exc}", "error")
        return redirect(url_for("main.updater"))

    monitor.invalidate_records()
    # Take one reading now so the dashboard has something to show immediately
    # instead of an empty rail until the first scheduled sample.
    try:
        monitor.sample()
    except Exception:  # noqa: BLE001 - a failed first reading isn't a setup failure
        pass
    flash("The updater is running. Your hostnames will follow this machine's address.", "success")
    return redirect(url_for("main.dashboard"))


# --------------------------------------------------------------------------
# dashboard
# --------------------------------------------------------------------------

@bp.get("/")
@auth.login_required
def dashboard():
    if not store.get_setting("setup_complete", False):
        return redirect(url_for("main.setup", step="token"))
    state = _dashboard_state()
    return render_template(
        "dashboard.html",
        **state,
        domains=store.list_domains(),
        events=store.recent_events(8),
        image=ddns.image_ref(),
    )


@bp.get("/api/state")
@auth.login_required
def api_state():
    return jsonify(_dashboard_state())


@bp.post("/api/sample")
@auth.login_required
def api_sample():
    return jsonify(monitor.sample())


# --------------------------------------------------------------------------
# hostnames
# --------------------------------------------------------------------------

# How many zones to read automatically on a page view. Beyond this the page says
# what it skipped and leaves the rest to an explicit refresh, so a account with a
# lot of zones doesn't turn every page load into a hundred API calls.
AUTO_SCAN_ZONE_LIMIT = 12


def _scan_zones(token: str, zones: list[dict], *, force: bool = False) -> tuple[dict, dict, list]:
    """Read A/AAAA records across zones.

    Returns the live record map, the per-zone record lists, and the names of any
    zones deliberately left unread.
    """
    live: dict[str, dict[str, str]] = {}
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
            flash(f"Couldn't read {zone['name']}: {exc}", "warn")
            continue

        by_zone[zone_id] = records
        for record in records:
            live.setdefault(record["name"], {})[record["type"]] = record["content"]
    return live, by_zone, skipped


@bp.get("/hostnames")
@auth.login_required
def hostnames():
    token = store.get_token()
    zones = _zones_or_flash(token) if token else []
    domains = store.list_domains()
    sample = store.latest_sample() or {}

    live, by_zone, skipped = _scan_zones(token, zones) if token else ({}, {}, [])

    # Anything in Cloudflare that cfdyn isn't managing yet, so a record added in
    # the Cloudflare dashboard shows up here.
    managed_names = {d["name"] for d in domains}
    available: list[dict] = []
    for zone in zones:
        entries: dict[str, dict] = {}
        for record in by_zone.get(zone["id"], []):
            if record["name"] in managed_names:
                continue
            entry = entries.setdefault(
                record["name"],
                {"name": record["name"], "types": set(), "proxied": False, "content": {}},
            )
            entry["types"].add(record["type"])
            entry["proxied"] = entry["proxied"] or record["proxied"]
            entry["content"][record["type"]] = record["content"]
        if entries:
            available.append(
                {
                    "zone": zone,
                    "records": sorted(
                        ({**e, "types": sorted(e["types"])} for e in entries.values()),
                        key=lambda e: e["name"],
                    ),
                }
            )

    return render_template(
        "hostnames.html",
        domains=domains,
        zones=zones,
        live=live,
        available=available,
        available_count=sum(len(a["records"]) for a in available),
        skipped_zones=skipped,
        last_sync=store.get_setting("cf_last_sync", 0),
        detected_ip4=sample.get("ip4", ""),
        detected_ip6=sample.get("ip6", ""),
        drift=ddns.config_drift() if ddns.available() else False,
    )


@bp.post("/hostnames/refresh")
@auth.login_required
def hostnames_refresh():
    """Re-read every authorized zone and its records, ignoring anything cached."""
    token = store.get_token()
    if not token:
        flash("Add a Cloudflare API token first.", "error")
        return redirect(url_for("main.hostnames"))

    cloudflare.zone_cache.invalidate()
    cloudflare.record_cache.invalidate()
    monitor.invalidate_records()
    try:
        zones = cloudflare.zone_cache.get(token, force=True)
    except cloudflare.CloudflareError as exc:
        flash(str(exc), "error")
        return redirect(url_for("main.hostnames"))

    live, _, _ = _scan_zones(token, zones, force=True)
    store.set_setting("cf_last_sync", time.time())

    known = {d["name"] for d in store.list_domains()}
    new_count = len([name for name in live if name not in known])
    flash(
        f"Read {len(zones)} zone{'s' if len(zones) != 1 else ''} from Cloudflare. "
        + (
            f"{new_count} hostname{'s' if new_count != 1 else ''} here "
            f"{'are' if new_count != 1 else 'is'} not managed yet."
            if new_count
            else "Everything in Cloudflare is already managed."
        ),
        "success",
    )
    return redirect(url_for("main.hostnames"))


@bp.post("/hostnames/import")
@auth.login_required
def hostnames_import():
    """Take on a set of records that already exist in Cloudflare."""
    names = request.form.getlist("hostname")
    if not names:
        flash("Tick the hostnames you want cfdyn to manage.", "error")
        return redirect(url_for("main.hostnames"))

    token = store.get_token()
    zones = cloudflare.zone_cache.get(token) if token else []
    proxied = set(request.form.getlist("proxied"))
    families = request.form.get("families", "match")

    added = 0
    for raw in names:
        try:
            name = schema.validate_domain(raw)
        except schema.ValidationError as exc:
            flash(str(exc), "warn")
            continue
        zone = cloudflare.match_zone(name, zones)
        if zone is None:
            flash(f"{name} isn't inside any zone this token can edit.", "warn")
            continue

        if families == "match":
            # Follow whichever record types Cloudflare already has for the name.
            types = set(request.form.getlist(f"types__{raw}"))
            use_ip4 = "A" in types or not types
            use_ip6 = "AAAA" in types
        else:
            use_ip4 = families in ("both", "ip4")
            use_ip6 = families in ("both", "ip6")

        store.add_domain(
            name,
            zone_name=zone["name"],
            zone_id=zone["id"],
            use_ip4=use_ip4,
            use_ip6=use_ip6,
            proxied=name in proxied,
        )
        added += 1

    if added:
        monitor.invalidate_records()
        flash(
            f"Now managing {added} hostname{'s' if added != 1 else ''}. "
            "Apply the change to start updating them.",
            "success",
        )
    return redirect(url_for("main.hostnames"))


@bp.post("/hostnames/add")
@auth.login_required
def hostnames_add():
    raw = request.form.get("name", "")
    try:
        name = schema.validate_domain(raw)
    except schema.ValidationError as exc:
        flash(str(exc), "error")
        return redirect(url_for("main.hostnames"))

    token = store.get_token()
    zones = cloudflare.zone_cache.get(token) if token else []
    zone = cloudflare.match_zone(name, zones)
    if zone is None:
        flash(
            f"{name} isn't inside any zone this token can edit. Add the zone to the token's "
            "permissions, or check the spelling.",
            "error",
        )
        return redirect(url_for("main.hostnames"))

    families = request.form.get("families", "both")
    store.add_domain(
        name,
        zone_name=zone["name"],
        zone_id=zone["id"],
        use_ip4=families in ("both", "ip4"),
        use_ip6=families in ("both", "ip6"),
        proxied=bool(request.form.get("proxied")),
    )
    monitor.invalidate_records()
    flash(f"Added {name}. Apply the change to start updating it.", "success")
    return redirect(url_for("main.hostnames"))


@bp.post("/hostnames/<int:domain_id>")
@auth.login_required
def hostnames_update(domain_id: int):
    action = request.form.get("action", "save")
    if action == "delete":
        store.delete_domain(domain_id)
        flash("Hostname removed. Its DNS record is left exactly as it is.", "success")
    else:
        families = request.form.get("families", "both")
        store.update_domain(
            domain_id,
            use_ip4=families in ("both", "ip4"),
            use_ip6=families in ("both", "ip6"),
            proxied=bool(request.form.get("proxied")),
            enabled=bool(request.form.get("enabled")),
        )
        flash("Hostname updated. Apply the change to put it into effect.", "success")
    monitor.invalidate_records()
    return redirect(url_for("main.hostnames"))


# --------------------------------------------------------------------------
# settings
# --------------------------------------------------------------------------

@bp.route("/settings", methods=["GET", "POST"])
@auth.login_required
def settings():
    if request.method == "POST":
        config, errors = _parse_config_form(request.form, only=set(schema.BY_KEY))
        if errors:
            for message in errors.values():
                flash(message, "error")
        else:
            store.set_config(config)
            flash("Settings saved. Apply the change to put it into effect.", "success")
        return redirect(url_for("main.settings"))

    return render_template(
        "settings.html",
        config=store.get_config(),
        groups=schema.GROUPS,
        options=schema.OPTIONS,
        drift=ddns.config_drift() if ddns.available() else False,
        preview=ddns.preview() if ddns.available() else None,
    )


@bp.route("/account", methods=["GET", "POST"])
@auth.login_required
def account():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "password":
            try:
                auth.change_password(
                    request.form.get("current", ""), request.form.get("new", "")
                )
                flash("Password changed.", "success")
            except ValueError as exc:
                flash(str(exc), "error")
        elif action == "token":
            token = request.form.get("token", "").strip()
            try:
                cloudflare.verify_token(token)
            except cloudflare.CloudflareError as exc:
                flash(str(exc), "error")
                return redirect(url_for("main.account"))
            store.set_token(token)
            cloudflare.zone_cache.invalidate()
            monitor.invalidate_records()
            flash("Token replaced. Apply the change so the updater picks it up.", "success")
        elif action == "monitoring":
            store.set_setting("auto_update_check", bool(request.form.get("auto_update_check")))
            store.set_setting("auto_update_apply", bool(request.form.get("auto_update_apply")))
            store.set_setting(
                "ddns_network_mode", request.form.get("ddns_network_mode", "host")
            )
            flash("Preferences saved.", "success")
        return redirect(url_for("main.account"))

    return render_template(
        "account.html",
        token_hint=store.token_hint(),
        token_set_at=store.get_setting("cf_token_set_at", 0),
        auto_update_check=store.get_setting("auto_update_check", True),
        auto_update_apply=store.get_setting("auto_update_apply", False),
        network_mode=store.get_setting("ddns_network_mode", "host"),
        needed_dns=cloudflare.NEEDED_DNS,
        needed_waf=cloudflare.NEEDED_WAF,
    )


# --------------------------------------------------------------------------
# the updater container
# --------------------------------------------------------------------------

@bp.get("/updater")
@auth.login_required
def updater():
    return render_template(
        "updater.html",
        status=ddns.status(),
        image=ddns.image_ref(),
        preview=ddns.preview() if ddns.available() else None,
        drift=ddns.config_drift() if ddns.available() else False,
        last_update_check=store.get_setting("last_update_check", 0),
        update_available=store.get_setting("update_available", False),
        auto_update_check=store.get_setting("auto_update_check", True),
        auto_update_apply=store.get_setting("auto_update_apply", False),
        logs=ddns.logs(300),
        events=store.recent_events(20),
    )


@bp.post("/updater/<action>")
@auth.login_required
def updater_action(action: str):
    try:
        if action == "apply":
            ddns.apply_config()
            flash("Configuration applied. The updater is running the current settings.", "success")
        elif action == "start":
            ddns.start()
            flash("Updater started.", "success")
        elif action == "stop":
            ddns.stop()
            flash("Updater stopped. Your DNS records stay as they are.", "success")
        elif action == "restart":
            ddns.restart()
            flash("Updater restarted.", "success")
        elif action == "check":
            result = ddns.check_for_update()
            store.set_setting("update_available", result["update_available"])
            if result["update_available"]:
                flash("A newer upstream image is available. Install it when you're ready.", "info")
            elif not result["has_container"]:
                flash(f"Pulled {ddns.image_ref()}. Apply your configuration to start it.", "success")
            else:
                flash("Already running the newest upstream image.", "success")
        elif action == "update":
            ddns.apply_config(pull=True)
            store.set_setting("update_available", False)
            flash("Updated to the newest upstream image.", "success")
        elif action == "remove":
            ddns.remove()
            flash("Updater container removed.", "success")
        else:
            flash("Unknown action.", "error")
    except (ddns.DockerUnavailable, RuntimeError, OSError) as exc:
        flash(str(exc), "error")
    return redirect(request.referrer or url_for("main.updater"))


@bp.get("/api/logs")
@auth.login_required
def api_logs():
    try:
        return jsonify({"logs": ddns.logs(int(request.args.get("tail", 300)))})
    except ddns.DockerUnavailable as exc:
        return jsonify({"logs": "", "error": str(exc)}), 503


@bp.app_errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404,
                           message="There's no page at that address."), 404


@bp.app_errorhandler(500)
def server_error(exc):
    current_app.logger.exception("Unhandled error", exc_info=exc)
    return render_template("error.html", code=500,
                           message="Something broke on the way to that page. "
                                   "The details are in the console's own logs."), 500
