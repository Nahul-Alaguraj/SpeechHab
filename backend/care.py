"""Letting other people see progress: read-only share links, and therapists the person has said yes to.

A person is a signed-in account, or a device whose random id is its key (see auth.py).
Neither id is ever given to anyone else: links and therapists use tokens of their own.
"""
from __future__ import annotations

import hashlib
import secrets
import time
from collections.abc import Callable

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import guard, sample
from .auth import Therapist, User
from .content import CONTENT
from .storage import db

SHARE_DAYS = 30
INVITE_HOURS = 24
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I/L, which are easy to mix up
DEMO = "demo"  # the public therapist demo: made-up people, read only
DEMO_PEOPLE = [("demo-1", "Asha (demo)", 7, 0), ("demo-2", "Ravi (demo)", 11, 2), ("demo-3", "Meena (demo)", 23, 9)]  # id, name, seed, days since


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _one(sql: str, *args) -> dict | None:
    with db() as con:
        row = con.execute(sql, args).fetchone()
    return dict(row) if row else None


def _all(sql: str, *args) -> list[dict]:
    with db() as con:
        return [dict(r) for r in con.execute(sql, args).fetchall()]


def _run(sql: str, *args) -> int:
    with db() as con:
        return con.execute(sql, args).rowcount


def _log(therapist: str, link: str, action: str) -> None:
    _run("INSERT INTO care_log VALUES (?,?,?,?)", therapist, link, action, time.time())


class Mine(BaseModel):
    user: User = Field(min_length=8, max_length=64)
    lang: str


class Join(BaseModel):
    therapist: Therapist = Field(min_length=16, max_length=64)
    name: str = Field(min_length=1, max_length=60)
    code: str = Field(min_length=8, max_length=12)


class Answer(BaseModel):
    user: User
    yes: bool


class Plan(BaseModel):
    therapist: Therapist
    units: list[str] = Field([], max_length=3)
    sessions: int = Field(3, ge=1, le=7)
    note: str = Field("", max_length=300)


class Private(BaseModel):
    therapist: Therapist
    label: str = Field("", max_length=60)
    private: str = Field("", max_length=1000)


def forget(user: str) -> None:
    with db() as con:
        con.execute("DELETE FROM shares WHERE user=?", (user,))
        con.execute("DELETE FROM care_log WHERE link IN (SELECT id FROM care WHERE user=? OR therapist=?)", (user, user))
        con.execute("DELETE FROM care WHERE user=? OR therapist=?", (user, user))


def for_person(user: str, lang: str) -> dict:
    """What the person sees on Today: open requests, and the latest plan from a therapist they approved."""
    asks = _all("SELECT id, name FROM care WHERE user=? AND lang=? AND status='asked'", user, lang)
    plan = _one("SELECT name, units, sessions, note FROM care WHERE user=? AND lang=? AND status='active' AND planned IS NOT NULL "
                "ORDER BY planned DESC", user, lang)
    return {"requests": asks, "plan": {**plan, "units": [u for u in plan["units"].split(",") if u]} if plan else None}


def build(view: Callable[[str, str], dict], demo_view: Callable[[str, int, int], dict]) -> APIRouter:
    """`view(user, lang)` returns the read-only results of one person."""
    api = APIRouter(prefix="/api")

    def person(user: str) -> str:
        if user == sample.USER:
            raise HTTPException(400, "Demo data cannot be shared.")
        return user

    def known(lang: str) -> dict:
        if lang not in CONTENT:
            raise HTTPException(404, "unknown language")
        return CONTENT[lang]

    # -------------------------------------------------------- share links
    @api.post("/shares")
    def share(req: Mine, request: Request):
        known(req.lang)
        guard.count("link", request)
        token = secrets.token_urlsafe(24)
        _run("INSERT INTO shares VALUES (?,?,?,?,?)", _hash(token), person(req.user), req.lang, time.time() + SHARE_DAYS * 86400, time.time())
        return {"token": token, "days": SHARE_DAYS}

    @api.get("/shared/{token}")
    def shared(token: str):
        row = _one("SELECT user, lang FROM shares WHERE id=? AND expires>?", _hash(token), time.time())
        if not row:
            raise HTTPException(404, "This link has expired or was turned off.")
        return {"lang": row["lang"], **view(row["user"], row["lang"])}

    # -------------------------------------------------------- the person decides
    @api.get("/people")
    def people(user: User, lang: str):
        return {"shares": _all("SELECT id, created, expires FROM shares WHERE user=? AND lang=? AND expires>? ORDER BY created DESC", user, lang, time.time()),
                "therapists": _all("SELECT id, name, status FROM care WHERE user=? AND lang=? AND status IN ('asked','active')", user, lang)}

    @api.delete("/shares/{share_id}")
    def unshare(share_id: str, user: User):
        if not _run("DELETE FROM shares WHERE id=? AND user=?", share_id, user):
            raise HTTPException(404, "unknown link")
        return {"ok": True}

    @api.post("/invites")
    def invite(req: Mine, request: Request):
        known(req.lang)
        guard.count("link", request)
        code = "".join(secrets.choice(LETTERS) for _ in range(8))
        with db() as con:  # one open code at a time
            con.execute("DELETE FROM care WHERE user=? AND lang=? AND status='invited'", (person(req.user), req.lang))
            con.execute("INSERT INTO care (id,user,lang,code,status,expires) VALUES (?,?,?,?,'invited',?)",
                        (secrets.token_hex(12), req.user, req.lang, _hash(code), time.time() + INVITE_HOURS * 3600))
        return {"code": f"{code[:4]}-{code[4:]}", "hours": INVITE_HOURS}

    @api.post("/care/{link}/answer")
    def answer(link: str, req: Answer):
        done = (_run("UPDATE care SET status='active' WHERE id=? AND user=? AND status='asked'", link, req.user) if req.yes
                else _run("DELETE FROM care WHERE id=? AND user=? AND status IN ('asked','active')", link, req.user))
        if not done:
            raise HTTPException(404, "unknown request")
        return {"ok": True}

    # -------------------------------------------------------- the therapist
    def linked(therapist: str, link: str) -> dict:
        row = _one("SELECT * FROM care WHERE id=? AND therapist=? AND status='active'", link, therapist)
        if not row:
            raise HTTPException(404, "You do not have access to this person.")
        return row

    @api.post("/therapist/join")
    def join(req: Join, request: Request):
        guard.count("link", request)
        code = req.code.upper().replace("-", "").replace(" ", "")
        if not _run("UPDATE care SET therapist=?, name=?, status='asked', code=NULL WHERE code=? AND status='invited' AND expires>? AND user<>?",
                    req.therapist, req.name.strip(), _hash(code), time.time(), req.therapist):
            raise HTTPException(404, "That code did not work. It may be mistyped, used already, or older than a day.")
        return {"ok": True}

    def row_for(link: str, label: str, status: str, lang: str, seen: dict | None, sessions: int) -> dict:
        now, log = time.time(), (seen or {}).get("sessions", [])
        return {"id": link, "label": label, "status": status, "language": CONTENT[lang]["label"], "target": sessions,
                "last": log[0]["ts"] if log else None, "this_week": sum(s["ts"] > now - 7 * 86400 for s in log)}

    @api.get("/therapist/people")
    def caseload(therapist: Therapist):
        if therapist == DEMO:
            return [row_for(i, name, "active", "hi-IN", demo_view("hi-IN", seed, ago)["progress"], 3) for i, name, seed, ago in DEMO_PEOPLE]
        rows = _all("SELECT * FROM care WHERE therapist=? AND status IN ('asked','active')", therapist)
        return [row_for(r["id"], r["label"] or f"Person {i}", r["status"], r["lang"],
                        view(r["user"], r["lang"])["progress"] if r["status"] == "active" else None, r["sessions"] or 3)
                for i, r in enumerate(rows, 1)]

    @api.get("/therapist/people/{link}")
    def one_person(link: str, therapist: Therapist):
        if therapist == DEMO:
            found = next((d for d in DEMO_PEOPLE if d[0] == link), None)
            if not found:
                raise HTTPException(404, "You do not have access to this person.")
            return {"id": link, "label": found[1], "lang": "hi-IN", "plan": {"units": ["aspiration"], "sessions": 3, "note": "Short sessions. Rest whenever you like."},
                    "private": "", **demo_view("hi-IN", *found[2:])}
        r = linked(therapist, link)
        _log(therapist, link, "view")
        return {"id": link, "label": r["label"] or "", "lang": r["lang"], "private": r["private"] or "",
                "plan": {"units": [u for u in (r["units"] or "").split(",") if u], "sessions": r["sessions"] or 3, "note": r["note"] or ""},
                **view(r["user"], r["lang"])}

    @api.post("/therapist/people/{link}/plan")
    def assign(link: str, req: Plan):
        r = linked(req.therapist, link)
        if not set(req.units) <= {p["id"] for p in known(r["lang"])["patterns"]}:
            raise HTTPException(400, "We have no practice words for one of those sounds.")
        _run("UPDATE care SET units=?, sessions=?, note=?, planned=? WHERE id=?", ",".join(req.units), req.sessions, req.note.strip(), time.time(), link)
        _log(req.therapist, link, "plan")
        return {"ok": True}

    @api.post("/therapist/people/{link}/notes")
    def notes(link: str, req: Private):
        linked(req.therapist, link)
        _run("UPDATE care SET label=?, private=? WHERE id=?", req.label.strip(), req.private.strip(), link)
        _log(req.therapist, link, "notes")
        return {"ok": True}

    return api
