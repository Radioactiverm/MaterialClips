import base64
import hashlib
import html
import json
import logging
import re
import secrets
import shutil
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import account, art, auth, media, names, settings, shares
from . import config as cfg
from .auth import admin, is_admin
from .db import tx
from .fthr_names import recorded_at

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("clips")
STATIC = Path(__file__).parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not auth.has_admin():
        log.warning("No admin account yet. Open the site to create it.%s",
                    "" if cfg.SETUP_CODE else " SETUP_CODE is not set, so whoever opens it first becomes the admin.")
    media.start()
    art.start()
    yield


app = FastAPI(title="Material Clips", version="1.0.0", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.include_router(account.router)
# Without an admin account every page leads to setup. Links to existing clips keep working,
# so an update from an older version doesn't break what was already shared.
OPEN = ("/api/", "/assets/", "/media/", "/art/", "/c/", "/s/", "/w/", "/watch/", "/_content/", "/healthz", "/robots.txt")
HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin", "X-Frame-Options": "SAMEORIGIN",
           "Permissions-Policy": "camera=(), microphone=(), geolocation=()"}


@app.middleware("http")
async def guard(req: Request, call_next):
    path = req.url.path
    ready, on_setup = await run_in_threadpool(auth.has_admin), path.rstrip("/") == "/setup"
    res: Response
    if ready and on_setup:
        res = RedirectResponse("/", 303)
    elif not ready and not on_setup and not path.startswith(OPEN):
        res = RedirectResponse("/setup", 303)
    else:
        res = await call_next(req)
    for k, v in HEADERS.items():
        res.headers.setdefault(k, v)
    # Answers depend on who asks, so nothing under /api may be cached.
    if path.startswith("/api/") or res.status_code == 303:
        res.headers.setdefault("Cache-Control", "private, no-store")
    return res


# ---------- clips ----------
def clip_url(r):
    return f"{settings.base_url()}/c/{r['code']}/{names.slug(r['title']) or 'clip'}"


def to_json(c, r, full=False, is_adm=False):
    base = f"/media/{r['code']}/v{r['version']}"
    d = {k: r[k] for k in ("code", "title", "game", "recorded_at", "created_at", "duration", "width", "height", "fps",
                           "size", "views", "status", "version", "share_status")}
    d.update(public=bool(r["public"]), url=clip_url(r), thumb=f"{base}/thumb.jpg",
             preview=f"{base}/preview.mp4" if (cfg.MEDIA / r["code"] / "preview.mp4").is_file() else None, hue=art.info(r["game"])["hue"],
             tags=[t["name"] for t in c.execute("SELECT name FROM tag JOIN clip_tag ON tag_id=id WHERE clip_id=? ORDER BY name", (r["id"],))])
    if is_adm:
        d["error"] = r["error"]
        d["albums"] = [a["code"] for a in c.execute("SELECT code FROM album JOIN album_clip ON album_id=album.id WHERE clip_id=?", (r["id"],))]
    if full:
        d.update(share=f"{base}/share.mp4", filename=Path(r["path"]).name)
    if full and is_adm:
        # The full recording can show what was trimmed away, so only the owner hears about it.
        a, n, trimmed = media.span(r) if r["full_dur"] else (0, r["duration"], False)
        d.update(mix=json.loads(r["mix"]) if r["mix"] else None, video=f"{base}/video.mp4", full_duration=r["full_dur"],
                 trim=[a, a + n] if trimmed else None, thumb_at=r["thumb_at"],
                 tracks=[dict(idx=t["idx"], label=t["label"], kind=t["kind"], is_mix=bool(t["is_mix"]), silent=bool(t["silent"]),
                              url=f"{base}/track_{t['idx']}.m4a")
                         for t in c.execute("SELECT * FROM track WHERE clip_id=? ORDER BY idx", (r["id"],))])
    return d


def get_clip(c, code):
    r = c.execute("SELECT * FROM clip WHERE code=?", (code,)).fetchone()
    if not r:
        raise HTTPException(404, "Clip not found")
    return r


SORTS = {"newest": "recorded_at DESC, id DESC", "oldest": "recorded_at, id", "game": "game COLLATE NOCASE, recorded_at DESC",
         "longest": "duration DESC", "shortest": "duration", "views": "views DESC, recorded_at DESC"}


@app.get("/api/clips")
def list_clips(req: Request, q: str = "", game: str = "", tag: str = "", album: str = "", sort: str = "newest", show: str = "",
               date_from: int | None = None, date_to: int | None = None, offset: int = 0, limit: int = 60):
    adm = is_admin(req)
    limit, offset = max(1, min(limit, 200)), max(0, offset)
    with tx() as c:
        base, bargs = shares.visible(c, req, adm)
        if show in ("public", "private"):
            base += f" AND clip.public={int(show == 'public')}"
        if album:
            base += " AND " + shares.IN["album"]; bargs.append(album)
        where, args = [base], list(bargs)
        if game:
            where.append(shares.IN["game"]); args.append(game)
        for t in filter(None, tag.split(",")):
            where.append(shares.IN["tag"]); args.append(t)
        for word in q.split()[:8]:
            like = "%" + word.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
            where.append(r"(title LIKE ? ESCAPE '\' OR game LIKE ? ESCAPE '\' OR clip.id IN "
                         r"(SELECT clip_id FROM clip_tag JOIN tag ON tag.id=tag_id WHERE name LIKE ? ESCAPE '\'))")
            args += [like] * 3
        if date_from is not None:
            where.append("recorded_at>=?"); args.append(date_from)
        if date_to is not None:
            where.append("recorded_at<?"); args.append(date_to)
        w = " AND ".join(where)
        total = c.execute(f"SELECT count(*) FROM clip WHERE {w}", args).fetchone()[0]
        rows = c.execute(f"SELECT * FROM clip WHERE {w} ORDER BY {SORTS.get(sort, SORTS['newest'])} LIMIT ? OFFSET ?",
                         [*args, limit, offset]).fetchall()
        return {"total": total, "clips": [to_json(c, r, is_adm=adm) for r in rows],
                "games": [dict(name=r[0], count=r[1]) for r in c.execute(
                    f"SELECT game,count(*) FROM clip WHERE {base} GROUP BY game ORDER BY 2 DESC", bargs)],
                "tags": [dict(name=r[0], count=r[1]) for r in c.execute(
                    f"SELECT tag.name,count(*) FROM clip JOIN clip_tag ON clip_id=clip.id JOIN tag ON tag.id=tag_id WHERE {base} AND (?='' OR game=?) "
                    "GROUP BY tag.id ORDER BY 2 DESC", [*bargs, game, game])]}


# ---------- categories: games, tags and albums ----------
@app.get("/api/categories")
def categories(req: Request):
    adm = is_admin(req)
    with tx() as c:
        vis, vargs = shares.visible(c, req, adm)
        mine = {(s["kind"], s["key"].lower()): s["token"] for s in c.execute("SELECT * FROM share")} if adm else {}
        seen = shares.opened(c, req)

        def entry(kind, key, name, n, dur):
            t = c.execute(f"SELECT code,version FROM clip WHERE {vis} AND status='ready' AND {shares.IN[kind]} ORDER BY views DESC, recorded_at DESC LIMIT 1",
                          [*vargs, key]).fetchone()
            tok = mine.get((kind, key.lower()))
            return {"kind": kind, "key": key, "name": name, "count": n, "duration": dur or 0,
                    "thumb": f"/media/{t['code']}/v{t['version']}/thumb.jpg" if t else None, "share": shares.url(tok) if tok else None}

        games = [entry("game", r[0], r[0], r[1], r[2]) for r in c.execute(
            f"SELECT game,count(*),sum(duration) FROM clip WHERE {vis} GROUP BY game ORDER BY 2 DESC, 1", vargs).fetchall()]
        tags = [entry("tag", r[0], r[0], r[1], r[2]) for r in c.execute(
            f"SELECT tag.name,count(*),sum(duration) FROM clip JOIN clip_tag ON clip_id=clip.id JOIN tag ON tag.id=tag_id WHERE {vis} GROUP BY tag.id ORDER BY 2 DESC, 1", vargs).fetchall()]
        # Visitors only learn about albums that were shared with them.
        codes = None if adm else {s["key"] for s in seen if s["kind"] == "album"}
        albums = [entry("album", a["code"], a["name"], *c.execute(
            f"SELECT count(*),sum(duration) FROM clip WHERE {vis} AND {shares.IN['album']}", [*vargs, a["code"]]).fetchone())
            for a in c.execute("SELECT * FROM album ORDER BY name").fetchall() if codes is None or a["code"] in codes]
        # A shared game or tag without clips stays listed, so its link can still be switched off.
        for lst, kind in ((games, "game"), (tags, "tag")):
            have = {x["key"].lower() for x in lst}
            lst += [entry(kind, s["key"], s["key"], 0, 0) for s in c.execute("SELECT * FROM share WHERE kind=?", (kind,)).fetchall()
                    if adm and s["key"].lower() not in have]
        n, pub = c.execute(f"SELECT count(*), coalesce(sum(public),0) FROM clip WHERE {vis}", vargs).fetchone()
        opened = [] if adm else [{"kind": s["kind"], "key": s["key"], "name": shares.label(c, s), "path": f"/s/{s['token']}"} for s in seen]
    return {"games": [g | art.info(g["name"]) for g in games], "tags": tags, "albums": albums, "total": n, "public": pub, "opened": opened}


class Share(BaseModel):
    kind: Literal["game", "tag", "album"]
    key: str = Field(min_length=1, max_length=80)


@app.post("/api/shares", dependencies=[Depends(admin)])
def create_share(body: Share):
    with tx() as c:
        if body.kind == "album":
            known = c.execute("SELECT code FROM album WHERE code=?", (body.key,)).fetchone()
        elif body.kind == "tag":
            known = c.execute("SELECT name FROM tag WHERE name=?", (body.key,)).fetchone()
        else:
            known = c.execute("SELECT game FROM clip WHERE game=? LIMIT 1", (body.key,)).fetchone()
        if not known:
            raise HTTPException(404, "That category doesn't exist")
        c.execute("INSERT OR IGNORE INTO share VALUES(?,?,?,?)", (secrets.token_urlsafe(18), body.kind, known[0], int(time.time())))
        tok = c.execute("SELECT token FROM share WHERE kind=? AND key=?", (body.kind, known[0])).fetchone()[0]
    return {"url": shares.url(tok)}


@app.delete("/api/shares/{kind}/{key:path}", dependencies=[Depends(admin)])
def stop_share(kind: str, key: str):
    with tx() as c:
        n = c.execute("DELETE FROM share WHERE kind=? AND key=? COLLATE NOCASE", (kind, key)).rowcount
    return {"stopped": bool(n)}


@app.get("/api/shared/{token}")
def open_share(token: str, req: Request, res: Response):
    with tx() as c:
        s = c.execute("SELECT * FROM share WHERE token=?", (token,)).fetchone()
        if not s:
            raise HTTPException(404, "This share link no longer works")
        shares.remember(req, res, token)
        return {"kind": s["kind"], "key": s["key"], "name": shares.label(c, s)}


class Album(BaseModel):
    name: str = Field(max_length=80)


def album_name(c, name, code=""):
    name = names.clean_text(name, 80)
    if not name:
        raise HTTPException(422, "Give the album a name")
    if c.execute("SELECT 1 FROM album WHERE name=? AND code!=?", (name, code)).fetchone():
        raise HTTPException(409, "There is already an album with that name")
    return name


def get_album(c, code):
    a = c.execute("SELECT * FROM album WHERE code=?", (code,)).fetchone()
    if not a:
        raise HTTPException(404, "Album not found")
    return a


@app.post("/api/albums", dependencies=[Depends(admin)])
def create_album(body: Album):
    with tx() as c:
        name, code = album_name(c, body.name), secrets.token_urlsafe(6).replace("-", "x").replace("_", "y")
        c.execute("INSERT INTO album(code,name,created_at) VALUES(?,?,?)", (code, name, int(time.time())))
    return {"code": code, "name": name}


@app.patch("/api/albums/{code}", dependencies=[Depends(admin)])
def rename_album(code: str, body: Album):
    with tx() as c:
        a = get_album(c, code)
        name = album_name(c, body.name, code)
        c.execute("UPDATE album SET name=? WHERE id=?", (name, a["id"]))
    return {"code": code, "name": name}


@app.delete("/api/albums/{code}", dependencies=[Depends(admin)])
def delete_album(code: str):
    """Only the album and its share link go; the clips stay."""
    with tx() as c:
        a = get_album(c, code)
        c.execute("DELETE FROM share WHERE kind='album' AND key=?", (code,))
        c.execute("DELETE FROM album WHERE id=?", (a["id"],))
    return {"deleted": True}


class Bulk(BaseModel):
    codes: list[str] = Field(min_length=1, max_length=1000)
    public: bool | None = None
    add_album: str | None = None
    remove_album: str | None = None


@app.post("/api/clips/bulk", dependencies=[Depends(admin)])
def bulk(body: Bulk):
    with tx() as c:
        add = get_album(c, body.add_album)["id"] if body.add_album else None
        rem = get_album(c, body.remove_album)["id"] if body.remove_album else None
        for code in body.codes:
            cid = get_clip(c, code)["id"]
            if body.public is not None:
                c.execute("UPDATE clip SET public=? WHERE id=?", (int(body.public), cid))
            if add:
                c.execute("INSERT OR IGNORE INTO album_clip VALUES(?,?)", (add, cid))
            if rem:
                c.execute("DELETE FROM album_clip WHERE album_id=? AND clip_id=?", (rem, cid))
    return {"changed": len(body.codes)}


@app.get("/api/storage", dependencies=[Depends(admin)])
def storage():
    return art.storage()


@app.api_route("/art/{slug}/{name}", methods=["GET", "HEAD"])
def art_file(slug: str, name: str):
    p = art.ART / slug / name
    if not re.fullmatch(r"[a-z0-9-]{1,60}", slug) or name not in ("hero.webp", "logo.webp", "icon.webp") or not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, media_type="image/webp", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.api_route("/logo.png", methods=["GET", "HEAD"])
def logo_file():
    if not settings.LOGO.is_file():
        raise HTTPException(404)
    return FileResponse(settings.LOGO, media_type="image/png", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/api/clips/{code}")
def read_clip(code: str, req: Request):
    adm = is_admin(req)
    with tx() as c:
        return to_json(c, get_clip(c, code), full=True, is_adm=adm)


@app.post("/api/clips/{code}/view")
def count_view(code: str, req: Request):
    if not is_admin(req):
        with tx() as c:
            c.execute("UPDATE clip SET views=views+1 WHERE code=?", (code,))
    return {"ok": True}


class Edit(BaseModel):
    title: str | None = Field(None, max_length=200)
    game: str | None = Field(None, max_length=80)
    tags: list[str] | None = Field(None, max_length=30)
    public: bool | None = None


def set_tags(c, clip_id, tags):
    c.execute("DELETE FROM clip_tag WHERE clip_id=?", (clip_id,))
    for t in {names.clean_text(t, 40).replace(",", " ").strip() for t in tags} - {""}:
        c.execute("INSERT OR IGNORE INTO tag(name) VALUES(?)", (t,))
        c.execute("INSERT OR IGNORE INTO clip_tag SELECT ?,id FROM tag WHERE name=?", (clip_id, t))
    c.execute("DELETE FROM tag WHERE id NOT IN (SELECT tag_id FROM clip_tag)")


@app.patch("/api/clips/{code}", dependencies=[Depends(admin)])
def edit_clip(code: str, body: Edit):
    with tx() as c:
        r = get_clip(c, code)
        if body.title is not None:
            c.execute("UPDATE clip SET title=? WHERE id=?", (names.clean_text(body.title) or r["title"], r["id"]))
        if body.game is not None:
            c.execute("UPDATE clip SET game=? WHERE id=?", (names.clean_text(body.game, 80) or "Uncategorized", r["id"]))
            art.want(names.clean_text(body.game, 80))
        if body.public is not None:
            c.execute("UPDATE clip SET public=? WHERE id=?", (int(body.public), r["id"]))
        if body.tags is not None:
            set_tags(c, r["id"], body.tags)
        return to_json(c, get_clip(c, code), full=True, is_adm=True)


class Mix(BaseModel):
    """Only the fields that are sent change; null puts one back to how the clip was recorded."""
    gains: dict[int, float] | None = None
    trim: tuple[float, float] | None = None      # seconds in the full recording
    thumb_at: float | None = Field(None, ge=0)


@app.post("/api/clips/{code}/mix", dependencies=[Depends(admin)])
def save_mix(code: str, body: Mix):
    with tx() as c:
        r = get_clip(c, code)
        if r["status"] != "ready":
            raise HTTPException(409, "This clip is still processing")
        sent = body.model_fields_set
        if sent & {"trim", "thumb_at"} and not r["full_dur"]:
            raise HTTPException(409, "The full recording is still being prepared. Try again in a minute.")
        if "trim" in sent:
            a, b = body.trim or (0, r["full_dur"])
            if not (0 <= a < b <= r["full_dur"] + 0.05 and b - a >= min(0.5, r["full_dur"])):
                raise HTTPException(422, "The trimmed clip must be at least half a second long")
            whole = a <= 0.05 and b >= r["full_dur"] - 0.05
            c.execute("UPDATE clip SET trim_start=?, trim_end=? WHERE id=?",
                      (None, None, r["id"]) if whole else (round(a, 3), round(b, 3), r["id"]))
        if "thumb_at" in sent:
            c.execute("UPDATE clip SET thumb_at=? WHERE id=?", (body.thumb_at, r["id"]))
        mix = r["mix"] if "gains" not in sent else None
        if body.gains is not None:
            known = {t["idx"] for t in c.execute("SELECT idx FROM track WHERE clip_id=?", (r["id"],))}
            if not set(body.gains) <= known or any(not 0 <= g <= 2 for g in body.gains.values()):
                raise HTTPException(422, "Unknown track or volume out of range")
            mix = json.dumps({str(k): round(v, 3) for k, v in body.gains.items()})
        c.execute("UPDATE clip SET mix=?, share_status='pending' WHERE id=?", (mix, r["id"]))
    media.enqueue("mix", r["id"], prio=1)
    return {"share_status": "pending"}


@app.post("/api/clips/{code}/retry", dependencies=[Depends(admin)])
def retry(code: str):
    with tx() as c:
        r = get_clip(c, code)
        c.execute("UPDATE clip SET status='queued', error=NULL WHERE id=?", (r["id"],))
    media.enqueue("process", r["id"], prio=3)
    return {"status": "queued"}


@app.delete("/api/clips/{code}", dependencies=[Depends(admin)])
def delete_clip(code: str):
    """The original goes to videos/.deleted, so a wrong click can be undone by hand."""
    with tx() as c:
        r = get_clip(c, code)
        src = cfg.VIDEOS / r["path"]
        if src.exists():
            cfg.TRASH.mkdir(exist_ok=True)
            shutil.move(src, unique(cfg.TRASH, src.name))
        c.execute("DELETE FROM clip WHERE id=?", (r["id"],))
    media.remove(r["code"])
    return {"deleted": True}


# ---------- chunked upload ----------
def unique(folder: Path, name: str) -> Path:
    p, n = folder / name, 2
    while p.exists():
        p, n = folder / f"{Path(name).stem}_{n}{Path(name).suffix}", n + 1
    return p


def add_clip(src: Path, sha: str, m: dict, link=False) -> dict:
    """Register a finished file. Used by uploads and by the migration."""
    now = int(time.time())
    ts = int(m.get("recorded_at") or now)
    game = names.clean_text(m.get("game"), 80) or "Uncategorized"
    st = m.get("local_stamp") or ""
    if not re.fullmatch(r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d", st):
        st = names.stamp(ts)
    ext = Path(m.get("filename", "")).suffix.lower()
    ext = ext if ext in (".mp4", ".mkv", ".mov", ".webm", ".m4v") else ".mp4"
    folder = cfg.VIDEOS / names.folder_name(game)
    folder.mkdir(parents=True, exist_ok=True)
    dst = unique(folder, names.clip_filename(game, st, ext))
    if link:
        try:
            dst.hardlink_to(src)
        except OSError:
            shutil.copy2(src, dst)
    else:
        shutil.move(src, dst)
    title = names.clean_text(m.get("title")) or f"{game} · {st[:10]} {st[11:16].replace('-', ':')}"
    with tx() as c:
        code = secrets.token_urlsafe(6).replace("-", "x").replace("_", "y")
        cur = c.execute("""INSERT INTO clip(code,legacy_id,title,game,path,sha256,size,recorded_at,created_at,public,views,trim_start,trim_end)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (code, m.get("legacy_id"), title, game, str(dst.relative_to(cfg.VIDEOS)), sha, dst.stat().st_size, ts,
                         int(m.get("created_at") or now), int(bool(m.get("public"))), int(m.get("views") or 0),
                         m.get("trim_start"), m.get("trim_end")))
        cid = cur.lastrowid
        for t in (m.get("tracks") or [])[:16]:
            c.execute("INSERT OR IGNORE INTO track VALUES(?,?,?,?,?,?,0)",
                      (cid, int(t["index"]), int(t["index"]), names.clean_text(t.get("label"), 40) or f"Track {t['index']+1}",
                       "mix" if t.get("mix") else media.kind_of(str(t.get("label"))), int(bool(t.get("mix")))))
        set_tags(c, cid, m.get("tags") or [])
        for a in m.get("albums") or []:
            c.execute("INSERT OR IGNORE INTO album_clip SELECT id,? FROM album WHERE code=?", (cid, a))
        r = c.execute("SELECT * FROM clip WHERE id=?", (cid,)).fetchone()
    media.enqueue("process", cid, prio=3)     # ahead of any backlog
    art.want(game)
    return {"code": r["code"], "url": clip_url(r), "filename": dst.name}


class TrackMeta(BaseModel):
    index: int = Field(ge=0, le=15)
    label: str = Field(max_length=60)
    mix: bool = False


class Meta(BaseModel):
    game: str = Field("", max_length=200)
    title: str = Field("", max_length=300)
    recorded_at: int | None = None
    local_stamp: str = Field("", max_length=30)
    tags: list[str] = Field([], max_length=30)
    tracks: list[TrackMeta] = Field([], max_length=16)
    public: bool | None = None          # None: the default from Settings
    albums: list[str] = Field([], max_length=30)
    file_time: int | None = None        # used when the file name holds no recording time


class NewUpload(BaseModel):
    filename: str = Field(max_length=300)
    size: int = Field(gt=0)
    chunk_size: int = Field(ge=1024 * 1024, le=cfg.MAX_CHUNK)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    metadata: Meta = Meta()


_complete = threading.Lock()


def upload_row(uid):
    if not re.fullmatch(r"[0-9a-f]{32}", uid):
        raise HTTPException(404, "Unknown upload")
    with tx() as c:
        u = c.execute("SELECT * FROM upload WHERE id=?", (uid,)).fetchone()
    if not u:
        raise HTTPException(404, "Unknown upload")
    return u


def received(uid):
    return sorted(int(p.stem) for p in (cfg.UPLOADS / uid).glob("*.part"))


def existing(sha):
    with tx() as c:
        r = c.execute("SELECT * FROM clip WHERE sha256=?", (sha,)).fetchone()
    return {"done": True, "duplicate": True, "code": r["code"], "url": clip_url(r)} if r else None


@app.post("/api/uploads", dependencies=[Depends(auth.uploader)])
def start_upload(body: NewUpload):
    """Starting the same file again resumes it; an already stored file returns its link."""
    if body.size > settings.max_upload():
        raise HTTPException(413, f"This file is larger than the {settings.get('max_upload_gb'):g} GB limit set in Settings")
    if dup := existing(body.sha256):
        return dup
    cut = int(time.time()) - 7 * 86400
    with tx() as c:
        for r in c.execute("SELECT id FROM upload WHERE created_at<?", (cut,)).fetchall():
            shutil.rmtree(cfg.UPLOADS / r["id"], ignore_errors=True)
            c.execute("DELETE FROM upload WHERE id=?", (r["id"],))
        u = c.execute("SELECT * FROM upload WHERE sha256=? AND size=? AND chunk_size=?", (body.sha256, body.size, body.chunk_size)).fetchone()
        if u:
            return {"id": u["id"], "received": received(u["id"])}
        if shutil.disk_usage(cfg.VIDEOS).free < body.size * 3 + 2 * 1024**3:
            raise HTTPException(507, "Not enough free disk space on the server")
        uid = secrets.token_hex(16)
        (cfg.UPLOADS / uid).mkdir()
        meta = body.metadata.model_dump() | {"filename": body.filename}
        if meta["public"] is None:
            meta["public"] = settings.get("default_public")
        if not meta["recorded_at"]:
            meta["recorded_at"] = recorded_at(Path(body.filename).name, meta["file_time"] or int(time.time()))
        c.execute("INSERT INTO upload VALUES(?,?,?,?,?,?)", (uid, body.sha256, body.size, body.chunk_size, json.dumps(meta), int(time.time())))
    return {"id": uid, "received": []}


@app.put("/api/uploads/{uid}/{n}", dependencies=[Depends(auth.uploader)])
async def put_chunk(uid: str, n: int, req: Request):
    u = await run_in_threadpool(upload_row, uid)
    count = -(-u["size"] // u["chunk_size"])
    if not 0 <= n < count:
        raise HTTPException(422, "Chunk number out of range")
    want = u["chunk_size"] if n < count - 1 else u["size"] - u["chunk_size"] * (count - 1)
    tmp = cfg.UPLOADS / uid / f"{n}.{secrets.token_hex(4)}.tmp"
    h, got = hashlib.sha256(), 0
    try:
        with tmp.open("wb") as f:
            async for b in req.stream():
                got += len(b)
                if got > want:
                    raise HTTPException(413, "Chunk is larger than announced")
                h.update(b)
                f.write(b)
        if got != want:
            raise HTTPException(400, f"Chunk is incomplete ({got} of {want} bytes)")
        if h.hexdigest() != req.headers.get("x-chunk-sha256", ""):
            raise HTTPException(400, "Chunk checksum does not match")
        tmp.replace(cfg.UPLOADS / uid / f"{n}.part")
    finally:
        tmp.unlink(missing_ok=True)
    return {"ok": n}


@app.post("/api/uploads/{uid}/complete", dependencies=[Depends(auth.uploader)])
def complete(uid: str):
    with _complete:
        u = upload_row(uid)
        if dup := existing(u["sha256"]):
            return dup
        count = -(-u["size"] // u["chunk_size"])
        missing = sorted(set(range(count)) - set(received(uid)))
        if missing:
            return JSONResponse({"detail": "Chunks missing", "missing": missing}, 409)
        d = cfg.UPLOADS / uid
        whole, h = d / "whole", hashlib.sha256()
        with whole.open("wb") as out:
            for n in range(count):
                with (d / f"{n}.part").open("rb") as f:
                    while b := f.read(4 << 20):
                        h.update(b)
                        out.write(b)
        if h.hexdigest() != u["sha256"]:
            shutil.rmtree(d, ignore_errors=True)
            with tx() as c:
                c.execute("DELETE FROM upload WHERE id=?", (uid,))
            raise HTTPException(422, "File checksum does not match; start the upload again")
        try:
            media.probe(whole)
        except RuntimeError as e:
            raise HTTPException(422, str(e))
        res = add_clip(whole, u["sha256"], json.loads(u["meta"]))
        with tx() as c:
            c.execute("DELETE FROM upload WHERE id=?", (uid,))
        shutil.rmtree(d, ignore_errors=True)
        return {"done": True, **res}


# ---------- media (public by link; supports Range requests) ----------
@app.api_route("/media/{code}/{ver}/{name}", methods=["GET", "HEAD"])
def media_file(code: str, ver: str, name: str, req: Request, download: int = 0):
    if not re.fullmatch(r"(video|share|preview)\.mp4|thumb\.jpg|track_\d{1,2}\.m4a", name) or not re.fullmatch(r"[A-Za-z0-9]{4,20}", code):
        raise HTTPException(404)
    # Separate tracks can contain a muted mic or voice chat, and video.mp4 the parts that were trimmed away.
    if name not in ("share.mp4", "preview.mp4", "thumb.jpg") and not is_admin(req):
        raise HTTPException(401, "Sign in first")
    p = cfg.MEDIA / code / name
    if not p.is_file():
        raise HTTPException(404, "Not ready yet")
    with tx() as c:
        r = c.execute("SELECT version,path FROM clip WHERE code=?", (code,)).fetchone()
    if not r:
        raise HTTPException(404)
    # Versioned URLs never change content. Old versions still answer, but are never cached.
    # Video is "private" so Cloudflare streams it instead of caching it; thumbnails may be cached at the edge.
    fresh = ver == f"v{r['version']}"
    scope = "public" if name == "thumb.jpg" else "private"
    cc = f"{scope}, max-age=31536000, immutable" if fresh else "no-store"
    kind = {"mp4": "video/mp4", "jpg": "image/jpeg", "m4a": "audio/mp4"}[name.rsplit(".", 1)[1]]
    return FileResponse(p, media_type=kind, headers={"Cache-Control": cc, "Accept-Ranges": "bytes"},
                        filename=Path(r["path"]).stem + p.suffix if download else None)


@app.get("/api/clips/{code}/original", dependencies=[Depends(admin)])
def original(code: str):
    with tx() as c:
        r = get_clip(c, code)
    return FileResponse(cfg.VIDEOS / r["path"], filename=Path(r["path"]).name, headers={"Cache-Control": "no-store"})


# ---------- pages ----------
def csp(doc: str) -> str:
    """Only our own files may run, plus the inline script in index.html, by its fingerprint."""
    inline = " ".join(f"'sha256-{base64.b64encode(hashlib.sha256(x.encode()).digest()).decode()}'" for x in re.findall(r"<script>(.*?)</script>", doc, re.S))
    return (f"default-src 'self'; script-src 'self' {inline}; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
            "media-src 'self' blob:; worker-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'")


def page(head="", status=200):
    e = lambda v: html.escape(str(v), quote=True)
    doc = (STATIC / "index.html").read_text()
    policy = csp(doc)
    title, tag = settings.get("site_title"), settings.get("tagline")
    head = head or f"<title>{e(title)}</title>" + (f'<meta name="description" content="{e(tag)}">' if tag else "")
    accent = settings.get("accent")
    root = f'data-accent="{accent if accent in settings.ACCENTS else "green"}"' + ('' if settings.get("hues") else ' data-hues="off"')
    doc = doc.replace('data-accent="green"', root).replace("<!--head-->", f'{head}<style id="look">{settings.css()}</style>')
    doc = re.sub(r'(<link rel="icon" href=")[^"]*', lambda m: m[1] + e(settings.icon()), doc)
    return HTMLResponse(doc, status, headers={"Cache-Control": "no-cache", "Content-Security-Policy": policy})


def fmt_dur(s):
    s = round(s)
    return f"{s//60}:{s%60:02d}"


@app.api_route("/c/{code}", methods=["GET", "HEAD"])
@app.api_route("/c/{code}/{slug}", methods=["GET", "HEAD"])
def clip_page(code: str, slug: str = ""):
    with tx() as c:
        r = c.execute("SELECT * FROM clip WHERE code=?", (code,)).fetchone()
        if not r:
            return page("<title>Clip not found</title>", 404)
        tags = to_json(c, r)["tags"]
    e = lambda s: html.escape(str(s), quote=True)
    base = f"{settings.base_url()}/media/{code}/v{r['version']}"
    url = clip_url(r)
    desc = " · ".join([r["game"], fmt_dur(r["duration"]), *[f"#{t}" for t in tags]])
    m = [("og:site_name", settings.get("site_title")), ("og:title", r["title"]), ("og:description", desc), ("og:url", url)]
    if r["status"] == "ready":
        w, h = r["share_w"] or r["width"], r["share_h"] or r["height"]
        v = f"{base}/share.mp4"
        m += [("og:type", "video.other"), ("og:image", f"{base}/thumb.jpg"), ("og:video", v), ("og:video:url", v),
              ("og:video:secure_url", v), ("og:video:type", "video/mp4"), ("og:video:width", w), ("og:video:height", h)]
        tw = [("twitter:card", "player"), ("twitter:title", r["title"]), ("twitter:description", desc), ("twitter:image", f"{base}/thumb.jpg"),
              ("twitter:player:stream", v), ("twitter:player:stream:content_type", "video/mp4"), ("twitter:player", v),
              ("twitter:player:width", w), ("twitter:player:height", h)]
    else:
        tw = [("twitter:card", "summary")]
    head = f"<title>{e(r['title'])}</title>" + f'<meta name="theme-color" content="{settings.tint()}">' + \
        "".join(f'<meta property="{k}" content="{e(v)}">' for k, v in m) + \
        "".join(f'<meta name="{k}" content="{e(v)}">' for k, v in tw) + \
        ('' if r["public"] else '<meta name="robots" content="noindex">') + \
        f'<link rel="canonical" href="{e(url)}">' \
        f'<link rel="alternate" type="application/json+oembed" href="{settings.base_url()}/api/oembed?url={quote(url, safe="")}">'
    return page(head)


@app.api_route("/s/{token}", methods=["GET", "HEAD"])
def share_page(token: str, req: Request):
    with tx() as c:
        s = c.execute("SELECT * FROM share WHERE token=?", (token,)).fetchone()
        if not s:
            return page('<title>Link no longer works</title><meta name="robots" content="noindex">', 404)
        name, cond = shares.label(c, s), f"status='ready' AND {shares.IN[s['kind']]}"
        n = c.execute(f"SELECT count(*) FROM clip WHERE {cond}", (s["key"],)).fetchone()[0]
        t = c.execute(f"SELECT code,version FROM clip WHERE {cond} ORDER BY views DESC, recorded_at DESC LIMIT 1", (s["key"],)).fetchone()
    img = art.info(s["key"])["hero"] if s["kind"] == "game" else None
    img = img or (f"/media/{t['code']}/v{t['version']}/thumb.jpg" if t else None)
    title = f"#{name}" if s["kind"] == "tag" else name
    m = [("og:site_name", settings.get("site_title")), ("og:type", "website"), ("og:title", title), ("og:description", f"{n} {'clip' if n == 1 else 'clips'}"), ("og:url", shares.url(token))]
    if img:
        m.append(("og:image", settings.base_url() + img))
    e = lambda v: html.escape(str(v), quote=True)
    res = page(f'<title>{e(title)}</title><meta name="robots" content="noindex"><meta name="theme-color" content="{settings.tint()}">'
               '<meta name="twitter:card" content="summary_large_image">' + "".join(f'<meta property="{k}" content="{e(v)}">' for k, v in m))
    shares.remember(req, res, token)
    return res


@app.get("/api/oembed")
def oembed(url: str):
    m = re.search(r"/c/([A-Za-z0-9]+)", url)
    with tx() as c:
        r = get_clip(c, m[1] if m else "")
    base = f"{settings.base_url()}/media/{r['code']}/v{r['version']}"
    return {"version": "1.0", "type": "link", "title": r["title"], "author_name": r["game"], "author_url": settings.base_url(),
            "provider_name": settings.get("site_title"), "provider_url": settings.base_url(), "thumbnail_url": f"{base}/thumb.jpg",
            "thumbnail_width": 1280, "thumbnail_height": 720}


# Links from the old Fireshare site keep working.
def legacy(vid):
    with tx() as c:
        return c.execute("SELECT * FROM clip WHERE legacy_id=?", (vid.lower(),)).fetchone()


@app.api_route("/w/{vid}", methods=["GET", "HEAD"])
@app.api_route("/watch/{vid}", methods=["GET", "HEAD"])
def old_page(vid: str):
    r = legacy(vid)
    return RedirectResponse(clip_url(r), 301) if r else page("<title>Clip not found</title>", 404)


@app.api_route("/_content/video/{name}", methods=["GET", "HEAD"])
@app.api_route("/_content/derived/{name}/{_file}", methods=["GET", "HEAD"])
def old_media(name: str, _file: str = ""):
    r = legacy(re.split(r"[-.]", name)[0])
    if not r:
        raise HTTPException(404)
    f = "thumb.jpg" if _file.endswith((".jpg", ".png", ".webp")) else "share.mp4"
    return RedirectResponse(f"/media/{r['code']}/v{r['version']}/{f}", 302, headers={"Cache-Control": "no-store"})


@app.get("/healthz")
def health():
    with tx() as c:
        c.execute("SELECT 1")
    return {"ok": True}


@app.get("/robots.txt")
def robots():
    return Response("User-agent: *\nDisallow: /api/\n", media_type="text/plain")


if (STATIC / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")


@app.api_route("/", methods=["GET", "HEAD"])
@app.api_route("/login", methods=["GET", "HEAD"])
@app.api_route("/setup", methods=["GET", "HEAD"])
@app.api_route("/settings", methods=["GET", "HEAD"])
@app.api_route("/upload", methods=["GET", "HEAD"])
@app.api_route("/games", methods=["GET", "HEAD"])
@app.api_route("/tags", methods=["GET", "HEAD"])
@app.api_route("/albums", methods=["GET", "HEAD"])
def index():
    return page()


@app.api_route("/{_path:path}", methods=["GET", "HEAD"])
def missing(_path: str):
    return page("<title>Page not found</title>", 404)
