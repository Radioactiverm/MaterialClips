"""First-run setup, signing in, and the Settings page."""
import hmac
from typing import Annotated, Any, Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from . import auth, names, settings
from . import config as cfg

router = APIRouter(prefix="/api")
Text = Annotated[str, Field(max_length=500)]


def web_address(url: str) -> str:
    """-> 'https://host[:port]', or ValueError."""
    url = url.strip().rstrip("/")
    u = urlparse(url)
    _ = u.port          # raises for a port that isn't a number
    if u.scheme not in ("http", "https") or not u.hostname or u.path or u.query or u.fragment or u.username or any(ch in url for ch in " \"'<>\\"):
        raise ValueError("not a site address")
    return url


@router.get("/me")
def me(req: Request):
    adm, new = auth.is_admin(req), not auth.has_admin()
    a = auth.account() if adm else None
    return {"admin": adm, "username": a["username"] if a else None, "site": settings.get("site_title"), "tagline": settings.get("tagline"),
            "accent": settings.get("accent"), "setup": new, "setup_code": new and bool(cfg.SETUP_CODE),
            "upload": {"public": settings.get("default_public"), "max_gb": settings.get("max_upload_gb")} if adm else None}


# ---------- first run ----------
class Setup(BaseModel):
    username: Text
    password: Text
    confirm: Text
    code: Text = ""


@router.post("/setup", status_code=201, dependencies=[Depends(auth.same_origin)])
def setup(body: Setup, req: Request, res: Response):
    """Works exactly once. Afterwards it answers 403 forever."""
    if auth.has_admin():
        raise HTTPException(403, "The admin account already exists")
    if cfg.SETUP_CODE:
        auth.attempt(req)
        if not hmac.compare_digest(body.code.strip().encode(), cfg.SETUP_CODE.encode()):
            raise HTTPException(401, "Wrong setup code. It is SETUP_CODE in the .env file on the server.")
        auth.succeeded(req)
    if body.password != body.confirm:
        raise HTTPException(422, "The two passwords are not the same")
    auth.create_admin(body.username, body.password)
    if not settings.get("public_url"):
        # Links to clips need the site's address. The one used right now is the best first guess.
        try:
            settings.save({"public_url": web_address(req.headers.get("origin") or str(req.base_url))})
        except ValueError:
            pass
    auth.sign_in(req, res)
    return {"admin": True}


# ---------- signing in ----------
class Login(BaseModel):
    username: Text
    password: Text


@router.post("/login", dependencies=[Depends(auth.same_origin)])
def login(body: Login, req: Request, res: Response):
    if not auth.has_admin():
        raise HTTPException(409, "Create the admin account first")
    auth.attempt(req)
    if not auth.verify(body.username, body.password):
        raise HTTPException(401, "Wrong username or password")
    auth.succeeded(req)
    auth.sign_in(req, res)
    return {"admin": True}


@router.post("/logout", dependencies=[Depends(auth.same_origin)])
def logout(req: Request, res: Response):
    auth.sign_out(req, res)
    return {"admin": False}


class Account(BaseModel):
    current_password: Text
    username: Text | None = None
    new_password: Text | None = None
    confirm: Text | None = None


@router.patch("/account", dependencies=[Depends(auth.admin)])
def change_account(body: Account, req: Request):
    if body.username is None and body.new_password is None:
        raise HTTPException(422, "Nothing to change")
    if body.new_password is not None and body.new_password != body.confirm:
        raise HTTPException(422, "The two new passwords are not the same")
    a = auth.account()
    assert a is not None
    auth.attempt(req)
    if not auth.check_password(a["password_hash"], body.current_password):
        raise HTTPException(403, "The current password is wrong")
    auth.succeeded(req)
    auth.change_account(body.username, body.new_password, keep=req.cookies.get(auth.COOKIE))
    now = auth.account()
    assert now is not None
    return {"username": now["username"]}


@router.delete("/sessions", dependencies=[Depends(auth.admin)])
def sign_out_others(req: Request):
    return {"signed_out": auth.sign_out_others(req)}


# ---------- settings ----------
class Settings(BaseModel):
    """Only the fields that are sent change."""
    site_title: str | None = Field(None, max_length=60)
    tagline: str | None = Field(None, max_length=160)
    accent: Literal["violet", "green", "teal", "amber"] | None = None
    public_url: str | None = Field(None, max_length=200)
    default_public: bool | None = None
    max_upload_gb: float | None = Field(None, ge=0.1, le=100)
    share_max_mb: float | None = Field(None, ge=8, le=2000)

    @field_validator("site_title", "tagline")
    @classmethod
    def tidy(cls, v):
        return names.clean_text(v, 160) if v is not None else None


def current() -> dict[str, Any]:
    return settings.everything() | {"upload_token": auth.upload_token_state(), "game_art": bool(cfg.SGDB_KEY)}


@router.get("/settings", dependencies=[Depends(auth.admin)])
def read_settings():
    return current()


@router.patch("/settings", dependencies=[Depends(auth.admin)])
def save_settings(body: Settings):
    new = body.model_dump(exclude_none=True)
    if new.get("site_title") == "":
        raise HTTPException(422, "Give the site a name")
    if "public_url" in new:
        try:
            new["public_url"] = web_address(new["public_url"])
        except ValueError:
            raise HTTPException(422, "Write the site address like https://clips.example.com, without a path") from None
    settings.save(new)
    return current()


@router.post("/settings/upload-token", dependencies=[Depends(auth.admin)])
def make_upload_token():
    """The only time the token is shown. The previous one stops working."""
    return {"token": auth.new_upload_token(), "upload_token": auth.upload_token_state()}
