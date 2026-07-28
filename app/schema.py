"""Typed description of favonia/cloudflare-ddns's configuration surface.

This module is the single place that knows what the upstream tool accepts. The
settings UI renders itself from here and the container env block is compiled
from here, so tracking an upstream release means editing this table and nothing
else.

Reference: https://github.com/favonia/cloudflare-ddns
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

# Options handled specially and never rendered as a plain field: the token is
# delivered as a file, and the domain lists are compiled from the domain table.
DERIVED_KEYS = {
    "CLOUDFLARE_API_TOKEN",
    "CLOUDFLARE_API_TOKEN_FILE",
    "DOMAINS",
    "IP4_DOMAINS",
    "IP6_DOMAINS",
    "PROXIED",
}

DURATION_RE = re.compile(r"^\d+(\.\d+)?(ns|us|ms|s|m|h)(\d+(\.\d+)?(ns|us|ms|s|m|h))*$")
CRON_AT_RE = re.compile(r"^@(once|every\s+.+|hourly|daily|weekly|monthly|yearly|annually)$")
DOMAIN_RE = re.compile(
    r"^(\*\.)?([a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z]{2,63}$", re.IGNORECASE
)


class ValidationError(ValueError):
    """Raised when a submitted value doesn't fit its option."""


@dataclass(frozen=True)
class Option:
    key: str
    label: str
    help: str
    type: str  # bool | int | text | duration | cron | choice | multiline
    default: Any
    group: str
    advanced: bool = False
    choices: tuple[tuple[str, str], ...] = ()
    minimum: int | None = None
    maximum: int | None = None
    placeholder: str = ""
    # Free-form provider values (url:, static:, …) that the <select> can't cover.
    allow_custom: bool = False
    validator: Callable[[str], None] | None = field(default=None, compare=False)


def _validate_duration(value: str) -> None:
    if value and not DURATION_RE.match(value.strip()):
        raise ValidationError("Use a Go duration such as 5s, 90s, 10m or 6h.")


def _validate_cron(value: str) -> None:
    v = value.strip()
    if not v:
        raise ValidationError("A schedule is required. Use @every 5m to check every five minutes.")
    if CRON_AT_RE.match(v):
        return
    if len(v.split()) in (5, 6):
        return
    raise ValidationError(
        "Use a cron expression (e.g. */5 * * * *) or a shorthand such as @every 5m or @once."
    )


PROVIDER_CHOICES = (
    ("cloudflare.trace", "Cloudflare trace — ask Cloudflare what it sees (recommended)"),
    ("cloudflare.doh", "Cloudflare DNS-over-HTTPS — same answer, DoH transport"),
    ("local", "Local interface — read the address off this machine"),
    ("none", "Off — don't manage this address family"),
)

PROVIDER_HELP = (
    "Advanced values are accepted too: local.iface:eth0, url:https://…, "
    "url.via4:…, url.via6:…, static:203.0.113.5, static.empty and file:/path."
)


def _validate_provider(value: str) -> None:
    v = value.strip()
    if not v:
        raise ValidationError("Choose how this address should be detected.")
    simple = {c[0] for c in PROVIDER_CHOICES}
    if v in simple:
        return
    prefixes = ("local.iface:", "url:", "url.via4:", "url.via6:", "static:", "file:")
    if v == "static.empty" or any(v.startswith(p) for p in prefixes):
        return
    raise ValidationError(f"Unknown detection method. {PROVIDER_HELP}")


OPTIONS: tuple[Option, ...] = (
    # ---- detection -------------------------------------------------------
    Option(
        key="IP4_PROVIDER",
        label="IPv4 detection",
        help="How your public IPv4 address is discovered. " + PROVIDER_HELP,
        type="choice",
        default="cloudflare.trace",
        group="detection",
        choices=PROVIDER_CHOICES,
        allow_custom=True,
        validator=_validate_provider,
    ),
    Option(
        key="IP6_PROVIDER",
        label="IPv6 detection",
        help="How your public IPv6 address is discovered. Set to Off if your network has no IPv6. "
        + PROVIDER_HELP,
        type="choice",
        default="cloudflare.trace",
        group="detection",
        choices=PROVIDER_CHOICES,
        allow_custom=True,
        validator=_validate_provider,
    ),
    Option(
        key="DETECTION_TIMEOUT",
        label="Detection timeout",
        help="How long to wait for an address lookup before giving up on that attempt.",
        type="duration",
        default="5s",
        group="detection",
        advanced=True,
        placeholder="5s",
        validator=_validate_duration,
    ),
    Option(
        key="IP4_DEFAULT_PREFIX_LEN",
        label="IPv4 prefix length",
        help="CIDR prefix applied to a bare IPv4 address when adding it to a WAF list.",
        type="int",
        default=32,
        group="detection",
        advanced=True,
        minimum=8,
        maximum=32,
    ),
    Option(
        key="IP6_DEFAULT_PREFIX_LEN",
        label="IPv6 prefix length",
        help="CIDR prefix applied to a bare IPv6 address when adding it to a WAF list.",
        type="int",
        default=64,
        group="detection",
        advanced=True,
        minimum=12,
        maximum=128,
    ),
    # ---- records ---------------------------------------------------------
    Option(
        key="TTL",
        label="Record TTL",
        help="Time-to-live for records this tool creates, in seconds. 1 means automatic. "
        "Ignored for proxied records, which Cloudflare always sets to automatic.",
        type="int",
        default=1,
        group="records",
        minimum=1,
        maximum=86400,
    ),
    Option(
        key="RECORD_COMMENT",
        label="Record comment",
        help="Comment attached to records this tool creates, so you can spot them in the "
        "Cloudflare dashboard.",
        type="text",
        default="",
        group="records",
        placeholder="Managed by cfdyn",
    ),
    Option(
        key="MANAGED_RECORDS_COMMENT_REGEX",
        label="Only manage records matching",
        help="RE2 regular expression matched against a record's comment. Leave empty to manage "
        "every matching record, which is what most setups want.",
        type="text",
        default="",
        group="records",
        advanced=True,
        placeholder="^Managed by cfdyn$",
    ),
    # ---- schedule --------------------------------------------------------
    Option(
        key="UPDATE_CRON",
        label="Check schedule",
        help="How often to look for an address change. Accepts cron syntax or a shorthand "
        "like @every 5m. Use @once to check a single time and exit.",
        type="cron",
        default="@every 5m",
        group="schedule",
        placeholder="@every 5m",
        validator=_validate_cron,
    ),
    Option(
        key="UPDATE_ON_START",
        label="Check immediately on start",
        help="Run a check as soon as the updater starts instead of waiting for the first "
        "scheduled tick.",
        type="bool",
        default=True,
        group="schedule",
    ),
    Option(
        key="DELETE_ON_STOP",
        label="Delete records on stop",
        help="Remove the managed records when the updater shuts down. Off unless you want the "
        "hostnames to disappear while this machine is offline.",
        type="bool",
        default=False,
        group="schedule",
    ),
    Option(
        key="UPDATE_TIMEOUT",
        label="Update timeout",
        help="How long a single record update may take before it's abandoned.",
        type="duration",
        default="30s",
        group="schedule",
        advanced=True,
        placeholder="30s",
        validator=_validate_duration,
    ),
    Option(
        key="CACHE_EXPIRATION",
        label="Cloudflare cache lifetime",
        help="How long zone and record lookups are reused before being fetched again.",
        type="duration",
        default="6h0m0s",
        group="schedule",
        advanced=True,
        placeholder="6h0m0s",
        validator=_validate_duration,
    ),
    Option(
        key="TZ",
        label="Timezone",
        help="IANA timezone used for log timestamps and for interpreting the schedule.",
        type="text",
        default="UTC",
        group="schedule",
        placeholder="America/New_York",
    ),
    # ---- WAF lists -------------------------------------------------------
    Option(
        key="WAF_LISTS",
        label="WAF lists",
        help="Cloudflare WAF lists to keep pointed at your address, as account-id/list-name. "
        "Separate several with commas. Needs the Account Filter Lists permission on the token.",
        type="text",
        default="",
        group="waf",
        advanced=True,
        placeholder="a1b2c3.../home_ip",
    ),
    Option(
        key="WAF_LIST_DESCRIPTION",
        label="WAF list description",
        help="Description given to lists this tool creates.",
        type="text",
        default="",
        group="waf",
        advanced=True,
    ),
    Option(
        key="WAF_LIST_ITEM_COMMENT",
        label="WAF item comment",
        help="Comment attached to list items this tool creates.",
        type="text",
        default="",
        group="waf",
        advanced=True,
    ),
    Option(
        key="MANAGED_WAF_LIST_ITEMS_COMMENT_REGEX",
        label="Only manage WAF items matching",
        help="RE2 regular expression matched against a list item's comment.",
        type="text",
        default="",
        group="waf",
        advanced=True,
    ),
    # ---- notifications ---------------------------------------------------
    Option(
        key="HEALTHCHECKS",
        label="Healthchecks.io ping URL",
        help="Pinged after every successful check so an outage shows up in Healthchecks.io.",
        type="text",
        default="",
        group="notify",
        placeholder="https://hc-ping.com/…",
    ),
    Option(
        key="UPTIMEKUMA",
        label="Uptime Kuma push URL",
        help="Pinged after every successful check so an outage shows up in Uptime Kuma.",
        type="text",
        default="",
        group="notify",
        placeholder="https://kuma.example.com/api/push/…",
    ),
    Option(
        key="SHOUTRRR",
        label="Shoutrrr notification URLs",
        help="One service URL per line. Shoutrrr covers Discord, Telegram, Slack, email and more.",
        type="multiline",
        default="",
        group="notify",
        placeholder="discord://token@id",
    ),
    # ---- logging ---------------------------------------------------------
    Option(
        key="EMOJI",
        label="Emoji in logs",
        help="Upstream prefixes log lines with emoji. Turn off for plain text.",
        type="bool",
        default=True,
        group="logging",
    ),
    Option(
        key="QUIET",
        label="Quiet logging",
        help="Log only warnings and errors instead of every check.",
        type="bool",
        default=False,
        group="logging",
    ),
)

GROUPS: tuple[tuple[str, str, str], ...] = (
    ("detection", "Address detection", "Where your current public address comes from."),
    ("records", "DNS records", "What the records this tool writes should look like."),
    ("schedule", "Schedule", "How often to check, and what happens on start and stop."),
    ("notify", "Notifications", "Tell something else when a check succeeds."),
    ("waf", "WAF lists", "Keep a Cloudflare firewall list pointed at your address."),
    ("logging", "Logging", "How much the updater says, and how it says it."),
)

BY_KEY: dict[str, Option] = {o.key: o for o in OPTIONS}


def defaults() -> dict[str, Any]:
    return {o.key: o.default for o in OPTIONS}


def coerce(option: Option, raw: Any) -> Any:
    """Turn a form value into a stored value, raising ValidationError if it won't fit."""
    if option.type == "bool":
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().lower() in ("1", "true", "on", "yes")

    text = "" if raw is None else str(raw).strip()

    if option.type == "int":
        if text == "":
            return option.default
        try:
            value = int(text)
        except ValueError:
            raise ValidationError("Enter a whole number.") from None
        if option.minimum is not None and value < option.minimum:
            raise ValidationError(f"Must be at least {option.minimum}.")
        if option.maximum is not None and value > option.maximum:
            raise ValidationError(f"Must be at most {option.maximum}.")
        return value

    if option.type == "multiline":
        return "\n".join(line.strip() for line in text.splitlines() if line.strip())

    if option.validator:
        option.validator(text)
    return text


def render_env(config: dict[str, Any]) -> dict[str, str]:
    """Compile stored values into the env block for the container.

    Values equal to the upstream default are omitted, so the container's
    environment stays a readable record of what was actually customised.
    """
    env: dict[str, str] = {}
    for option in OPTIONS:
        value = config.get(option.key, option.default)
        if value is None or value == "" or value == option.default:
            continue
        if option.type == "bool":
            env[option.key] = "true" if value else "false"
        else:
            env[option.key] = str(value)
    # A default that must be explicit: upstream needs TZ to match the console's
    # clock, otherwise a cron schedule silently drifts against what's displayed.
    env.setdefault("TZ", str(config.get("TZ") or "UTC"))
    return env


def validate_domain(name: str) -> str:
    n = name.strip().lower().rstrip(".")
    if not n:
        raise ValidationError("Enter a hostname.")
    if not DOMAIN_RE.match(n):
        raise ValidationError(f"{name!r} isn't a valid hostname.")
    return n


def compile_domain_env(domains: list[dict]) -> dict[str, str]:
    """Turn the domain table into DOMAINS / IP4_DOMAINS / IP6_DOMAINS / PROXIED.

    A domain covering both families goes in DOMAINS; single-family domains go in
    the family-specific list. PROXIED becomes a plain boolean when every domain
    agrees, and an is(...) expression when they don't.
    """
    both, only4, only6 = [], [], []
    for d in domains:
        if not d.get("enabled", True):
            continue
        if d["use_ip4"] and d["use_ip6"]:
            both.append(d["name"])
        elif d["use_ip4"]:
            only4.append(d["name"])
        elif d["use_ip6"]:
            only6.append(d["name"])

    env: dict[str, str] = {}
    if both:
        env["DOMAINS"] = ",".join(both)
    if only4:
        env["IP4_DOMAINS"] = ",".join(only4)
    if only6:
        env["IP6_DOMAINS"] = ",".join(only6)

    active = [d for d in domains if d.get("enabled", True) and (d["use_ip4"] or d["use_ip6"])]
    proxied = [d["name"] for d in active if d.get("proxied")]
    if not active or not proxied:
        env["PROXIED"] = "false"
    elif len(proxied) == len(active):
        env["PROXIED"] = "true"
    else:
        env["PROXIED"] = " || ".join(f"is({n})" for n in proxied)
    return env
