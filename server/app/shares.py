"""Who may see what. The owner sees everything; everyone else sees public clips plus the
categories (game, tag or album) whose share link they opened.

The cookie only remembers which links were opened. Every request looks them up again,
so a link that was switched off stops working at once."""
import re

from fastapi import Request, Response

from . import settings

COOKIE = "clips_shared"
MAX_OPEN = 30
TOKEN = re.compile(r"[A-Za-z0-9_-]{16,64}")

# Condition on the clip table for "belongs to this category"; takes the key as its one argument.
IN = {"game": "clip.game=?",
      "tag": "clip.id IN (SELECT clip_id FROM clip_tag JOIN tag ON tag.id=tag_id WHERE tag.name=?)",
      "album": "clip.id IN (SELECT clip_id FROM album_clip JOIN album ON album.id=album_id WHERE album.code=?)"}


def tokens(req: Request):
    return [t for t in req.cookies.get(COOKIE, "").split(".") if TOKEN.fullmatch(t)][:MAX_OPEN]


def opened(c, req: Request):
    """Shares this visitor opened that still exist."""
    found = (c.execute("SELECT * FROM share WHERE token=?", (t,)).fetchone() for t in tokens(req))
    return [s for s in found if s]


def visible(c, req: Request, admin: bool):
    """-> (SQL condition on clip, arguments)"""
    if admin:
        return "1=1", []
    s = opened(c, req)
    return "(clip.status='ready' AND (clip.public=1" + "".join(f" OR {IN[x['kind']]}" for x in s) + "))", [x["key"] for x in s]


def label(c, s):
    if s["kind"] != "album":
        return s["key"]
    r = c.execute("SELECT name FROM album WHERE code=?", (s["key"],)).fetchone()
    return r["name"] if r else "Album"


def remember(req: Request, res: Response, token: str):
    keep = [token, *(t for t in tokens(req) if t != token)][:MAX_OPEN]
    res.set_cookie(COOKIE, ".".join(keep), max_age=365 * 86400, httponly=True, samesite="lax", secure=req.url.scheme == "https")


def url(token):
    return f"{settings.base_url()}/s/{token}"
