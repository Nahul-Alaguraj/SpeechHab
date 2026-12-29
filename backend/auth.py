"""Accounts. Nobody needs one to practise: a device's random id works as its key until someone signs up.

A signed-in browser sends "me" as the user, and only the login cookie decides who that is.
An account's own id is refused if a request sends it directly, so knowing it is worth nothing.
Emails are not verified, and there is no password reset yet.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import time
from contextvars import ContextVar
from http.cookies import CookieError, SimpleCookie
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, Response
from pydantic import BaseModel, BeforeValidator, Field

from . import guard, storage
from .storage import db

COOKIE = "sh_login"
DAYS = 30
ME = "me"
ACCOUNT, THERAPIST = "acct-", "acct-t-"  # one login can both practise and support others, with separate ids
SCRYPT = {"n": 2 ** 14, "r": 8, "p": 5}
WRONG = "That email and password do not match."
_cookie: ContextVar[str] = ContextVar("login_cookie", default="")


class ReadCookie:
    """Keeps this request's login cookie at hand, so any field that says "me" can be resolved."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            jar = SimpleCookie()
            try:
                jar.load(dict(scope["headers"]).get(b"cookie", b"").decode("latin-1"))
            except CookieError:
                pass
            _cookie.set(jar[COOKIE].value if COOKIE in jar else "")
        await self.inner(scope, receive, send)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _account() -> dict | None:
    token = _cookie.get()
    if not token:
        return None
    with db() as con:
        row = con.execute("SELECT accounts.id, email, name FROM logins JOIN accounts ON accounts.id = logins.account "
                          "WHERE logins.id=? AND expires>?", (_hash(token), time.time())).fetchone()
    return dict(row) if row else None


def is_account(who: str) -> bool:
    return who.startswith(ACCOUNT)


def _resolver(prefix: str):
    def resolve(who):
        if who == ME:
            account = _account()
            if not account:
                raise HTTPException(401, {"code": "login", "message": "Please log in again."})
            return prefix + account["id"]
        if isinstance(who, str) and is_account(who):
            raise HTTPException(401, {"code": "login", "message": "Please log in."})
        return who
    return resolve


User = Annotated[str, BeforeValidator(_resolver(ACCOUNT))]
FormUser = Annotated[str, BeforeValidator(_resolver(ACCOUNT)), Form()]  # `user: User = Form(...)` would silently drop the check
Therapist = Annotated[str, BeforeValidator(_resolver(THERAPIST))]


def current() -> dict | None:
    """What the signed-in person's own browser may see about them."""
    account = _account()
    if not account:
        return None
    with db() as con:
        last = con.execute("SELECT lang FROM attempts WHERE user=? ORDER BY ts DESC LIMIT 1", (ACCOUNT + account["id"],)).fetchone()
        chosen = con.execute("SELECT langs, minutes FROM prefs WHERE user=?", (ACCOUNT + account["id"],)).fetchone()
    return {"email": account["email"], "name": account["name"], "lang": last["lang"] if last else None,
            "setup": {"langs": chosen["langs"].split(","), "minutes": chosen["minutes"]} if chosen else None}


# ------------------------------------------------------------------ passwords
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    return f"{base64.b64encode(salt).decode()}${base64.b64encode(key).decode()}"


def _matches(password: str, saved: str) -> bool:
    salt, key = (base64.b64decode(x) for x in saved.split("$"))
    return hmac.compare_digest(hashlib.scrypt(password.encode(), salt=salt, **SCRYPT), key)


_NOBODY = hash_password(secrets.token_hex(8))  # checked for unknown emails, so both answers take as long


# ------------------------------------------------------------------ endpoints
api = APIRouter(prefix="/api/auth")


class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class SignUp(Login):
    name: str = Field("", max_length=60)
    # This device's own keys, when what was done here before should move into the new account.
    device: str | None = Field(None, min_length=16, max_length=64)
    device_therapist: str | None = Field(None, min_length=16, max_length=64)


def _own_site(request: Request) -> None:
    """Another website must not be able to log someone in to an account that is not theirs."""
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Please use the SpeechHab site.")


def _start(account: str, request: Request, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    with db() as con:
        con.execute("DELETE FROM logins WHERE expires<? OR id=?", (time.time(), _hash(_cookie.get())))
        con.execute("INSERT INTO logins VALUES (?,?,?)", (_hash(token), account, time.time() + DAYS * 86400))
    # Behind a host's proxy the app itself sees http, so the original scheme is read from the header.
    https = "https" in (request.url.scheme, request.headers.get("x-forwarded-proto", "").split(",")[0].strip())
    response.set_cookie(COOKIE, token, max_age=DAYS * 86400, httponly=True, samesite="lax", secure=https)


def _bring(con, device: str | None, therapist: str | None, account: str) -> None:
    if device and not is_account(device):
        for table in (*storage.PERSONAL, "shares", "care"):
            con.execute(f"UPDATE {table} SET user=? WHERE user=?", (ACCOUNT + account, device))
    if therapist and not is_account(therapist):
        for table in ("care", "care_log"):
            con.execute(f"UPDATE {table} SET therapist=? WHERE therapist=?", (THERAPIST + account, therapist))


@api.post("/signup")
def sign_up(req: SignUp, request: Request, response: Response):
    _own_site(request)
    email = req.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "Please check the email address.")
    if len(req.password) < 8:
        raise HTTPException(400, "Please use at least 8 characters for the password.")
    guard.count("signup", request)
    account, saved = secrets.token_hex(12), hash_password(req.password)
    with db() as con:
        made = con.execute("INSERT INTO accounts VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING",
                           (account, email, req.name.strip(), saved, time.time())).rowcount
        if made:
            _bring(con, req.device, req.device_therapist, account)
    if not made:
        raise HTTPException(409, "There is already an account with this email. Try logging in.")
    _start(account, request, response)
    return {"ok": True}


@api.post("/login")
def log_in(req: Login, request: Request, response: Response):
    _own_site(request)
    guard.count("login", request)
    with db() as con:
        row = con.execute("SELECT id, password FROM accounts WHERE email=?", (req.email.strip().lower(),)).fetchone()
    if not _matches(req.password, row["password"] if row else _NOBODY) or not row:
        raise HTTPException(401, WRONG)
    _start(row["id"], request, response)
    return {"ok": True}


@api.post("/logout")
def log_out(response: Response):
    with db() as con:
        con.execute("DELETE FROM logins WHERE id=?", (_hash(_cookie.get()),))
    response.delete_cookie(COOKIE)
    return {"ok": True}


def forget(user: str, response: Response) -> None:
    from . import care  # care uses this module too
    account = user.removeprefix(ACCOUNT)
    care.forget(THERAPIST + account)
    with db() as con:
        con.execute("DELETE FROM logins WHERE account=?", (account,))
        con.execute("DELETE FROM accounts WHERE id=?", (account,))
    response.delete_cookie(COOKIE)
