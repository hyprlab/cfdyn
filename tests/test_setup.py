"""The first-run wizard, without scripts."""

from app import auth, ddns, store


def test_the_whole_wizard(visitor, monkeypatch):
    applied = []
    monkeypatch.setattr(ddns, "apply_config", lambda pull=False: applied.append(pull))

    assert visitor.get("/").headers["Location"] == "/setup"
    # No step can be reached before there is a password.
    assert "Choose a password" in visitor.html("/setup?step=review")
    first = {"password": "correct horse", "confirm": "correct horse"}
    assert visitor.form("/setup", **first).headers["Location"] == "/setup?step=token"
    assert auth.is_configured()

    assert visitor.form("/setup?step=token", token="a-token").headers["Location"] == "/setup?step=hostnames"
    page = visitor.html("/setup?step=hostnames")
    assert "home.example.com" in page and "It can edit 1 zone." in page
    visitor.form("/setup?step=hostnames", hostname="home.example.com", extra_hostnames="vpn.example.com",
                 families="ip4", proxied="home.example.com")

    bad = visitor.form("/setup?step=schedule", UPDATE_CRON="often", TTL="1", IP6_PROVIDER="none")
    assert bad.headers["Location"] == "/setup?step=schedule"
    visitor.form("/setup?step=schedule", UPDATE_CRON="@every 10m", TTL="1", IP6_PROVIDER="none")

    assert "vpn.example.com" in visitor.html("/setup?step=review")
    assert visitor.form("/setup?step=review").headers["Location"] == "/"
    assert applied == [True]
    assert store.get_config()["UPDATE_CRON"] == "@every 10m"
    saved = {d["name"]: d["proxied"] for d in store.list_domains()}
    assert saved == {"home.example.com": True, "vpn.example.com": False}


def test_passwords_that_differ(visitor):
    visitor.form("/setup", password="correct horse", confirm="correct house")
    # flash() is read by the next page.
    assert "match" in visitor.html("/setup")
    assert not auth.is_configured()


def test_an_abandoned_wizard_needs_the_password(owner, app):
    store.set_setting("setup_complete", False)
    response = app.test_client().get("/setup?step=token")
    assert response.headers["Location"] == "/login"


def test_sign_in_goes_only_to_this_site(owner, app):
    for target, lands in (("/updater", "/updater"), ("//evil.example", "/"), ("https://evil.example", "/")):
        client = app.test_client()
        from conftest import Browser
        browser = Browser(client)
        response = client.post("/login", query_string={"next": target},
                               data={"_csrf": browser.token("/login"), "password": "correct horse"})
        assert response.headers["Location"] == lands
