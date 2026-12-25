"""Deployment options from the environment. What the admin can change at runtime lives in settings.py."""
import os
from pathlib import Path


def _secret(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if v.startswith("replace-with"):       # .env.example copied as it is: everyone knows that value
        raise SystemExit(f"{name} still has the example value from .env.example. Run ./install.sh, or set a random one.")
    return v


DATA = Path(os.environ.get("DATA_DIR", "/data"))
VIDEOS = Path(os.environ.get("VIDEOS_DIR", "/videos"))      # originals, <Game>/<clean name>.mp4
MEDIA = DATA / "media"                                       # derived files, <code>/...
UPLOADS = DATA / "uploads"
TRASH = VIDEOS / ".deleted"
UPLOAD_TOKEN = _secret("UPLOAD_TOKEN")            # used until one is made in Settings
SETUP_CODE = _secret("SETUP_CODE")        # needed to create the admin account, when set
SESSION_SECRET = _secret("SESSION_SECRET")
SGDB_KEY = _secret("SGDBAPIKEY")                  # SteamGridDB, for game banners
MAX_CHUNK = 25 * 1024 * 1024
FFMPEG_THREADS = os.environ.get("FFMPEG_THREADS", "2")

for d in (DATA, VIDEOS, MEDIA, UPLOADS):
    d.mkdir(parents=True, exist_ok=True)
