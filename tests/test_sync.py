"""Syncing on request, and what the updater's log is read as."""

import pytest

from app import ddns, store, updater_log

START = """2026-12-29T09:00:00.000000000Z 🌟 Cloudflare DDNS (v1.18.0)
2026-12-29T09:00:00.100000000Z 📖 Reading settings . . .
2026-12-29T09:00:00.200000000Z    🔸 Using default TTL=1
"""
CHECK = """2026-12-29T09:00:01.000000000Z 
2026-12-29T09:00:01.100000000Z 🌐 Detected IPv4 address: 203.0.113.7
2026-12-29T09:00:01.500000000Z 📡 Updated an outdated A record for home.example.com (ID: abc)
2026-12-29T09:00:02.000000000Z 🤷 The A records for *.example.com are already up to date (cached)
"""
NEXT = "2026-12-29T09:00:02.100000000Z ⏰ Checking the IP addresses in about 5m0s . . .\n"
STOP = """2026-12-29T09:03:00.000000000Z 🚨 Caught signal: terminated
2026-12-29T09:03:00.100000000Z 👋 Bye!
"""
FAILED = """2026-12-29T09:05:01.000000000Z 
2026-12-29T09:05:01.100000000Z 🌐 Detected IPv4 address: 203.0.113.7
2026-12-29T09:05:01.500000000Z 😞 Failed to find the zone for home.example.com; will try again
"""
BYE = "2026-12-29T09:05:02.000000000Z 👋 Bye!\n"


# ---- the log ----------------------------------------------------------------

def test_a_log_is_read_as_what_happened():
    start, check, stop, failed = updater_log.runs(START + CHECK + NEXT + STOP + FAILED)
    assert [r["kind"] for r in (start, check, stop, failed)] == ["start", "check", "stop", "check"]
    assert check["summary"] == "Updated home.example.com" and check["tone"] == "ok"
    assert check["addresses"] == {"IPv4": "203.0.113.7"} and check["other"] == []
    assert [(r["name"], r["outcome"], r["changed"]) for r in check["records"]] == [
        ("home.example.com", "Updated", True), ("*.example.com", "Up to date", False)]
    assert failed["summary"] == "Sync failed" and failed["tone"] == "bad"
    assert failed["problems"] == ["Failed to find the zone for home.example.com; will try again"]


def test_a_log_without_emoji_reads_the_same():
    plain = "".join(c for c in START + CHECK + NEXT + STOP if ord(c) < 0x2000)
    assert updater_log.runs(plain) == updater_log.runs(START + CHECK + NEXT + STOP)


@pytest.mark.parametrize("line, outcome, changed", [
    ("🐣 Added a new AAAA record for a.example.com (ID: x)", "Created", True),
    ("💀 Deleted an outdated A record for a.example.com (ID: x)", "Deleted an old record", True),
    ("🤷 The list me/home is already up to date", "Up to date", False),
    ("🐣 Added 203.0.113.7 to the list me/home", "Added 203.0.113.7", True),
])
def test_what_upstream_says_of_a_record(line, outcome, changed):
    record = updater_log.runs(f"2026-12-29T09:00:01.000000000Z {line}\n")[0]["records"][0]
    assert (record["outcome"], record["changed"]) == (outcome, changed)


@pytest.mark.parametrize("first, summary", [
    ("🤷 The A records for a.example.com are already up to date", "Synced with 1 problem"),
    ("📡 Updated an outdated A record for a.example.com (ID: x)", "Updated a.example.com, with 1 problem"),
])
def test_a_check_that_half_worked(first, summary):
    stamp = "2026-12-29T09:00:01.000000000Z "
    run = updater_log.runs(f"{stamp}{first}\n{stamp}😞 No valid IPv6 addresses were detected\n")[0]
    assert (run["summary"], run["tone"]) == (summary, "warn")


def test_a_line_that_is_not_known_is_kept():
    run = updater_log.runs("2026-12-29T09:00:01.000000000Z 🔀 Something new\nno timestamp\n")
    assert [line for r in run for line in r["other"]] == ["Something new", "no timestamp"]


def test_a_start_with_bad_settings():
    bad = START + "2026-12-29T09:00:00.300000000Z 😡 TTL (\"x\") is not a number: y\n" + BYE.replace("09:05", "09:00")
    assert updater_log.runs(bad)[0]["summary"] == "Updater couldn't start"
    warned = START + "2026-12-29T09:00:00.300000000Z 😦 IP6_PROVIDER is ignored\n"
    assert updater_log.runs(warned)[0]["summary"] == "Updater started"


def test_what_was_done_with_one_hostname():
    runs = updater_log.runs(START + CHECK + NEXT + STOP + FAILED)
    changed, failed = updater_log.for_hostname(runs, "home.example.com")
    assert (changed["summary"], changed["changes"]) == ("Updated", ["A: updated to 203.0.113.7"])
    assert (failed["summary"], len(failed["problems"])) == ("Sync failed", 1)
    # The second check reached no hostname, so it failed for this one too.
    assert [a["summary"] for a in updater_log.for_hostname(runs, "*.example.com")] == ["Up to date", "Sync failed"]


def test_a_problem_belongs_to_the_hostname_it_names():
    stamp = "2026-12-29T09:00:01.000000000Z "
    runs = updater_log.runs(f"{stamp}🤷 The A records for a.example.org are already up to date\n"
                            f"{stamp}😞 Failed to retrieve A records for vpn.example.com: timeout\n")
    assert [a["summary"] for a in updater_log.for_hostname(runs, "vpn.example.com")] == ["Sync failed"]
    for other in ("example.com", "vpn.example", "*.example.com"):
        assert updater_log.for_hostname(runs, other) == []


def test_an_international_hostname_is_found():
    runs = updater_log.runs("2026-12-29T09:00:01.000000000Z 🤷 The A records for bücher.example.com are already up to date\n")
    assert len(updater_log.for_hostname(runs, "xn--bcher-kva.example.com")) == 1


# ---- one check in a container of its own --------------------------------------

def test_the_environment_of_one_check(owner):
    store.set_config({"UPDATE_ON_START": False, "DELETE_ON_STOP": True, "QUIET": True, "TTL": 300,
                      "HEALTHCHECKS": "https://hc-ping.com/x", "WAF_LISTS": "me/home"})
    store.add_domain("www.example.com", proxied=True)
    home = next({**d, "enabled": False} for d in store.list_domains() if d["name"] == "home.example.com")
    env = ddns.once_environment([home], waf_lists=False)
    assert env == {"UPDATE_CRON": "@once", "TTL": "300", "TZ": "UTC", "IP4_DOMAINS": "home.example.com",
                   "PROXIED": "false", "CLOUDFLARE_API_TOKEN_FILE": ddns.TOKEN_PATH_IN_DDNS}
    assert ddns.once_environment([home], waf_lists=True)["WAF_LISTS"] == "me/home"


class Docker:
    """Enough of a Docker client to run one container and remove it."""

    def __init__(self, log="", exit_code=0):
        self.containers = self.images = self
        self.log, self.exit_code, self.spec, self.removed = log, exit_code, None, 0

    def get(self, name):
        """The image is there; the updater isn't; the sync's container is
        from its creation to its removal."""
        if name == ddns.image_ref() or (name.endswith("-sync") and self.spec and not self.removed):
            return self
        raise ddns.NotFound("no such container")

    def create(self, **spec):
        self.spec = spec
        return self

    def start(self): pass
    def put_archive(self, *_): pass
    def wait(self, timeout): return {"StatusCode": self.exit_code}
    def logs(self, timestamps): return self.log.encode()
    def remove(self, force): self.removed += 1


@pytest.fixture()
def docker(monkeypatch):
    fake = Docker(START + CHECK + BYE)
    monkeypatch.setattr(ddns, "client", lambda: fake)
    monkeypatch.setattr(ddns, "_own_container", lambda: None)
    return fake


def test_the_container_of_one_check(owner, docker):
    ddns.run_once(store.list_domains(), waf_lists=False)
    assert docker.spec["name"] == ddns.CONTAINER_NAME + "-sync" and docker.removed == 1
    assert "restart_policy" not in docker.spec and docker.spec["read_only"] is True


def test_the_container_goes_when_it_takes_too_long(owner, docker, monkeypatch):
    def wait(timeout):
        raise ddns.requests.ReadTimeout()
    monkeypatch.setattr(docker, "wait", wait)
    with pytest.raises(RuntimeError, match="took longer than 70 seconds"):
        ddns.run_once(store.list_domains(), waf_lists=False)
    assert docker.removed == 1


# ---- asking for it ------------------------------------------------------------

def test_syncing_one_hostname(owner, docker):
    host = store.list_domains()[0]["id"]
    data = owner.post(f"/hostnames/{host}/sync").get_json()
    assert data["message"] == "Updated home.example.com"
    assert "is-current" in data["live"] and "203.0.113.7" in data["live"]
    assert docker.spec["environment"]["IP4_DOMAINS"] == "home.example.com"
    assert store.recent_events(1)[0]["message"] == "Synced on request: Updated home.example.com."


def test_syncing_everything_leaves_paused_ones_out(owner, docker):
    store.add_domain("www.example.com")
    paused = next(d for d in store.list_domains() if d["name"] == "www.example.com")
    store.update_domain(paused["id"], enabled=False)
    assert owner.post("/sync").get_json() == {"message": "Updated home.example.com"}
    assert paused["name"] not in str(docker.spec["environment"])
    assert store.latest_sample()["ip4"] == "203.0.113.7"


def test_a_sync_that_fails_says_why(owner, docker):
    docker.log, docker.exit_code = START + FAILED + BYE, 1
    response = owner.post("/sync")
    assert response.status_code == 502
    assert "Failed to find the zone for home.example.com" in response.get_json()["error"]


def test_a_sync_that_cannot_be(owner):
    assert owner.post("/hostnames/999/sync").status_code == 404
    assert "Docker" in owner.post("/sync").get_json()["error"]
    store.delete_domain(store.list_domains()[0]["id"])
    assert owner.post("/sync").status_code == 400


# ---- the updater's page ---------------------------------------------------------

def test_the_list_of_syncs(running):
    store.add_sync(CHECK.replace("T09:", "T11:"))
    html = running.html("/updater")
    assert html.index("Updated home.example.com") < html.index("home.example.com is up to date")
    assert html.count("data-run=") == 2 and html.count(">Manual<") == 1
    assert '<details class="more" id="full-log">' in html
    assert running.get("/updater/syncs?limit=1").get_json()["html"].count("data-run=") == 1
    assert "Updated an outdated" in running.get("/api/logs").get_json()["logs"].splitlines()[-2]


@pytest.mark.parametrize("url", ["/", "/hostnames", "/hostnames/unmanaged", "/updater"])
def test_sync_is_on_every_page(running, url):
    html = running.html(url)
    assert html.count("data-sync-all") == 1 and 'title="Read Cloudflare again"' in html


def test_the_activity_in_the_panel(running):
    store.add_sync(CHECK.replace("T09:", "T11:"))
    host = store.list_domains()[0]["id"]
    html = running.get(f"/hostnames/{host}/syncs").get_json()["html"]
    assert html.index("A: updated to 203.0.113.7") < html.index("Up to date") and ">Manual<" in html
    assert "Show older" in running.get(f"/hostnames/{host}/syncs?limit=1").get_json()["html"]
    assert running.get("/hostnames/999/syncs").status_code == 404
