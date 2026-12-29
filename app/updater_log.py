"""Reads the updater's log into what happened: each check of the addresses,
with the records it looked at, and each start and stop.

For showing only. What cfdyn says about the records' state it measures itself
(monitor.py). A line this doesn't know is kept as it is, so an upstream change
of wording costs a neat row, never the information.
"""

from __future__ import annotations

import datetime as dt
import re

# Upstream puts an emoji, unless told not to, and an indent before a message.
_LEAD_RE = re.compile(r"^[^\w(*\"'%]+")
_DETECTED_RE = re.compile(r"^Detected (?:\d+ )?(IPv[46]) address(?:es)?(?: after filtering)?: (.+)$")
_BANNER_RE = re.compile(r"^Cloudflare DDNS( \(.*\))?$")
# After a check: "Checking the IP addresses in about 5m0s . . .", or "now".
_NEXT_RE = re.compile(r"^Checking the IP addresses (in|now)\b")
_STOP_RE = re.compile(r"^(Caught signal|Bye!)")
_PROBLEM_RE = re.compile(
    r"^(Failed|Could not|No valid|No detected|Invalid|Unexpected|Nothing (was|to)|Detected (IP )?address"
    r"|You need to|The file specified|DNS zone .* is \")|aborted by a timeout|timed out|is not a |is malformed|is invalid"
)
_PROBLEM_MARKS = "😞😡🤯😐😦⌛"

UNCHANGED = "Up to date"
# What upstream says of a record or a WAF list, and what to call it.
_OUTCOMES = tuple((re.compile(pattern), outcome) for pattern, outcome in (
    (r"^The (?P<type>A|AAAA) records for (?P<name>\S+) (?:are|were) already (?:up to date|deleted)", UNCHANGED),
    (r"^Updated an outdated (?P<type>A|AAAA) record for (?P<name>\S+)", "Updated"),
    (r"^Added a new (?P<type>A|AAAA) record for (?P<name>\S+)", "Created"),
    (r"^Deleted an outdated (?P<type>A|AAAA) record for (?P<name>\S+)", "Deleted an old record"),
    (r"^The list (?P<name>\S+) is already up to date", UNCHANGED),
    (r"^Created a new list (?P<name>\S+)", "Created"),
    (r"^Added (?P<item>\S+) to the list (?P<name>\S+)", "Added {item}"),
    (r"^Deleted (?P<item>\S+) from the list (?P<name>\S+)", "Deleted {item}"),
))

# Quiet logging has no blank line between checks, so a long silence is one.
GAP = 120.0


def _parse_line(line: str) -> tuple[float, str]:
    stamp, _, text = line.partition(" ")
    try:
        return dt.datetime.fromisoformat(stamp).timestamp(), text
    except ValueError:
        return 0.0, line


def _chunks(log: str) -> list[list[tuple[float, str]]]:
    """The log cut where a check, a start or a stop begins."""
    chunks: list[list[tuple[float, str]]] = [[]]
    ended = False
    for line in log.splitlines():
        ts, text = _parse_line(line)
        blank = not text.strip()
        last = chunks[-1][-1][0] if chunks[-1] else ts
        if blank or ended or ts - last > GAP or _BANNER_RE.match(_LEAD_RE.sub("", text)):
            chunks.append([])
        ended = False
        if not blank:
            chunks[-1].append((ts, text))
            ended = bool(_NEXT_RE.match(_LEAD_RE.sub("", text)))
    return [chunk for chunk in chunks if chunk]


def _record(message: str) -> dict | None:
    for pattern, outcome in _OUTCOMES:
        found = pattern.match(message)
        if found:
            parts = found.groupdict()
            return {"name": parts["name"], "type": parts.get("type") or "WAF list",
                    "outcome": outcome.format(**parts), "changed": outcome != UNCHANGED}
    return None


def _run(chunk: list[tuple[float, str]]) -> dict | None:
    run = {"ts": chunk[0][0], "kind": "check", "manual": False,
           "addresses": {}, "records": [], "problems": [], "other": []}
    kind = ""
    for _, text in chunk:
        message = _LEAD_RE.sub("", text).strip()
        detected = _DETECTED_RE.match(message)
        record = _record(message)
        if _BANNER_RE.match(message) or message == "Quiet mode enabled":
            kind = "start"
            run["other"].append(message)
        elif detected:
            run["addresses"][detected[1]] = detected[2]
        elif record:
            run["records"].append(record)
        elif text.lstrip()[:1] in _PROBLEM_MARKS or _PROBLEM_RE.search(message):
            run["problems"].append(message)
        elif _STOP_RE.match(message):
            kind = kind or "stop"
            run["other"].append(message)
        elif message and not _NEXT_RE.match(message):
            run["other"].append(message)
    if kind and not run["records"] and not run["addresses"]:
        run["kind"] = kind
    elif not any(run[key] for key in ("addresses", "records", "problems", "other")):
        return None
    return {**run, **_summary(run)}


def _summary(run: dict) -> dict:
    """A check in one line, and the tone it takes (macros.html's state())."""
    records, problems = run["records"], run["problems"]
    changed = list(dict.fromkeys(r["name"] for r in records if r["changed"]))
    names = list(dict.fromkeys(r["name"] for r in records))
    if run["kind"] == "start":
        # Problems alone are warnings about a setting; saying goodbye is giving up.
        if "Bye!" in run["other"]:
            return {"summary": "Updater couldn't start", "tone": "bad"}
        return {"summary": "Updater started", "tone": "warn" if problems else "idle"}
    if run["kind"] == "stop":
        return {"summary": "Updater stopped", "tone": "idle"}
    if problems and not records:
        return {"summary": "Sync failed", "tone": "bad"}
    if changed:
        what = changed[0] if len(changed) == 1 else f"{len(changed)} hostnames"
        if any(r["type"] == "WAF list" for r in records if r["changed"]) and len(changed) > 1:
            what = f"{len(changed)} records"
        summary = f"Updated {what}"
    elif len(names) == 1:
        summary = f"{names[0]} is up to date"
    elif names:
        summary = "Everything is up to date"
    else:
        summary = "Checked the address"
    if problems:
        what = f"{len(problems)} problem{'' if len(problems) == 1 else 's'}"
        return {"summary": f"{summary}, with {what}" if changed else f"Synced with {what}", "tone": "warn"}
    return {"summary": summary, "tone": "ok"}


def runs(log: str) -> list[dict]:
    """What the log tells, oldest first. Each line starts with Docker's
    timestamp."""
    return [run for run in map(_run, _chunks(log)) if run]


def manual_run(log: str) -> dict | None:
    """A sync asked for in the console: one check, or why there was none."""
    found = runs(log)
    run = next((r for r in found if r["kind"] == "check"), found[-1] if found else None)
    if run is None:
        return None
    if run["kind"] != "check":
        run.update(summary="Sync failed", tone="bad")
    run["other"] = [line for line in run["other"] if not _STOP_RE.match(line)]
    run["manual"] = True
    return run


def _shown_name(name: str) -> str:
    """The name as upstream writes it: an international one in its own letters."""
    try:
        return name.encode("ascii").decode("idna")
    except UnicodeError:
        return name


def for_hostname(found: list[dict], name: str) -> list[dict]:
    """What each check did with one hostname, for those it was part of."""
    name = _shown_name(name)
    # Not a longer name that ends or begins with this one.
    named = re.compile(rf"(?<![\w.*-]){re.escape(name)}(?![\w-]|\.\w)")
    activity = []
    for run in found:
        if run["kind"] != "check":
            continue
        records = [r for r in run["records"] if r["name"] == name]
        problems = [line for line in run["problems"] if named.search(line)]
        if not run["records"] and not run["manual"]:
            problems = run["problems"]  # it got to no hostname at all
        if records or problems:
            activity.append({"ts": run["ts"], "manual": run["manual"], "problems": problems,
                             **_activity(records, problems, run["addresses"])})
    return activity


def _activity(records: list[dict], problems: list[str], addresses: dict[str, str]) -> dict:
    changes = []
    for record in records:
        if record["changed"]:
            address = addresses.get("IPv6" if record["type"] == "AAAA" else "IPv4", "")
            to = f" to {address}" if address and record["outcome"] == "Updated" else ""
            changes.append(f"{record['type']}: {record['outcome'].lower()}{to}")
    outcomes = {r["outcome"] for r in records if r["changed"]}
    if problems:
        summary, tone = ("Partly synced", "warn") if records else ("Sync failed", "bad")
    elif changes:
        summary, tone = (outcomes.pop() if len(outcomes) == 1 else "Changed"), "ok"
    else:
        summary, tone = UNCHANGED, "ok"
    return {"summary": summary, "tone": tone, "changes": changes}
