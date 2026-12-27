"""SQLite storage. Holds results only, never audio recordings of practice."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from .content import DATA

DB_PATH = Path(os.getenv("SPEECHHAB_DB", DATA / "speechhab.db"))
IST = 5.5 * 3600  # days are counted in Indian time wherever the server runs

_SCHEMA = """
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY, user TEXT, lang TEXT, word_id TEXT, ts REAL,
    accuracy REAL, perfect INTEGER, cue_level INTEGER, sounds TEXT);
CREATE TABLE IF NOT EXISTS voices (user TEXT, lang TEXT, name TEXT, voice_id TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS summaries (user TEXT, lang TEXT, text TEXT, ts REAL, PRIMARY KEY (user, lang));
CREATE TABLE IF NOT EXISTS sentences (id TEXT PRIMARY KEY, lang TEXT, sounds TEXT, body TEXT);
CREATE TABLE IF NOT EXISTS usage (day TEXT, who TEXT, kind TEXT, n INTEGER, PRIMARY KEY (day, who, kind));
CREATE TABLE IF NOT EXISTS checkins (
    user TEXT, lang TEXT, session TEXT, mock INTEGER, skipped TEXT, done INTEGER, ts REAL,
    PRIMARY KEY (user, lang, session, mock));
CREATE TABLE IF NOT EXISTS picks (user TEXT, lang TEXT, session TEXT, word_id TEXT, correct INTEGER, spoken INTEGER, ts REAL, mock INTEGER);
CREATE TABLE IF NOT EXISTS lines (user TEXT, lang TEXT, session TEXT, kind TEXT, line TEXT, pace REAL, ts REAL, mock INTEGER);
CREATE TABLE IF NOT EXISTS lessons (user TEXT, lang TEXT, session TEXT, unit TEXT, step TEXT, ts REAL, mock INTEGER,
    PRIMARY KEY (user, lang, session));
CREATE TABLE IF NOT EXISTS feels (user TEXT, lang TEXT, session TEXT, score INTEGER, note TEXT, ts REAL, mock INTEGER,
    PRIMARY KEY (user, lang, session));
CREATE TABLE IF NOT EXISTS shares (id TEXT PRIMARY KEY, user TEXT, lang TEXT, expires REAL, created REAL);
CREATE TABLE IF NOT EXISTS care (
    id TEXT PRIMARY KEY, user TEXT, lang TEXT, code TEXT, status TEXT, expires REAL, therapist TEXT, name TEXT,
    label TEXT, private TEXT, units TEXT, sessions INTEGER, note TEXT, planned REAL);
CREATE TABLE IF NOT EXISTS care_log (therapist TEXT, link TEXT, action TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def day_of(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts + IST))


_ready: set[Path] = set()


def _prepare(con: sqlite3.Connection) -> None:
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(_SCHEMA)
    have = {r["name"] for r in con.execute("PRAGMA table_info(attempts)")}
    for col, kind in (("session", "TEXT"), ("kind", "TEXT"), ("mock", "INTEGER")):
        if col not in have:  # databases made by an older version
            con.execute(f"ALTER TABLE attempts ADD COLUMN {col} {kind}")


@contextmanager
def db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        if DB_PATH not in _ready:
            _prepare(con)
            _ready.add(DB_PATH)
        yield con
        con.commit()
    finally:
        con.close()


def load_attempts(user: str, lang: str, mock: bool) -> list[dict]:
    """Oldest first. Simulated attempts never mix with real ones."""
    with db() as con:
        rows = con.execute("SELECT * FROM attempts WHERE user=? AND lang=? AND COALESCE(mock, 0)=? ORDER BY ts",
                           (user, lang, int(mock))).fetchall()
    return [{**dict(r), "sounds": json.loads(r["sounds"]), "session": r["session"] or day_of(r["ts"])} for r in rows]


PERSONAL = ("attempts", "summaries", "checkins", "picks", "lines", "lessons", "feels", "voices")


def add(table: str, **row) -> None:
    """Add one result now. `table` and the column names always come from our own code, never from a request."""
    row = {**row, "ts": time.time()}
    with db() as con:
        con.execute(f"INSERT OR REPLACE INTO {table} ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))


def rows(table: str, user: str, lang: str, mock: bool) -> list[dict]:
    """Oldest first."""
    with db() as con:
        found = con.execute(f"SELECT * FROM {table} WHERE user=? AND lang=? AND mock=? ORDER BY ts", (user, lang, int(mock)))
        return [dict(r) for r in found]


def save_checkin(user: str, lang: str, session: str, mock: bool, skipped: list[str], done: bool) -> None:
    with db() as con:
        con.execute("INSERT OR REPLACE INTO checkins VALUES (?,?,?,?,?,?,?)",
                    (user, lang, session, int(mock), ",".join(skipped), int(done), time.time()))


def load_checkins(user: str, lang: str, mock: bool) -> list[dict]:
    """Newest first."""
    with db() as con:
        rows = con.execute("SELECT session, skipped, done, ts FROM checkins WHERE user=? AND lang=? AND mock=? ORDER BY ts DESC",
                           (user, lang, int(mock))).fetchall()
    return [{**dict(r), "skipped": [w for w in r["skipped"].split(",") if w], "done": bool(r["done"])} for r in rows]


def save_attempt(user: str, lang: str, word_id: str, result: dict, cue_level: int, session: str, kind: str) -> None:
    with db() as con:
        con.execute("INSERT INTO attempts (user,lang,word_id,ts,accuracy,perfect,cue_level,sounds,session,kind,mock) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (user, lang, word_id, time.time(), result["accuracy"], int(result["perfect"]), cue_level,
                     json.dumps(result["sounds"], ensure_ascii=False), session or None, kind, int(result["mock"])))
