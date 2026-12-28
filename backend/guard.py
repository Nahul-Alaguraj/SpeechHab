"""Cost guard: daily caps on paid Sarvam calls, per visitor and for everyone together.

Change a cap with an environment variable: SPEECHHAB_CAP_ATTEMPT="3,1500" means 3 a day per visitor
and 1500 a day in total. Reaching a cap sends the app to demo mode, not to an error page.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import time

from fastapi import HTTPException, Request

from . import sarvam_client as sarvam
from .storage import day_of, db, lock

DEFAULTS = {"attempt": (150, 1500), "tts": (150, 1500), "report": (8, 150), "sentences": (10, 150), "voice": (3, 20),
            "link": (40, 1000), "login": (40, 5000), "signup": (10, 500)}
LIMIT_MESSAGE = ("Today's free practice limit is reached. You can keep exploring in demo mode, "
                 "where voices and attempts are simulated. Your saved results are safe.")

OTHER_LIMIT = "Today's limit for this is reached. It opens again tomorrow. You can keep practising."


def caps(kind: str) -> tuple[int, int]:
    raw = os.getenv(f"SPEECHHAB_CAP_{kind.upper()}")
    if not raw:
        return DEFAULTS[kind]
    each, total = raw.split(",")
    return int(each), int(total)


def _address(request: Request) -> str:
    # Set SPEECHHAB_IP_HEADER only to a header your host overwrites itself. Others can be faked by the visitor.
    header = os.getenv("SPEECHHAB_IP_HEADER")
    return (header and request.headers.get(header)) or (request.client.host if request.client else "unknown")


def _who(con, request: Request, day: str) -> str:
    """A code that changes daily, so addresses are never stored."""
    con.execute("INSERT INTO meta VALUES ('salt', ?) ON CONFLICT DO NOTHING", (secrets.token_hex(16),))
    salt = con.execute("SELECT value FROM meta WHERE key='salt'").fetchone()[0]
    return hashlib.sha256(f"{salt}|{day}|{_address(request)}".encode()).hexdigest()[:24]


def _used(con, day: str, who: str, kind: str) -> int:
    row = con.execute("SELECT n FROM usage WHERE day=? AND who=? AND kind=?", (day, who, kind)).fetchone()
    return row[0] if row else 0


def is_over(kind: str, request: Request) -> bool:
    day, (each, total) = day_of(time.time()), caps(kind)
    with db() as con:
        return _used(con, day, _who(con, request, day), kind) >= each or _used(con, day, "ALL", kind) >= total


def spend(kind: str, request: Request) -> None:
    """Count one paid call, or stop with a friendly 429. Free in demo mode."""
    if not sarvam.is_mock():
        count(kind, request)


def count(kind: str, request: Request) -> None:
    """The same limit for things that cost nothing but should not be tried endlessly, such as invite codes."""
    day, (each, total) = day_of(time.time()), caps(kind)
    with db() as con:
        who = _who(con, request, day)
        con.commit()
        lock(con)  # check and count together, so parallel requests cannot slip past
        if _used(con, day, who, kind) >= each or _used(con, day, "ALL", kind) >= total:
            con.rollback()
            # Only a cap on attempts changes the whole app. Without a new summary or voice, practice still works.
            raise HTTPException(429, {"code": "demo", "message": LIMIT_MESSAGE} if kind == "attempt"
                                else {"code": "limit", "message": OTHER_LIMIT})
        for name in (who, "ALL"):
            con.execute("INSERT INTO usage VALUES (?,?,?,1) ON CONFLICT(day, who, kind) DO UPDATE SET n = usage.n + 1",
                        (day, name, kind))
        con.execute("DELETE FROM usage WHERE day < ?", (day_of(time.time() - 3 * 86400),))
