"""Pages open without waiting for Cloudflare, and are filled in afterwards."""

import time

import pytest

from app import cloudflare, monitor, store
from tests.conftest import RECORDS

PAGES = ["/", "/hostnames", "/hostnames/unmanaged", "/updater"]


@pytest.fixture()
def out_of_reach(monkeypatch):
    def refuse(*_):
        raise cloudflare.CloudflareError("Cloudflare didn't answer in time.")
    monkeypatch.setattr(cloudflare, "list_zones", refuse)
    monkeypatch.setattr(cloudflare, "list_records", refuse)


@pytest.mark.parametrize("url", PAGES)
def test_no_page_asks_cloudflare(owner, monkeypatch, url):
    asked = []
    monkeypatch.setattr(cloudflare, "_request", lambda *a, **k: asked.append(a))
    monkeypatch.setattr(cloudflare, "list_zones", lambda *a: asked.append(a))
    monkeypatch.setattr(cloudflare, "list_records", lambda *a: asked.append(a))
    owner.html(url)
    assert asked == []


def test_the_list_before_and_after_reading(owner):
    before = owner.html("/hostnames")
    assert "data-reading" in before and "Not read yet" in before and "Not created yet" not in before
    assert 'class="hosts is-reading"' in before
    data = owner.get("/hostnames/live").get_json()
    host = str(store.list_domains()[0]["id"])
    assert "203.0.113.7" in data["hosts"][host] and data["errors"] == []
    after = owner.html("/hostnames")
    assert "data-reading" not in after and "Records read just now" in after and "203.0.113.7" in after


def test_old_values_are_shown_while_they_are_read_again(owner, monkeypatch):
    owner.get("/hostnames/live")
    later = time.time() + cloudflare.record_cache.ttl + 5
    monkeypatch.setattr(cloudflare.time, "time", lambda: later)
    html = owner.html("/hostnames")
    assert "data-reading" in html and "203.0.113.7" in html


def test_records_not_managed_before_and_after_reading(owner):
    before = owner.html("/hostnames/unmanaged")
    assert "data-reading" in before and "inert" in before and "Nothing left to manage" not in before
    data = owner.get("/hostnames/unmanaged/list").get_json()
    assert 'value="www.example.com"' in data["html"] and data["unmanaged"] == 1
    after = owner.html("/hostnames/unmanaged")
    assert "data-reading" not in after and 'value="www.example.com"' in after


def test_a_reading_that_fails_says_so_and_keeps_what_is_known(owner, out_of_reach):
    cloudflare.record_cache._by_zone["z1"] = (1.0, RECORDS)
    data = owner.get("/hostnames/live").get_json()
    assert data["errors"] == ["Couldn't read example.com: Cloudflare didn't answer in time."]
    assert "203.0.113.7" in "".join(data["hosts"].values())
    assert owner.get("/hostnames/unmanaged/list").get_json()["errors"]


def test_without_a_token_nothing_is_read(owner):
    store.clear_token()
    assert "data-reading" not in owner.html("/hostnames") + owner.html("/hostnames/unmanaged")
    assert owner.get("/hostnames/unmanaged/list").get_json()["errors"] == []


def test_zones_are_read_side_by_side(monkeypatch):
    def slow(token, zone_id):
        time.sleep(.2)
        if zone_id == "z3":
            raise cloudflare.CloudflareError("no")
        return []
    monkeypatch.setattr(cloudflare, "list_records", slow)
    cache, start = cloudflare.RecordCache(), time.time()
    assert cache.read("token", [f"z{n}" for n in range(6)]) == {"z3": "no"}
    assert time.time() - start < .8


def test_the_monitor_leaves_what_it_reads_at_hand(owner):
    assert monitor.monitor._refresh_records(store.list_domains())
    assert cloudflare.record_cache.fresh("z1")
    assert "data-reading" not in owner.html("/hostnames")
