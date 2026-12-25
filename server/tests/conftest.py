import importlib
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

USER, PASSWORD = "clip-owner", "violet-Bus-42-meadow"
ENV = ("SESSION_SECRET", "SETUP_CODE", "UPLOAD_TOKEN", "PUBLIC_URL", "SITE_NAME", "MAX_UPLOAD_GB", "SHARE_MAX_MB", "SGDBAPIKEY")


class Site:
    """The app on its own empty data folder. restart() loads all code again, like a new container would."""

    def __init__(self, tmp, monkeypatch):
        self.tmp, self.mp, self.open = tmp, monkeypatch, []
        for k in ENV:
            monkeypatch.delenv(k, raising=False)
        monkeypatch.setenv("DATA_DIR", str(tmp / "data"))
        monkeypatch.setenv("VIDEOS_DIR", str(tmp / "videos"))
        self.restart()

    def restart(self, **env):
        for k, v in env.items():
            self.mp.setenv(k, v)
        for m in [m for m in sys.modules if m == "app" or m.startswith("app.")]:
            del sys.modules[m]
        self.main = importlib.import_module("app.main")
        page = self.tmp / "static"         # the tests don't need the built web interface
        page.mkdir(exist_ok=True)
        (page / "index.html").write_text('<html data-accent="green"><head><link rel="icon" href="data:,%2361e054"><!--head--><script>go()</script></head></html>')
        self.main.STATIC = page
        self.auth = importlib.import_module("app.auth")

    def client(self, **kw):
        c = TestClient(self.main.app, base_url="https://clips.test", follow_redirects=False, **kw)
        c.__enter__()
        self.open.append(c)
        return c

    def close(self):
        for c in self.open:
            c.__exit__(None, None, None)


@pytest.fixture
def site(tmp_path, monkeypatch):
    s = Site(tmp_path, monkeypatch)
    yield s
    s.close()


def register(c, **kw):
    return c.post("/api/setup", json={"username": USER, "password": PASSWORD, "confirm": PASSWORD, **kw})


@pytest.fixture
def owner(site):
    c = site.client()
    assert register(c).status_code == 201
    return c


@pytest.fixture(scope="session")
def video(tmp_path_factory):
    p = tmp_path_factory.mktemp("v") / "sample.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:r=30:d=8", "-f", "lavfi", "-i", "sine=440:d=8", "-f", "lavfi", "-i", "sine=880:d=8",
                    "-map", "0:v", "-map", "1:a", "-map", "2:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(p)], check=True)
    return p.read_bytes()
