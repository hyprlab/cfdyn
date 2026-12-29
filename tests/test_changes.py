"""What the scripts send: hostnames, settings and the updater."""

import pytest

from app import ddns, store


def domains():
    return {d["name"]: d for d in store.list_domains()}


# ---- the CSRF token and signing in ----------------------------------------

@pytest.mark.parametrize("url, plain", [
    ("/hostnames", 302), ("/settings", 302), ("/settings/token", 302), ("/updater/stop", 302), ("/api/sample", 400),
])
def test_a_change_without_the_token_is_refused(owner, url, plain):
    assert owner.client.post(url, json={}, headers={"X-CSRF": "wrong"}).status_code == 400
    assert owner.client.post(url, json={}).status_code == plain
    assert list(domains()) == ["home.example.com"]


def test_an_expired_sign_in_form_comes_back(owner, app):
    client = app.test_client()
    response = client.post("/login?next=/updater", data={"password": "x"})
    assert response.headers["Location"] == "/login?next=/updater"
    assert b"This page had expired" in client.get("/login").data


def test_signed_out_calls_get_json(owner, app):
    response = app.test_client().get("/?partial=1", headers={"X-CSRF": ""})
    assert response.status_code == 401 and response.get_json()["error"]


def test_signing_out(owner):
    owner.client.post("/logout", data={"_csrf": owner.token("/")})
    assert owner.get("/").status_code == 302


# ---- hostnames ------------------------------------------------------------

def test_add_a_hostname(owner):
    body = {"name": "VPN.example.com", "families": "ip4", "proxied": True}
    assert owner.post("/hostnames", body).get_json() == {"name": "vpn.example.com"}
    added = domains()["vpn.example.com"]
    assert (added["use_ip4"], added["use_ip6"], added["proxied"], added["zone_id"]) == (True, False, True, "z1")


@pytest.mark.parametrize("name", ["", "not a name", "home.example.net", "home.example.com"])
def test_a_hostname_that_is_refused(owner, name):
    response = owner.post("/hostnames", {"name": name})
    assert response.status_code == 400 and response.get_json()["error"]
    assert len(domains()) == 1


def test_pausing_changes_nothing_else(running):
    before = domains()["home.example.com"]
    response = running.post(f"/hostnames/{before['id']}", {"enabled": False})
    assert response.get_json() == {"apply": True}
    assert domains()["home.example.com"] == {**before, "enabled": False}


def test_removing_and_undoing(owner):
    before = domains()["home.example.com"]
    store.update_domain(before["id"], enabled=False, proxied=True)
    before = domains()["home.example.com"]
    removed = owner.post(f"/hostnames/{before['id']}/delete").get_json()["removed"]
    assert domains() == {}
    owner.post("/hostnames/restore", removed)
    after = domains()["home.example.com"]
    ignore = {"id": 0, "added_at": 0}
    assert {**after, **ignore} == {**before, **ignore}


def test_a_hostname_that_is_gone(owner):
    assert owner.post("/hostnames/999", {"enabled": True}).status_code == 404
    assert owner.post("/hostnames/999/delete").status_code == 404


def test_taking_on_records_as_they_are(owner):
    page = owner.html("/hostnames/unmanaged")
    assert 'value="www.example.com"' in page and 'value="home.example.com"' not in page
    response = owner.post("/hostnames/import", {"names": ["www.example.com", "made.up"], "families": "match"})
    assert response.get_json() == {"added": 1}
    taken = domains()["www.example.com"]
    assert taken["use_ip4"] and taken["use_ip6"] and taken["proxied"]


def test_taking_on_one_family(owner):
    owner.html("/hostnames/unmanaged")
    owner.post("/hostnames/import", {"names": ["www.example.com"], "families": "ip6"})
    taken = domains()["www.example.com"]
    assert taken["use_ip6"] and not taken["use_ip4"]


def test_reading_cloudflare_again(owner):
    assert owner.post("/hostnames/refresh").get_json() == {"zones": 1, "unmanaged": 1}


# ---- settings -------------------------------------------------------------

def test_saving_one_option_leaves_the_rest(running):
    store.set_config({"TTL": 300})
    response = running.post("/settings", {"UPDATE_CRON": " @every 10m "}).get_json()
    assert response == {"values": {"UPDATE_CRON": "@every 10m"}, "apply": True}
    config = store.get_config()
    assert config["UPDATE_CRON"] == "@every 10m" and config["TTL"] == 300


def test_an_emptied_number_goes_back_to_its_default(owner):
    assert owner.post("/settings", {"TTL": ""}).get_json()["values"] == {"TTL": 1}


@pytest.mark.parametrize("body", [
    {}, {"TTL": 0}, {"UPDATE_CRON": "often"}, {"IP4_PROVIDER": ""}, {"theme": "pink"},
    {"ddns_network_mode": "none"}, {"password_hash": "x"}, {"TTL": 5, "UPDATE_CRON": "often"},
])
def test_a_setting_that_is_refused(owner, body):
    response = owner.post("/settings", body)
    assert response.status_code == 400 and response.get_json()["error"]
    assert store.get_config()["TTL"] == 1


def test_the_consoles_own_settings_need_no_applying(running):
    assert running.post("/settings", {"theme": "dark"}).get_json() == {"values": {}}
    assert 'data-theme-pref="dark"' in running.html("/")
    running.post("/settings", {"auto_update_check": False})
    assert store.get_setting("auto_update_check") is False


def test_a_new_network_mode_needs_applying(running):
    assert running.post("/settings", {"ddns_network_mode": "bridge"}).get_json()["apply"] is True


def test_changing_the_password(owner):
    wrong = owner.post("/settings/password", {"current": "nope", "new": "long enough now"})
    assert wrong.status_code == 400
    short = owner.post("/settings/password", {"current": "correct horse", "new": "short"})
    assert "10 characters" in short.get_json()["error"]
    assert owner.post("/settings/password", {"current": "correct horse", "new": "long enough now"}).status_code == 200


def test_replacing_the_token(owner):
    assert owner.post("/settings/token", {"token": " new-token-9999 "}).get_json()["hint"].endswith("9999")
    assert store.get_token() == "new-token-9999"


def test_the_generated_configuration(running):
    assert "DOMAINS" in running.get("/settings/configuration").get_json()["compose"]


def test_the_generated_configuration_without_docker(owner, monkeypatch):
    monkeypatch.setenv("HOSTNAME", "somewhere")
    assert owner.get("/settings/configuration").status_code == 503


# ---- the updater ----------------------------------------------------------

def test_updater_actions(running, monkeypatch):
    done = []
    monkeypatch.setattr(ddns, "restart", lambda: done.append("restart"))
    assert running.post("/updater/restart").get_json() == {"message": "Updater restarted"}
    assert done == ["restart"]
    assert running.post("/updater/explode").status_code == 404


def test_an_updater_failure_is_told(owner):
    response = owner.post("/updater/restart")
    assert response.status_code == 502 and "Docker" in response.get_json()["error"]


def test_the_log(running, owner):
    assert running.get("/api/logs").get_json() == {"logs": "Checking the IP addresses\n"}


def test_checking_the_address_now(running):
    assert running.post("/api/sample").get_json()["ip4"] == "203.0.113.7"
