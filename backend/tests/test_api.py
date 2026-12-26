"""The whole loop in demo mode, on a temporary database: check-in -> profile -> personalised session."""
import pytest
from fastapi.testclient import TestClient

from backend import main


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    return TestClient(main.app)


def attempt(client, word, mock, session="c1", kind="checkin", user="u"):
    r = client.post("/api/attempt", data={"word_id": word["id"], "lang": "hi-IN", "user": user, "mock": mock,
                                          "session": session, "kind": kind})
    assert r.status_code == 200
    return r.json()


def test_checkin_to_personalised_session(client):
    q = {"lang": "hi-IN", "user": "u", "session": "c1"}
    asked = 0
    while (nxt := client.get("/api/checkin/next", params=q).json())["word"]:
        w = nxt["word"]
        attempt(client, w, "wrong" if w["focus"] == "pʰ" else "right")
        asked += 1
        assert asked <= nxt["most"]
    assert asked == len(main.CONTENT["hi-IN"]["checkin"]) + 2

    p = client.get("/api/profile", params={"lang": "hi-IN", "user": "u"}).json()
    assert p["checked_in"]
    worst = p["sounds"][0]
    assert (worst["sound"], worst["letter"], worst["heard_letter"], worst["n"]) == ("pʰ", "फ", "प", 3)

    s = client.get("/api/session", params={"lang": "hi-IN", "user": "u", "n": 4}).json()
    assert s["personalised"] and "pʰ" in s["items"][0]["sounds"]


def test_users_do_not_share_a_profile(client):
    word = main.WORDS["hi-phal"]
    attempt(client, word, "wrong", user="a")
    assert client.get("/api/profile", params={"lang": "hi-IN", "user": "b"}).json()["attempts"] == 0


def test_unusable_attempt_is_not_stored(client, monkeypatch):
    monkeypatch.setattr(main, "_mutate", lambda word, lang: "")
    assert not attempt(client, main.WORDS["hi-phal"], "wrong")["usable"]
    assert client.get("/api/progress", params={"lang": "hi-IN", "user": "u"}).json()["attempts"] == 0


def test_languages_without_checkin_still_get_a_session(client):
    assert client.get("/api/checkin/next", params={"lang": "ta-IN", "session": "x"}).status_code == 404
    assert len(client.get("/api/session", params={"lang": "ta-IN", "n": 4}).json()["items"]) == 4


def test_every_simulated_error_is_flagged(client):
    for w in main.WORDS.values():
        r = client.post("/api/attempt", data={"word_id": w["id"], "lang": w["lang"], "mock": "wrong"}).json()
        assert not r["perfect"], w["id"]
