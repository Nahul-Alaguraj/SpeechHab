"""Storage. Holds results and accounts, never audio recordings of practice.

SQLite file by default. Set DATABASE_URL to use Postgres, for hosts whose disk is wiped on restart.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from .content import DATA

DB_PATH = Path(os.getenv("SPEECHHAB_DB", DATA / "speechhab.db"))
DATABASE_URL = os.getenv("DATABASE_URL", "")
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
CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, email TEXT UNIQUE, name TEXT, password TEXT, created REAL);
CREATE TABLE IF NOT EXISTS prefs (user TEXT PRIMARY KEY, langs TEXT, minutes INTEGER);
CREATE TABLE IF NOT EXISTS logins (id TEXT PRIMARY KEY, account TEXT, expires REAL);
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


# ---------------------------------------------------------------- Postgres, behind the same small interface
class _Row(dict):
    """Read a column by name or by position, like sqlite3.Row."""

    def __getitem__(self, key):
        return list(self.values())[key] if isinstance(key, int) else super().__getitem__(key)


def _to_postgres(sql: str) -> str:
    sql = re.sub(r"\buser\b", '"user"', sql)  # unquoted, Postgres reads this as the name of the database login
    return sql.replace("?", "%s")


class _Postgres:
    def __init__(self, con):
        self._con, self.commit, self.rollback = con, con.commit, con.rollback

    def execute(self, sql: str, args=()):
        return self._con.execute(_to_postgres(sql), args)


_pool, _pool_lock = None, threading.Lock()


def _postgres_pool():
    global _pool
    with _pool_lock:
        if _pool is None:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool

            def row(cursor):
                make = dict_row(cursor)
                return lambda values: _Row(make(values))

            pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=8, kwargs={"row_factory": row}, open=True,
                                  check=ConnectionPool.check_connection)  # a restarted database must not break the app
            schema = re.sub(r"\bREAL\b", "DOUBLE PRECISION", _SCHEMA.replace("id INTEGER PRIMARY KEY,", "id BIGSERIAL PRIMARY KEY,"))
            schema = schema.replace("sounds TEXT);\nCREATE TABLE IF NOT EXISTS voices",
                                    "sounds TEXT, session TEXT, kind TEXT, mock INTEGER);\nCREATE TABLE IF NOT EXISTS voices")
            with pool.connection() as con:
                con.execute("SELECT pg_advisory_xact_lock(7001)")  # two copies starting together must not both create tables
                con.execute(_to_postgres(schema))
            _pool = pool
    return _pool


def lock(con) -> None:
    """Hold others back until this transaction ends."""
    con.execute("SELECT pg_advisory_xact_lock(7002)" if DATABASE_URL else "BEGIN IMMEDIATE")


def put(con, table: str, keys: str, **row) -> None:
    """Insert, or replace the row with the same keys. Names always come from our own code, never from a request."""
    rest = [c for c in row if c not in keys.split(",")]
    con.execute(f"INSERT INTO {table} ({','.join(row)}) VALUES ({','.join('?' * len(row))}) "
                f"ON CONFLICT ({keys}) DO UPDATE SET {','.join(f'{c}=excluded.{c}' for c in rest)}", list(row.values()))


@contextmanager
def db():
    if DATABASE_URL:
        with _postgres_pool().connection() as con:  # commits at the end, or undoes everything after an error
            yield _Postgres(con)
        return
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


PERSONAL = ("attempts", "summaries", "checkins", "picks", "lines", "lessons", "feels", "voices", "prefs")
ONE_PER_SESSION = ("lessons", "feels")


def add(table: str, **row) -> None:
    """Add one result now. `table` and the column names always come from our own code, never from a request."""
    row = {**row, "ts": time.time()}
    with db() as con:
        if table in ONE_PER_SESSION:
            put(con, table, "user,lang,session", **row)
        else:
            con.execute(f"INSERT INTO {table} ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))


def rows(table: str, user: str, lang: str, mock: bool) -> list[dict]:
    """Oldest first."""
    with db() as con:
        found = con.execute(f"SELECT * FROM {table} WHERE user=? AND lang=? AND mock=? ORDER BY ts", (user, lang, int(mock)))
        return [dict(r) for r in found]


def save_checkin(user: str, lang: str, session: str, mock: bool, skipped: list[str], done: bool) -> None:
    with db() as con:
        put(con, "checkins", "user,lang,session,mock", user=user, lang=lang, session=session, mock=int(mock),
            skipped=",".join(skipped), done=int(done), ts=time.time())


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
