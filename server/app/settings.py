"""Site settings the admin edits in the browser. Stored in the database, so they survive rebuilds.

The environment only gives the starting values: once a setting is saved, the saved one wins."""
import json
import os
import threading
from typing import Any

from .db import tx

ACCENTS = {"green": "#61e054", "violet": "#d0bcff", "teal": "#7ad6d2", "amber": "#ffba30"}
DEFAULTS: dict[str, Any] = {
    "site_title": os.environ.get("SITE_NAME", "").strip() or "Material Clips",
    "tagline": "",
    "accent": "green",
    "public_url": os.environ.get("PUBLIC_URL", "").strip().rstrip("/"),
    "default_public": False,                                          # for uploads that don't say
    "max_upload_gb": float(os.environ.get("MAX_UPLOAD_GB", "8")),
    # The shared video is made smaller only above this size (Discord struggles with very large files).
    "share_max_mb": float(os.environ.get("SHARE_MAX_MB", "80")),
}
_lock = threading.Lock()
_saved: dict[str, Any] = {}


def load():
    with tx() as c:
        rows = {r["key"]: json.loads(r["value"]) for r in c.execute("SELECT * FROM setting")}
    with _lock:
        _saved.clear()
        _saved.update({k: v for k, v in rows.items() if k in DEFAULTS})


def get(key: str) -> Any:
    return _saved.get(key, DEFAULTS[key])


def everything() -> dict[str, Any]:
    return DEFAULTS | _saved


def save(changes: dict[str, Any]):
    unknown = changes.keys() - DEFAULTS.keys()
    if unknown:
        raise KeyError(f"unknown settings: {sorted(unknown)}")
    with tx() as c:
        c.executemany("INSERT INTO setting VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      [(k, json.dumps(v)) for k, v in changes.items()])
    with _lock:
        _saved.update(changes)


def base_url() -> str:
    return get("public_url") or "http://localhost:8080"


def max_upload() -> int:
    return int(get("max_upload_gb") * 1024**3)


load()
