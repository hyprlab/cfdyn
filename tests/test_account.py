"""Signing in with a username, and Settings > Account."""

import pytest
from conftest import PASSWORD, USERNAME, Browser

from app import auth, store
from app.avatars import MAX_BYTES, jpeg_size


def jpeg(width=256, height=256, pad=0):
    """The start of a JPEG: as much as is read of one."""
    comment = b"\xff\xfe\x00\x04hi"
    frame = b"\xff\xc0\x00\x0b\x08" + height.to_bytes(2) + width.to_bytes(2) + b"\x01\x01\x11\x00"
    return b"\xff\xd8" + comment + frame + b"\x00" * pad


def sign_in(app, username, password=PASSWORD):
    browser = Browser(app.test_client())
    return browser, browser.form("/login", username=username, password=password)


# ---- signing in -----------------------------------------------------------

@pytest.mark.parametrize("username, password", [("", PASSWORD), ("eve", PASSWORD), (USERNAME, "wrong horse")])
def test_both_have_to_be_right(owner, app, username, password):
    browser, response = sign_in(app, username, password)
    assert response.status_code == 200 and b"That username or password is wrong." in response.data
    assert browser.get("/").status_code == 302


def test_a_username_in_any_case(owner, app):
    assert sign_in(app, " JO ")[1].status_code == 302


def test_the_lockout_counts_wrong_usernames(owner, app):
    for _ in range(auth.MAX_ATTEMPTS):
        sign_in(app, "eve")
    assert b"Too many attempts" in sign_in(app, USERNAME)[1].data


def test_an_install_from_before_usernames(owner, app):
    store.connect().execute("DELETE FROM settings WHERE key = 'username'")
    store.connect().commit()
    assert b"Choose one to sign in with" in app.test_client().get("/login").data
    # Only the password's owner can choose it.
    sign_in(app, "eve", "wrong horse")
    assert auth.username() == ""
    assert b"in the username" in sign_in(app, "two words")[1].data
    assert sign_in(app, "Sam")[1].status_code == 302
    assert auth.username() == "sam"
    assert b"Choose one" not in app.test_client().get("/login").data
    assert sign_in(app, "eve")[1].status_code == 200


def test_a_session_from_before_usernames(owner, app):
    client = app.test_client()
    with client.session_transaction() as session:
        session["authenticated"] = True
    assert client.get("/").status_code == 302


# ---- Settings > Account ---------------------------------------------------

def test_the_account_card(owner):
    html = owner.html("/")
    assert '<span class="avatar" id="user-avatar">J</span>' in html
    owner.post("/account", {"name": " Sam Doe "})
    html = owner.html("/")
    assert '<span class="user-name" id="user-name">Sam Doe</span>' in html
    assert '<span class="avatar" id="user-avatar">S</span>' in html


def test_changing_the_username(owner, app):
    assert owner.post("/account", {"username": "Sam"}).get_json() == {
        "display_name": "sam", "name": "", "username": "sam"}
    assert owner.get("/").status_code == 200
    assert sign_in(app, USERNAME)[1].status_code == 200
    assert sign_in(app, "sam")[1].status_code == 302


@pytest.mark.parametrize("body", [{}, {"username": ""}, {"username": "two words"}, {"password_hash": "x"}])
def test_an_account_change_that_is_refused(owner, body):
    assert owner.post("/account", body).status_code == 400
    assert auth.username() == USERNAME


def test_changing_the_password(owner, app):
    other, _ = sign_in(app, USERNAME)
    wrong = owner.post("/account/password", {"current": "nope", "new": "long enough now"})
    assert wrong.status_code == 400
    short = owner.post("/account/password", {"current": PASSWORD, "new": "short"})
    assert "10 characters" in short.get_json()["error"]
    assert other.get("/").status_code == 200
    assert owner.post("/account/password", {"current": PASSWORD, "new": "long enough now"}).status_code == 200
    # This session goes on, and every other one ends.
    assert owner.get("/").status_code == 200
    assert other.get("/").status_code == 302


# ---- the picture ----------------------------------------------------------

def send(owner, data):
    return owner.client.post("/account/avatar", data=data, content_type="image/jpeg",
                             headers={"X-CSRF": owner.token("/")})


def test_a_picture(owner, app):
    assert owner.get("/account/avatar").status_code == 404
    url = send(owner, jpeg()).get_json()["url"]
    assert f'<img src="{url}" alt="">' in owner.html("/")
    picture = owner.get(url)
    assert picture.data == jpeg() and picture.mimetype == "image/jpeg"
    assert app.test_client().get(url).status_code == 302
    owner.post("/account/avatar/delete")
    assert owner.get("/account/avatar").status_code == 404
    assert "/account/avatar?" not in owner.html("/")


@pytest.mark.parametrize("data, status", [
    (b"", 400), (b"<svg onload=alert(1)>", 400), (jpeg(width=4000), 400), (jpeg(pad=MAX_BYTES), 413),
])
def test_a_picture_that_is_refused(owner, data, status):
    response = send(owner, data)
    assert response.status_code == status and response.get_json()["error"]


def test_a_jpeg_padded_to_hide_its_size():
    assert jpeg_size(jpeg(300, 200)) == (300, 200)
    assert jpeg_size(b"\xff\xd8\xff" + jpeg()[2:]) is None
