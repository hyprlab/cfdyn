"""The first-run wizard, without scripts."""

from app import auth, ddns, store

ACCOUNT = {"username": "Jo", "password": "correct horse", "confirm": "correct horse"}


def test_the_whole_wizard(visitor, monkeypatch):
    applied = []
    monkeypatch.setattr(ddns, "apply_config", lambda pull=False: applied.append(pull))

    assert visitor.get("/").headers["Location"] == "/setup"
    # No step can be reached before there is an account.
    assert "Create your account" in visitor.html("/setup?step=review")
    assert visitor.form("/setup", **ACCOUNT).headers["Location"] == "/setup?step=token"
    assert auth.is_configured() and auth.username() == "jo"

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
    visitor.form("/setup", **{**ACCOUNT, "confirm": "correct house"})
    # flash() is read by the next page.
    page = visitor.html("/setup")
    assert "match" in page and 'value="Jo"' in page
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
                               data={"_csrf": browser.token("/login"), "username": "jo", "password": "correct horse"})
        assert response.headers["Location"] == lands


def test_a_username_that_is_refused(visitor):
    visitor.form("/setup", **{**ACCOUNT, "username": "two words"})
    assert "in the username" in visitor.html("/setup")
    assert not auth.is_configured()


def test_only_the_first_account_is_kept(visitor):
    assert auth.create_account("jo", "correct horse")
    assert not auth.create_account("eve", "another password")
    assert auth.username() == "jo"
