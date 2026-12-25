"""Site settings the admin edits in the browser. Stored in the database, so they survive rebuilds.

The environment only gives the starting values: once a setting is saved, the saved one wins."""
import json
import os
import threading
from typing import Any
from urllib.parse import quote

from . import config as cfg
from .db import tx

ACCENTS = {"green": "#61e054", "violet": "#d0bcff", "teal": "#7ad6d2", "amber": "#ffba30"}
# Every colour of the interface, the same names as in web/theme.mjs. The admin can change each one for dark and light.
ROLES = ("primary", "on-primary", "grad-a", "grad-b", "on-grad", "primary-container", "on-primary-container",
         "bg", "surface", "surface-container-low", "surface-container", "surface-container-high", "surface-container-highest",
         "on-surface", "on-surface-variant", "outline", "outline-variant", "label", "on-label", "label-public", "video",
         "ok", "error", "error-container", "on-error-container", "secondary-container", "on-secondary-container",
         "tertiary-container", "on-tertiary-container", "inverse-surface", "inverse-on-surface",
         "track-mic", "track-discord", "secondary", "tertiary")
MARK = ("M14 11C14 12.1 13.1 13 12 13S10 12.1 10 11 10.9 9 12 9 14 9.9 14 11M16 11H22C22 7.3 20 4.1 17 2.3L14 7.5C15.2 8.2 16 9.5"
        " 16 11M12 15C11.3 15 10.6 14.8 10 14.4C8.8 16.5 7.4 18.8 7 19.6C8.5 20.5 10.2 20.9 12 20.9S15.5 20.4 17 19.6L14 14.4C13.4 14.8 12.7 15 12 15M10 7.6C8.8 5.5 7.4 3.1 7 2.3C4 4 2 7.3 2 11H8C8 9.5 8.8 8.2 10 7.6Z")
LOGO = cfg.DATA / "logo.png"
DEFAULTS: dict[str, Any] = {
    "site_title": os.environ.get("SITE_NAME", "").strip() or "Material Clips",
    "tagline": "",
    "accent": "green",                                                # one of ACCENTS, or a colour like #3366ff
    "colors": {"dark": {}, "light": {}},                              # role -> colour, only the ones that differ
    "hues": True,                                                     # games and tags in their own colours
    "logo": "default",                                                # or "none", or the version of logo.png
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


def logo() -> str:
    """-> "default", "none", or the address of the admin's own picture."""
    v = get("logo")
    return v if v in ("default", "none") else f"/logo.png?v={v}"


def tint() -> str:
    return get("colors")["dark"].get("primary") or ACCENTS.get(get("accent"), get("accent"))


def icon() -> str:
    """The picture on the browser tab: the logo, or a plain dot when there is none."""
    if logo() not in ("default", "none"):
        return logo()
    c = tint()
    bright = sum(w * int(c[i:i + 2], 16) for w, i in ((.3, 1), (.59, 3), (.11, 5))) > 90
    mark = f"<path fill='{'#0f0e13' if bright else '#fff'}' d='{MARK}'/>" if logo() == "default" else ""
    return "data:image/svg+xml," + quote(f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='-3 -3 30 30'><rect x='-3' y='-3' width='30' height='30' rx='15' fill='{c}'/>{mark}</svg>", safe=" '=:/")


def css() -> str:
    """The changed colours. More specific than theme.css, so the order of the two doesn't matter. web/src/look.js writes the same."""
    return "".join(f":root:root[data-accent][data-theme={mode}]{{{';'.join(f'--{k}:{v}' for k, v in c.items())}}}"
                   for mode, c in get("colors").items() if c)


def base_url() -> str:
    return get("public_url") or "http://localhost:8080"


def max_upload() -> int:
    return int(get("max_upload_gb") * 1024**3)


load()
