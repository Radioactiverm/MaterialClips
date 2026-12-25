"""Game banners, logos and icons, plus one accent hue per game taken from its banner.

Files live in data/art/<slug>/{hero,logo,icon}.webp. Replace a file to use your own picture.
Missing art is looked up on SteamGridDB (only the game's name is sent) when SGDBAPIKEY is set.
"""
import json
import logging
import math
import queue
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import zlib

from . import config as cfg
from . import names
from .db import tx

log = logging.getLogger("clips.art")
ART = cfg.DATA / "art"
KINDS = ("hero", "logo", "icon")
NOT_GAMES = {"desktop", "uncategorized", "unknown", ""}
RETRY_S = 14 * 86400
MAX_BYTES = 25 * 1024 * 1024
_q: queue.Queue[str] = queue.Queue()
_cache: dict[str, tuple] = {}
_lock = threading.Lock()


def key(game):
    return names.slug(game) or f"g{zlib.crc32(game.encode()):08x}"


def info(game):
    """-> {hue, hero, logo, icon}: accent hue (OKLCH degrees) and versioned URLs (None when missing)."""
    k = key(game)
    d = ART / k
    files = {n: d / f"{n}.webp" for n in KINDS}
    stamp = tuple(p.stat().st_mtime_ns if p.is_file() else 0 for p in files.values())
    with _lock:
        if (hit := _cache.get(k)) and hit[0] == stamp:
            return hit[1]
    r: dict[str, str | int | bool | None] = {n: f"/art/{k}/{n}.webp?v={m // 1_000_000}" if m else None for (n, _), m in zip(files.items(), stamp, strict=True)}
    hue = banner_hue(files["hero"]) if stamp[0] else None
    r["hue"] = hue if hue is not None else zlib.crc32(k.encode()) % 360
    r["logo_dark"] = bool(stamp[1]) and is_dark(files["logo"])
    with _lock:
        _cache[k] = (stamp, r)
    return r


def _pixels(path, fmt):
    try:
        return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"format={fmt},scale=32:32", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", fmt, "-"],
                              capture_output=True, timeout=20, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return b""


def is_dark(path):
    """A dark logo disappears on a banner; the page then shows it in white."""
    px = _pixels(path, "rgba")
    a = sum(px[3::4])
    return a > 0 and sum((.3 * px[i] + .59 * px[i + 1] + .11 * px[i + 2]) * px[i + 3] for i in range(0, len(px) - 3, 4)) / a < 90


def banner_hue(path):
    """The strongest colour of a picture, so greys and near-blacks don't decide."""
    px = _pixels(path, "rgb24")
    bins = [[0.0, 0.0, 0.0] for _ in range(24)]
    for i in range(0, len(px) - 2, 3):
        a, b = _oklab(*(v / 255 for v in px[i:i + 3]))
        c = math.hypot(a, b)
        if c > .04:
            x = bins[int((math.degrees(math.atan2(b, a)) % 360) // 15)]
            x[0] += c; x[1] += a; x[2] += b
    top = max(bins)
    return round(math.degrees(math.atan2(top[2], top[1])) % 360) if top[0] else None


def _oklab(r, g, b):
    r, g, b = (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in (r, g, b))
    l = (.4122214708 * r + .5363325363 * g + .0514459929 * b) ** (1 / 3)
    m = (.2119034982 * r + .6806995451 * g + .1073969566 * b) ** (1 / 3)
    s = (.0883024619 * r + .2817188376 * g + .6299787005 * b) ** (1 / 3)
    return 1.9779984951 * l - 2.4285922050 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .8086757660 * s


# ---------- lookup ----------
def _get(url, auth=False):
    host = urllib.parse.urlparse(url).hostname or ""
    if not url.startswith("https://") or not (host == "steamgriddb.com" or host.endswith(".steamgriddb.com")):
        raise ValueError(f"unexpected address: {host}")
    h = {"User-Agent": "clips/1.0"}
    if auth:
        h["Authorization"] = f"Bearer {cfg.SGDB_KEY}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
        b = r.read(MAX_BYTES + 1)
    if len(b) > MAX_BYTES:
        raise ValueError("picture too large")
    return b


def _api(path):
    return json.loads(_get("https://www.steamgriddb.com/api/v2" + path, auth=True)).get("data") or []


def _plain(s):
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def fetch(game):
    d = ART / key(game)
    if all((d / f"{n}.webp").is_file() for n in KINDS):
        return
    miss = d / "looked-up"
    if miss.is_file() and time.time() - miss.stat().st_mtime < RETRY_S:
        return
    found = _api("/search/autocomplete/" + urllib.parse.quote(game, safe=""))
    hit = next((g for g in found if _plain(g["name"]) == _plain(game)), None)
    d.mkdir(parents=True, exist_ok=True)
    got = []
    for kind, path, width in (("hero", "heroes", 1920), ("logo", "logos", 800), ("icon", "icons", 128)):
        out = d / f"{kind}.webp"
        if not hit or out.is_file():
            continue
        for item in _api(f"/{path}/game/{hit['id']}?types=static&nsfw=false&humor=false")[:4]:
            tmp = d / f"{kind}.tmp.webp"
            try:
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "pipe:0", "-frames:v", "1", "-vf", f"scale='min({width},iw)':-2",
                                "-c:v", "libwebp", "-quality", "82", str(tmp)], input=_get(item["thumb"] if kind == "icon" else item["url"]), check=True, timeout=60, capture_output=True)
                tmp.replace(out)
                got.append(kind)
                break
            except (OSError, ValueError, subprocess.SubprocessError) as e:
                log.info("%s for %s not usable: %s", kind, game, type(e).__name__)
                tmp.unlink(missing_ok=True)
    miss.touch()
    log.info("Art for %s: %s", game, ", ".join(got) or "nothing found")


def want(game):
    if cfg.SGDB_KEY and game.lower() not in NOT_GAMES:
        _q.put(game)


def _worker():
    while True:
        game = _q.get()
        try:
            fetch(game)
        except Exception as e:          # never log the request itself: it carries the key
            log.warning("Art lookup for %s failed: %s", game, type(e).__name__)


def start():
    ART.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=_worker, daemon=True).start()
    with tx() as c:
        for r in c.execute("SELECT DISTINCT game FROM clip").fetchall():
            want(r[0])


_du = [0.0, 0]


def storage():
    """Bytes on the server's disk: total, free, and what clips use (originals + web versions)."""
    if time.time() - _du[0] > 60:
        n = 0
        for root in (cfg.MEDIA, cfg.VIDEOS):
            for p in root.rglob("*"):
                try:
                    n += p.stat().st_size if p.is_file() else 0
                except OSError:             # removed while we were counting
                    pass
        _du[:] = [time.time(), n]
    t = shutil.disk_usage(cfg.VIDEOS)
    return {"total": t.used + t.free, "free": t.free, "clips": min(_du[1], t.used)}
