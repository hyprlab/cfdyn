"""The first-run wizard: account, API token, hostnames, schedule, review.
It works without scripts, one posted form per step."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from . import auth, cloudflare, ddns, schema, store
from .monitor import monitor

bp = Blueprint("setup", __name__)

SETUP_STEPS = ("account", "token", "hostnames", "schedule", "review")


def _draft() -> dict:
    return session.setdefault("setup", {})


def _save_draft(**values) -> None:
    draft = _draft()
    draft.update(values)
    session["setup"] = draft
    session.modified = True


def _zones(token: str) -> list[dict]:
    try:
        return cloudflare.zone_cache.get(token)
    except cloudflare.CloudflareError as exc:
        flash(str(exc), "error")
        return []


@bp.route("/setup", methods=["GET", "POST"])
def index():
    if store.get_setting("setup_complete", False) and not auth.is_authenticated():
        return redirect(url_for("main.login"))

    step = request.args.get("step", "account")
    if step not in SETUP_STEPS:
        step = "account"
    # Don't let anyone skip ahead past the account on a fresh install.
    if not auth.is_configured():
        step = "account"
    # Once there is an account, an abandoned wizard must not let a visitor make
    # another: continuing needs a signed-in session, and changing the password
    # goes through Settings, which asks for the current one.
    if auth.is_configured():
        if not auth.is_authenticated():
            flash("Sign in to continue.", "info")
            return redirect(url_for("main.login"))
        if step == "account":
            return redirect(url_for("setup.index", step="token"))

    draft = _draft()

    if request.method == "POST":
        return _handle_setup_post(step, draft)

    context = {"step": step, "steps": SETUP_STEPS, "draft": draft}
    if step == "hostnames":
        token = draft.get("token") or store.get_token()
        zones = _zones(token) if token else []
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
    if step == "account":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        _save_draft(username=username[:80])  # to fill it in again after an error
        if password != request.form.get("confirm", ""):
            flash("The two passwords don't match.", "error")
            return redirect(url_for("setup.index", step="account"))
        try:
            first = auth.create_account(username, password)
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("setup.index", step="account"))
        if not first:
            flash("Sign in to continue.", "info")
            return redirect(url_for("main.login"))
        auth.login()
        return redirect(url_for("setup.index", step="token"))

    if not auth.is_authenticated():
        return redirect(url_for("main.login"))

    if step == "token":
        token = request.form.get("token", "").strip()
        try:
            cloudflare.verify_token(token)
        except cloudflare.CloudflareError as exc:
            flash(str(exc), "error")
            return redirect(url_for("setup.index", step="token"))
        _save_draft(token=token)
        cloudflare.zone_cache.invalidate()
        zones = _zones(token)
        if not zones:
            flash(
                "That token works, but it can't see any zones. Give it Zone – DNS – Edit on the "
                "zones you want to manage.",
                "warn",
            )
            return redirect(url_for("setup.index", step="token"))
        flash(f"Token accepted. It can edit {len(zones)} zone{'s' if len(zones) != 1 else ''}.", "success")
        return redirect(url_for("setup.index", step="hostnames"))

    if step == "hostnames":
        hostnames = _parse_hostname_form()
        if not hostnames:
            flash("Pick at least one hostname to keep updated.", "error")
            return redirect(url_for("setup.index", step="hostnames"))
        _save_draft(hostnames=hostnames)
        return redirect(url_for("setup.index", step="schedule"))

    if step == "schedule":
        config, errors = _parse_schedule()
        if errors:
            for message in errors:
                flash(message, "error")
            return redirect(url_for("setup.index", step="schedule"))
        _save_draft(config=config)
        return redirect(url_for("setup.index", step="review"))

    if step == "review":
        return _finish_setup(draft)

    return redirect(url_for("setup.index"))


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


def _parse_schedule() -> tuple[dict, list[str]]:
    config: dict = {}
    errors: list[str] = []
    for key in ("UPDATE_CRON", "TTL", "IP6_PROVIDER"):
        option = schema.BY_KEY[key]
        try:
            config[key] = schema.coerce(option, request.form.get(key, ""))
        except schema.ValidationError as exc:
            errors.append(f"{option.label}: {exc}")
    return config, errors


def _finish_setup(draft: dict):
    token = draft.get("token", "")
    hostnames = draft.get("hostnames", [])
    if not token or not hostnames:
        flash("Setup is missing a step. Start again from the token.", "error")
        return redirect(url_for("setup.index", step="token"))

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
        return redirect(url_for("updater.index"))

    monitor.invalidate_records()
    # Take one reading now so the dashboard has something to show immediately
    # instead of an empty rail until the first scheduled sample.
    try:
        monitor.sample()
    except Exception:  # noqa: BLE001 - a failed first reading isn't a setup failure
        pass
    flash("The updater is running. Your hostnames will follow this machine's address.", "success")
    return redirect(url_for("main.overview"))
