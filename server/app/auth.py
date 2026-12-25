"""The admin account, sessions and everything that guards them.

One account exists. It is created once in the browser (setup), after which registration stays closed.
Passwords are stored as Argon2id hashes. The cookie holds a random token; the database only keeps
an HMAC of it, so neither the database nor a backup of it can be used to sign in."""
import hashlib
import hmac
import ipaddress
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
from urllib.parse import urlparse

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request, Response

from . import config as cfg
from . import settings
from .db import tx

log = logging.getLogger("clips.auth")
COOKIE = "clips_session"
SESSION_S = 60 * 86400
MIN_PASSWORD, MAX_PASSWORD = 12, 200
USERNAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,31}")
COMMON = ("password", "heslo", "qwerty", "123456", "letmein", "iloveyou", "admin", "welcome", "abc123")

_hasher = PasswordHasher(time_cost=3, memory_cost=47104, parallelism=1)      # above OWASP's minimum for Argon2id
_decoy = _hasher.hash(secrets.token_urlsafe(16))
_hashing = threading.BoundedSemaphore(2)            # each hash takes 46 MB, so a flood of logins must queue


# ---------- secret ----------
def _secret() -> bytes:
    """SESSION_SECRET, or one made on first start and kept in the data folder. Changing it signs everyone out."""
    if cfg.SESSION_SECRET:
        return cfg.SESSION_SECRET.encode()
    p = cfg.DATA / "session.key"
    try:
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    key = p.read_text().strip()
    if len(key) < 32:
        raise RuntimeError(f"{p} is damaged. Delete it and restart; everyone has to sign in again.")
    return key.encode()


_key = _secret()


def _digest(token: str) -> str:
    return hmac.new(_key, token.encode(), hashlib.sha256).hexdigest()


# ---------- passwords ----------
def hash_password(password: str) -> str:
    with _hashing:
        return _hasher.hash(password)


def check_password(stored: str, password: str) -> bool:
    with _hashing:
        try:
            return _hasher.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False


def valid_username(name: str) -> str:
    name = name.strip()
    if not USERNAME.fullmatch(name):
        raise HTTPException(422, "Use 3 to 32 letters, digits, dots, dashes or underscores for the username, starting with a letter or digit")
    return name


def valid_password(password: str, username: str) -> str:
    low = password.lower()
    if len(password) < MIN_PASSWORD:
        raise HTTPException(422, f"Use at least {MIN_PASSWORD} characters for the password")
    if len(password) > MAX_PASSWORD:
        raise HTTPException(422, f"Use at most {MAX_PASSWORD} characters for the password")
    if len(set(low)) < 6:
        raise HTTPException(422, "Use more different characters in the password")
    if username.lower() in low:
        raise HTTPException(422, "The password must not contain the username")
    rest = low
    for w in COMMON:
        rest = rest.replace(w, "")
    if len(rest) < 6:
        raise HTTPException(422, "This password is too easy to guess")
    return password


# ---------- the account ----------
_exists = False


def account() -> sqlite3.Row | None:
    with tx() as c:
        return c.execute("SELECT * FROM admin WHERE id=1").fetchone()


def has_admin() -> bool:
    """Setup is over once this was true: the account can be changed, never removed."""
    global _exists
    _exists = _exists or account() is not None
    return _exists


def create_admin(username: str, password: str):
    username = valid_username(username)
    stored, now = hash_password(valid_password(password, username)), int(time.time())
    try:
        with tx() as c:
            c.execute("INSERT INTO admin VALUES(1,?,?,?,?)", (username, stored, now, now))
            c.execute("DELETE FROM session")         # left over from before accounts existed
    except sqlite3.IntegrityError:
        raise HTTPException(403, "The admin account already exists") from None
    log.info("Admin account created. Registration is now closed.")


def change_account(username: str | None, password: str | None, keep: str | None = None):
    """A new password signs out every other device."""
    a = account()
    if a is None:
        raise HTTPException(409, "There is no admin account yet")
    name = valid_username(username) if username is not None else a["username"]
    stored = hash_password(valid_password(password, name)) if password is not None else a["password_hash"]
    with tx() as c:
        c.execute("UPDATE admin SET username=?, password_hash=?, changed_at=? WHERE id=1", (name, stored, int(time.time())))
        if password is not None:
            c.execute("DELETE FROM session WHERE token!=?", (_digest(keep) if keep else "",))


def verify(username: str, password: str) -> bool:
    """Takes as long for an unknown username as for a wrong password."""
    a = account()
    right = check_password(a["password_hash"] if a else _decoy, password)
    same = a is not None and hmac.compare_digest(username.strip().lower().encode(), a["username"].lower().encode())
    if a is not None and right and same and _hasher.check_needs_rehash(a["password_hash"]):
        with tx() as c:
            c.execute("UPDATE admin SET password_hash=? WHERE id=1", (hash_password(password),))
    return right and same


# ---------- slowing down guesses ----------
WINDOW, PER_CLIENT, OVERALL = 900, 8, 100
_tries: dict[str, list[float]] = {}
_guard = threading.Lock()


def client(req: Request) -> str:
    """Address of the visitor. uvicorn has already read X-Forwarded-For, and only from trusted proxies.
    IPv6 users own a whole /64, so that counts as one address."""
    host = req.client.host if req.client else "?"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host
    return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 else str(ip)


def attempt(req: Request):
    """Counts the try before it is checked, so parallel guesses can't slip through."""
    now, who = time.time(), client(req)
    with _guard:
        for k in [k for k, v in _tries.items() if now - v[-1] >= WINDOW]:
            del _tries[k]
        mine = [t for t in _tries.get(who, []) if now - t < WINDOW]
        total = sum(1 for v in _tries.values() for t in v if now - t < WINDOW)
        if len(mine) >= PER_CLIENT or total >= OVERALL:
            wait = int(WINDOW - (now - mine[0])) + 1 if len(mine) >= PER_CLIENT else WINDOW
            raise HTTPException(429, f"Too many attempts. Try again in {max(1, -(-wait // 60))} minutes.", {"Retry-After": str(wait)})
        _tries[who] = [*mine, now]


def succeeded(req: Request):
    with _guard:
        _tries.pop(client(req), None)


# ---------- sessions ----------
def sign_in(req: Request, res: Response):
    token, now = secrets.token_urlsafe(32), int(time.time())
    with tx() as c:
        c.execute("DELETE FROM session WHERE expires<?", (now,))
        c.execute("INSERT INTO session VALUES(?,?)", (_digest(token), now + SESSION_S))
    res.set_cookie(COOKIE, token, max_age=SESSION_S, httponly=True, samesite="lax", secure=req.url.scheme == "https", path="/")


def sign_out(req: Request, res: Response):
    if token := req.cookies.get(COOKIE):
        with tx() as c:
            c.execute("DELETE FROM session WHERE token=?", (_digest(token),))
    res.delete_cookie(COOKIE, path="/", httponly=True, samesite="lax", secure=req.url.scheme == "https")


def sign_out_others(req: Request) -> int:
    with tx() as c:
        return c.execute("DELETE FROM session WHERE token!=?", (_digest(req.cookies.get(COOKIE, "")),)).rowcount


def is_admin(req: Request) -> bool:
    token = req.cookies.get(COOKIE)
    if not token or not has_admin():
        return False
    with tx() as c:
        r = c.execute("SELECT expires FROM session WHERE token=?", (_digest(token),)).fetchone()
    return bool(r and r["expires"] > time.time())


# ---------- upload token ----------
def new_upload_token() -> str:
    token = secrets.token_urlsafe(32)
    with tx() as c:
        c.execute("INSERT INTO upload_token VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET hash=excluded.hash, created_at=excluded.created_at",
                  (_digest(token), int(time.time())))
    return token


def upload_token_state() -> dict:
    with tx() as c:
        r = c.execute("SELECT created_at FROM upload_token").fetchone()
    return {"source": "settings" if r else "env" if cfg.UPLOAD_TOKEN else None, "created_at": r["created_at"] if r else None}


def has_upload_token(req: Request) -> bool:
    scheme, _, token = req.headers.get("authorization", "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        return False
    with tx() as c:
        r = c.execute("SELECT hash FROM upload_token").fetchone()
    if r:
        return hmac.compare_digest(_digest(token), r["hash"])
    return bool(cfg.UPLOAD_TOKEN) and hmac.compare_digest(token.encode(), cfg.UPLOAD_TOKEN.encode())


# ---------- dependencies ----------
def same_origin(req: Request):
    """Requests that change something must come from our own pages. Browsers say so in Sec-Fetch-Site (over https),
    which also works behind a proxy that rewrites Host. Programs send neither header and carry no cookie."""
    if req.method in ("GET", "HEAD") or req.headers.get("sec-fetch-site") == "same-origin":
        return
    origin = req.headers.get("origin")
    if origin and urlparse(origin).netloc not in (req.headers.get("host"), urlparse(settings.base_url()).netloc):
        raise HTTPException(403, "Wrong origin")


def admin(req: Request):
    if not is_admin(req):
        raise HTTPException(401, "Sign in first")
    same_origin(req)


def uploader(req: Request):
    if not has_upload_token(req):
        admin(req)
