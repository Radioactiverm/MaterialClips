import hashlib
import json
import subprocess
import time

import pytest

SETTINGS = {"site_title": "Night <b>shift</b>", "tagline": "Best of the week", "accent": "teal", "public_url": "https://clips.example.com",
            "default_public": True, "max_upload_gb": 2, "share_max_mb": 50}


def upload(c, data, headers=None, **meta):
    h, sha = headers or {}, hashlib.sha256(data).hexdigest()
    r = c.post("/api/uploads", headers=h, json={"filename": "Ace_2026-12-24_20-15-00.mp4", "size": len(data), "chunk_size": 1 << 20, "sha256": sha, "metadata": {"game": "PEAK", **meta}})
    if r.status_code != 200 or r.json().get("done"):
        return r
    uid = r.json()["id"]
    for n in range(-(-len(data) // (1 << 20))):
        part = data[n << 20:(n + 1) << 20]
        assert c.put(f"/api/uploads/{uid}/{n}", content=part, headers=h | {"X-Chunk-SHA256": hashlib.sha256(part).hexdigest()}).status_code == 200
    return c.post(f"/api/uploads/{uid}/complete", headers=h)


def ready(c, code, version=0):
    for _ in range(300):
        d = c.get(f"/api/clips/{code}").json()
        assert d["status"] != "error", d
        if d["status"] == "ready" and d["share_status"] == "ready" and d["version"] > version:
            return d
        time.sleep(.1)
    raise AssertionError("clip never became ready")


# ---------- settings ----------
def test_green_until_the_admin_picks_another_accent(owner):
    assert owner.get("/api/me").json()["accent"] == "green" and 'data-accent="green"' in owner.get("/").text
    assert owner.patch("/api/settings", json={"accent": "violet"}).status_code == 200
    assert 'data-accent="violet"' in owner.get("/").text


def test_settings_are_for_the_admin_only(owner, site):
    c = site.client()
    assert c.get("/api/settings").status_code == 401
    assert c.patch("/api/settings", json={"site_title": "x"}).status_code == 401
    assert c.post("/api/settings/upload-token").status_code == 401
    assert c.patch("/api/account", json={"current_password": "x", "username": "abc"}).status_code == 401


def test_settings_persist_across_a_restart(owner, site):
    assert owner.patch("/api/settings", json=SETTINGS).status_code == 200
    token = owner.cookies["clips_session"]
    site.restart(SITE_NAME="From the environment", MAX_UPLOAD_GB="1")
    c = site.client()
    c.cookies.set("clips_session", token)
    assert {k: v for k, v in c.get("/api/settings").json().items() if k in SETTINGS} == SETTINGS
    assert site.client().get("/api/me").json()["site"] == SETTINGS["site_title"]


@pytest.mark.parametrize("bad", [{"site_title": "  "}, {"accent": "pink"}, {"public_url": "javascript:alert(1)"}, {"public_url": "https://a.cz/path"},
                                 {"public_url": "https://a.cz:port"}, {"max_upload_gb": 0}, {"share_max_mb": 1}])
def test_bad_settings_are_refused(owner, bad):
    assert owner.patch("/api/settings", json=bad).status_code == 422


def test_setup_remembers_the_site_address(owner):
    assert owner.get("/api/settings").json()["public_url"] == "https://clips.test"


def test_page_uses_the_settings_and_a_strict_policy(owner):
    owner.patch("/api/settings", json=SETTINGS)
    r = owner.get("/")
    assert "Night &lt;b&gt;shift" in r.text and 'data-accent="teal"' in r.text and "%237ad6d2" in r.text
    policy = r.headers["content-security-policy"]
    script = next(p for p in policy.split("; ") if p.startswith("script-src"))
    assert "'sha256-" in script and "unsafe-inline" not in script
    assert r.headers["x-content-type-options"] == "nosniff"


# ---------- clips ----------
def test_clip_from_upload_to_trim(owner, site, video):
    guest = site.client()
    r = upload(owner, video, title="Ace")
    code = r.json()["code"]
    d = ready(owner, code)
    assert d["public"] is False and len(d["tracks"]) == 2 and d["url"].startswith("https://clips.test/c/")
    assert guest.get("/api/clips").json()["total"] == 0
    seen = guest.get(f"/api/clips/{code}").json()
    assert "tracks" not in seen and "video" not in seen
    for name, status in (("share.mp4", 200), ("preview.mp4", 200), ("thumb.jpg", 200), ("video.mp4", 401), ("track_0.m4a", 401), ("..%2fx", 404)):
        assert guest.get(f"/media/{code}/v{d['version']}/{name}").status_code == status, name
    assert guest.get(d["share"], headers={"Range": "bytes=0-99"}).status_code == 206
    assert upload(owner, video).json()["duplicate"] is True

    preview = site.tmp / "data/media" / code / "preview.mp4"
    before = preview.read_bytes()
    assert owner.post(f"/api/clips/{code}/mix", json={"trim": [4, 7], "gains": {"0": 1, "1": 0}}).status_code == 200
    d = ready(owner, code, d["version"])
    assert abs(d["duration"] - 3) < .1 and preview.read_bytes() != before
    length = float(json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_format", "-of", "json", str(preview)], capture_output=True, text=True).stdout)["format"]["duration"])
    assert length <= 3.1         # nothing from outside the trim

    assert owner.delete(f"/api/clips/{code}").json() == {"deleted": True}
    assert guest.get(f"/c/{code}").status_code == 404
    assert list((site.tmp / "videos/.deleted").iterdir())


def test_default_visibility_and_size_limit(owner, site, video):
    owner.patch("/api/settings", json={"default_public": True})
    assert ready(owner, upload(owner, video).json()["code"])["public"] is True
    assert site.client().get("/api/clips").json()["total"] == 1
    r = owner.post("/api/uploads", json={"filename": "a.mp4", "size": 9 * 1024**3, "chunk_size": 1 << 20, "sha256": "0" * 64})
    assert r.status_code == 413


def test_upload_token_opens_uploads_and_nothing_else(owner, site, video):
    c, env = site.client(), {"Authorization": "Bearer from-env"}
    assert upload(c, video, env).status_code == 401
    token = owner.post("/api/settings/upload-token").json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    code = upload(c, video, h, public=True).json()["code"]
    for method, path in (("GET", "/api/settings"), ("DELETE", f"/api/clips/{code}"), ("POST", "/api/settings/upload-token"), ("GET", f"/api/clips/{code}/original")):
        assert c.request(method, path, headers=h).status_code == 401, path
    owner.post("/api/settings/upload-token")
    assert upload(c, video, h).status_code == 401


def test_token_from_the_environment_still_works(site, video):
    site.restart(UPLOAD_TOKEN="from-env")
    assert upload(site.client(), video, {"Authorization": "Bearer from-env"}).json()["done"] is True
