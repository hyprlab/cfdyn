"""Every test gets a console of its own: a temporary database, and neither
Docker nor Cloudflare within reach. A test that needs either fakes it."""

import re

import pytest

from app import cloudflare, ddns, monitor, store

USERNAME = "jo"
PASSWORD = "correct horse"
ZONES = [{"id": "z1", "name": "example.com", "status": "active"}]
RECORDS = [
    {"name": "home.example.com", "type": "A", "content": "203.0.113.7", "proxied": False},
    {"name": "www.example.com", "type": "A", "content": "198.51.100.4", "proxied": True},
    {"name": "www.example.com", "type": "AAAA", "content": "2001:db8::4", "proxied": True},
]


LOG = """2026-12-29T10:20:47.000000000Z 🌐 Detected IPv4 address: 203.0.113.7
2026-12-29T10:20:48.000000000Z 🤷 The A records for home.example.com are already up to date
2026-12-29T10:20:48.100000000Z ⏰ Checking the IP addresses in about 5m0s . . .
"""


class Container:
    """A running updater, as far as status() and config_drift() look."""

    def __init__(self):
        env = [f"{key}={value}" for key, value in ddns.build_environment().items()]
        self.image = None
        self.attrs = {"Config": {"Env": env}, "State": {"Status": "running", "Running": True}}

    def logs(self, **_):
        return LOG.encode()


def no_docker():
    raise ddns.DockerUnavailable("Can't reach the Docker socket.")


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "cfdyn.db"))
    monkeypatch.setattr(store, "KEY_PATH", str(tmp_path / "secret.key"))
    # The connection and the key belong to the database of the last test.
    store._local.__dict__.clear()
    monkeypatch.setattr(ddns, "SECRETS_DIR", str(tmp_path / "secrets"))
    monkeypatch.setattr(ddns, "client", no_docker)
    monkeypatch.setattr(monitor.monitor, "start", lambda: None)
    monkeypatch.setattr(cloudflare, "list_zones", lambda token: ZONES)
    monkeypatch.setattr(cloudflare, "list_records", lambda token, zone: RECORDS)
    monkeypatch.setattr(cloudflare, "verify_token", lambda token: {})
    monkeypatch.setattr(cloudflare, "detect_both", lambda timeout=6: ("203.0.113.7", ""))
    cloudflare.zone_cache.invalidate()
    cloudflare.record_cache.invalidate()
    from app import auth, create_app

    auth._attempts.clear()
    app = create_app()
    app.testing = True
    yield app
    store._local.conn.close()
    store._local.__dict__.clear()


class Browser:
    """A client that sends the page's CSRF token, as the scripts do."""

    def __init__(self, client):
        self.client = client

    def token(self, page):
        html = self.client.get(page).get_data(as_text=True)
        return re.search(r'name="csrf" content="([^"]+)"', html).group(1)

    def get(self, url, **kwargs):
        return self.client.get(url, **kwargs)

    def html(self, url):
        response = self.client.get(url)
        assert response.status_code == 200, response.status
        return response.get_data(as_text=True)

    def form(self, url, **fields):
        return self.client.post(url, data={"_csrf": self.token(url), **fields})

    def post(self, url, body=None, page="/"):
        return self.client.post(url, json=body or {}, headers={"X-CSRF": self.token(page)})


@pytest.fixture()
def visitor(app):
    return Browser(app.test_client())


@pytest.fixture()
def owner(app, visitor):
    """Signed in to a console that has been set up, with one hostname."""
    from app import auth

    auth.create_account(USERNAME, PASSWORD)
    store.set_token("a-cloudflare-token")
    store.set_setting("setup_complete", True)
    store.add_domain("home.example.com", zone_name="example.com", zone_id="z1", use_ip6=False)
    assert visitor.form("/login", username=USERNAME, password=PASSWORD).status_code == 302
    return visitor


@pytest.fixture()
def running(owner, monkeypatch):
    """The owner, with an updater running the settings as they are now."""
    container = Container()
    monkeypatch.setattr(ddns, "find_container", lambda: container)
    monkeypatch.setattr(ddns, "_own_container", lambda: None)
    return owner
