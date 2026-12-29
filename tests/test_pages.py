"""Every page renders, and says what needs saying."""

import re

import pytest

from app import icons, schema, store

PAGES = ["/", "/hostnames", "/hostnames?zone=example.com", "/hostnames/unmanaged", "/updater"]


@pytest.mark.parametrize("url", PAGES)
def test_pages_without_docker(owner, url):
    html = owner.html(url)
    assert 'id="settings-modal"' in html
    assert "Docker is out of reach" in html


@pytest.mark.parametrize("url", PAGES)
def test_pages_with_an_updater(running, url):
    html = running.html(url)
    assert "Docker is out of reach" not in html
    assert re.search(r'id="drift"[^>]* hidden>', html)


@pytest.mark.parametrize("url", PAGES)
def test_pages_ask_for_the_password(owner, app, url):
    response = app.test_client().get(url)
    assert response.status_code == 302 and "/login" in response.headers["Location"]


def test_every_static_file_a_page_links_is_there(owner, visitor):
    html = owner.html("/")
    links = set(re.findall(r'(?:href|src)="(/static/[^"]+)"', html))
    assert len(links) > 20
    for link in links:
        assert owner.get(link).status_code == 200, link


def test_every_option_has_a_control(owner):
    html = owner.html("/")
    for option in schema.OPTIONS:
        assert f'data-option="{option.key}"' in html, option.key


def test_option_text_is_short():
    for option in schema.OPTIONS:
        assert len(option.label) <= 60 and len(option.help) <= 60, option.key


def test_advanced_options_open_once_changed(owner):
    assert '<details class="more" open>' not in owner.html("/")
    store.set_config({"UPDATE_TIMEOUT": "45s"})
    assert owner.html("/").count('<details class="more" open>') == 1


def test_the_overview_alone_for_the_scripts(owner):
    html = owner.get("/?partial=1").get_json()["html"]
    assert "Sync history" in html and "<html" not in html


@pytest.mark.parametrize("url, section", [("/settings", "#settings"), ("/account", "#settings-account")])
def test_the_old_settings_pages_lead_to_the_window(owner, url, section):
    assert owner.get(url).headers["Location"] == "/" + section


def test_a_missing_page(owner):
    response = owner.get("/nothing-here")
    assert response.status_code == 404 and b"Back to the overview" in response.data


def test_pages_are_never_replayed_from_a_cache(owner):
    assert owner.get("/").headers["Cache-Control"] == "no-store"


def test_a_hostname_is_escaped(owner):
    store.add_domain("evil.example.com", zone_name="<script>alert(1)</script>")
    assert "<script>alert(1)" not in owner.html("/hostnames")


def test_icons_the_kit_needs():
    assert {"close", "menu", "back", "chevron-right", "chevron-down", "sun", "moon",
            "settings", "sign-out", "about"} <= set(icons.PATHS)
