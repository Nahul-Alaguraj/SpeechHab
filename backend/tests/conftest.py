"""Tests use a temporary SQLite file. Set TEST_DATABASE_URL to run the same tests on an empty Postgres database."""
import os

import pytest

from backend import storage

URL = os.getenv("TEST_DATABASE_URL", "")


@pytest.fixture(autouse=True)
def database(monkeypatch):
    monkeypatch.setattr(storage, "DATABASE_URL", URL)  # never the real one, whatever .env says
    if URL:
        with storage.db() as con:
            for (name,) in [tuple(r.values()) for r in con.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'").fetchall()]:
                con.execute(f"TRUNCATE {name}")
