import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import PASSWORD, USER, register


def login(c, username=USER, password=PASSWORD, **kw):
    return c.post("/api/login", json={"username": username, "password": password}, **kw)


# ---------- first run ----------
@pytest.mark.parametrize("path", ["/", "/login", "/upload", "/settings", "/games", "/no/such/page"])
def test_every_page_leads_to_setup_until_there_is_an_admin(site, path):
    r = site.client().get(path)
    assert (r.status_code, r.headers["location"]) == (303, "/setup")


def test_setup_page_and_health_answer_before_setup(site):
    c = site.client()
    assert c.get("/setup").status_code == 200
    assert c.get("/healthz").json() == {"ok": True}
    assert c.get("/api/me").json()["setup"] is True
    assert login(c).status_code == 409


def test_setup_works_once_and_then_stays_closed(site):
    c = site.client()
    r = register(c)
    assert r.status_code == 201
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "secure" in cookie
    assert c.get("/api/me").json()["username"] == USER
    for again in (c, site.client()):
        assert register(again, username="second").status_code == 403
        assert again.get("/setup").headers["location"] == "/"
    site.restart()
    assert register(site.client(), username="third").status_code == 403
    assert site.auth.account()["username"] == USER


def test_racing_setups_create_one_admin(site):
    c = site.client()
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda i: register(c, username=f"racer{i}").status_code, range(6)))
    assert sorted(codes) == [201] + [403] * 5


def test_database_refuses_a_second_admin(owner, site):
    with pytest.raises(sqlite3.IntegrityError), site.auth.tx() as c:
        c.execute("INSERT INTO admin VALUES(2,'x','x',0,0)")


@pytest.mark.parametrize("bad", [
    {"username": "ab"}, {"username": "has space"}, {"username": "<script>"},
    {"password": "short1!", "confirm": "short1!"}, {"password": "aaaaaaaaaaaaaaaa", "confirm": "aaaaaaaaaaaaaaaa"},
    {"password": "password123456", "confirm": "password123456"}, {"password": f"{USER}-2026-x", "confirm": f"{USER}-2026-x"},
    {"confirm": "something-else-42"}])
def test_weak_or_mismatched_details_are_refused(site, bad):
    c = site.client()
    assert register(c, **bad).status_code == 422
    assert c.get("/api/me").json()["setup"] is True


def test_setup_code(site):
    site.restart(SETUP_CODE="k3y-from-installer")
    c = site.client()
    assert c.get("/api/me").json()["setup_code"] is True
    assert register(c).status_code == 401
    assert register(c, code="k3y-from-installer").status_code == 201


def test_setup_code_cannot_be_guessed_forever(site):
    site.restart(SETUP_CODE="k3y-from-installer")
    c = site.client()
    assert [register(c, code=str(i)).status_code for i in range(9)] == [401] * 8 + [429]


# ---------- signing in ----------
def test_password_is_stored_as_argon2id_and_token_as_hash(owner, site):
    raw = b"".join(p.read_bytes() for p in (site.tmp / "data").glob("clips.db*"))
    assert PASSWORD.encode() not in raw
    assert owner.cookies["clips_session"].encode() not in raw
    assert site.auth.account()["password_hash"].startswith("$argon2id$")
    assert (site.tmp / "data/session.key").stat().st_mode & 0o777 == 0o600


def test_login_logout(owner, site):
    c = site.client()
    assert login(c, password="wrong-password-1").status_code == 401
    assert login(c, username="nobody").status_code == 401
    assert login(c, username=USER.upper()).status_code == 200
    old = c.cookies["clips_session"]
    assert c.get("/api/settings").status_code == 200
    c.post("/api/logout")
    c.cookies.set("clips_session", old)
    assert c.get("/api/settings").status_code == 401


def test_login_is_rate_limited(owner, site):
    c = site.client()
    assert [login(c, password=f"wrong-{i}").status_code for i in range(9)] == [401] * 8 + [429]
    r = login(c)
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


def test_forged_client_address_does_not_reset_the_limit(owner, site):
    c = site.client()
    codes = [login(c, password="nope", headers={"CF-Connecting-IP": f"9.9.9.{i}", "X-Real-IP": f"9.9.9.{i}"}).status_code for i in range(9)]
    assert codes[-1] == 429


def test_other_sites_cannot_post(owner, site):
    evil = {"Origin": "https://evil.example"}
    assert owner.patch("/api/settings", json={"site_title": "x"}, headers=evil).status_code == 403
    assert login(site.client(), headers=evil).status_code == 403
    # A proxy that rewrites Host is fine: the browser itself says the request came from our page.
    assert owner.patch("/api/settings", json={"site_title": "x"}, headers=evil | {"Sec-Fetch-Site": "same-origin"}).status_code == 200


def test_sessions_and_account_survive_a_restart(owner, site):
    token = owner.cookies["clips_session"]
    site.restart()
    c = site.client()
    c.cookies.set("clips_session", token)
    assert c.get("/api/me").json()["admin"] is True
    site.restart(SESSION_SECRET="another-secret-entirely")
    c = site.client()
    c.cookies.set("clips_session", token)
    assert c.get("/api/me").json()["admin"] is False
    assert login(c).status_code == 200


# ---------- changing the account ----------
def test_change_password(owner, site):
    other, new = site.client(), "fresh-Tram-77-harbour"
    assert login(other).status_code == 200
    assert owner.patch("/api/account", json={"current_password": "wrong", "new_password": new, "confirm": new}).status_code == 403
    assert owner.patch("/api/account", json={"current_password": PASSWORD, "new_password": new, "confirm": new + "x"}).status_code == 422
    assert owner.patch("/api/account", json={"current_password": PASSWORD, "new_password": "short", "confirm": "short"}).status_code == 422
    assert owner.patch("/api/account", json={"current_password": PASSWORD, "new_password": new, "confirm": new}).status_code == 200
    assert owner.get("/api/me").json()["admin"] is True
    assert other.get("/api/me").json()["admin"] is False
    site.restart()
    c = site.client()
    assert login(c).status_code == 401
    assert login(c, password=new).status_code == 200


def test_change_username(owner, site):
    assert owner.patch("/api/account", json={"username": "newname"}).status_code == 422
    assert owner.patch("/api/account", json={"current_password": PASSWORD, "username": "newname"}).json() == {"username": "newname"}
    assert login(site.client(), username="newname").status_code == 200
    assert login(site.client()).status_code == 401


def test_sign_out_others(owner, site):
    other = site.client()
    login(other)
    assert owner.delete("/api/sessions").json() == {"signed_out": 1}
    assert other.get("/api/me").json()["admin"] is False


def test_reset_password_on_the_server(owner, site):
    run = lambda text: subprocess.run([sys.executable, "-m", "app.reset_password"], input=text, capture_output=True, text=True)
    assert run("short\n").returncode == 1
    assert run("rescue-Lamp-31-orbit\n").returncode == 0
    assert owner.get("/api/me").json()["admin"] is False
    assert login(site.client(), password="rescue-Lamp-31-orbit").status_code == 200


def test_example_secrets_are_refused(site):
    with pytest.raises(SystemExit, match="SESSION_SECRET"):
        site.restart(SESSION_SECRET="replace-with-64-random-characters")
