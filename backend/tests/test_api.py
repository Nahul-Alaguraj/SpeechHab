"""The whole loop in demo mode, on a temporary database: check-in -> profile -> personalised session."""
import re

import pytest
from fastapi.testclient import TestClient

from backend import main, storage


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test.db")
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


def test_a_check_in_can_be_left_and_finished_later(client):
    q = {"lang": "hi-IN", "user": "u"}
    step = lambda skip="", session="c1": client.get("/api/checkin/next", params={**q, "session": session, "skip": skip}).json()
    profile = lambda: client.get("/api/profile", params=q).json()
    first = step()["word"]
    assert not profile()["checked_in"] and profile()["checkin_open"] is None  # opened, but nothing said yet
    attempt(client, first, "right")
    skipped = step()["word"]["id"]
    third = step(skipped)["word"]["id"]
    now = profile()
    assert not now["checked_in"] and now["checkin_open"] == {"session": "c1", "skipped": [skipped]}
    resumed = step(skipped)
    assert resumed["word"]["id"] == third and resumed["step"] == 3
    while w := step(skipped)["word"]:
        attempt(client, w, "right")
    assert profile()["checked_in"] and profile()["checkin_open"] is None
    step(session="c2")  # starting another one never takes the finished one away
    assert profile()["checked_in"]
    client.delete("/api/my-data", params={"user": "u"})
    assert not profile()["checked_in"]


def test_users_do_not_share_a_profile(client):
    word = main.WORDS["hi-phal"]
    attempt(client, word, "wrong", user="a")
    assert client.get("/api/profile", params={"lang": "hi-IN", "user": "b"}).json()["attempts"] == 0


def test_unusable_attempt_is_not_stored(client, monkeypatch):
    monkeypatch.setattr(main, "_mutate", lambda word, lang: "")
    assert not attempt(client, main.WORDS["hi-phal"], "wrong")["usable"]
    assert client.get("/api/progress", params={"lang": "hi-IN", "user": "u"}).json()["attempts"] == 0


@pytest.mark.parametrize("lang", list(main.CONTENT))
def test_every_language_has_the_whole_loop(client, lang):
    q = {"lang": lang, "user": "u"}
    word = client.get("/api/checkin/next", params={**q, "session": "x"}).json()["word"]
    assert word["lang"] == lang
    assert len(client.get("/api/session", params={**q, "n": 4}).json()["items"]) == 4
    assert client.get("/api/pairs", params=q).json()
    assert client.get("/api/profile", params=q).json()["chart"]


def test_every_simulated_error_is_flagged(client):
    for w in main.WORDS.values():
        r = client.post("/api/attempt", data={"word_id": w["id"], "lang": w["lang"], "mock": "wrong"}).json()
        assert not r["perfect"], w["id"]


# ------------------------------------------------------------ letters, sample data, one-sound practice
def test_attempt_points_at_the_letter_that_was_off(client):
    letters = attempt(client, main.WORDS["hi-phal"], "wrong")["letters"]
    assert [g["text"] for g in letters] == ["फ", "ल"]
    assert not letters[0]["ok"] and letters[0]["problem"]["letter"] == "फ" and letters[1]["ok"]


def test_practise_one_sound(client):
    s = client.get("/api/session", params={"lang": "hi-IN", "sound": "ʃ", "n": 4}).json()
    target = [i for i in s["items"] if i["kind"] == "target"]
    assert len(target) == 3 and all("ʃ" in i["sounds"] for i in target) and s["focus"] == ["श"]
    assert client.get("/api/session", params={"lang": "hi-IN", "sound": "nope"}).status_code == 404


@pytest.mark.parametrize("lang", list(main.CONTENT))
def test_sample_data_shows_progress_and_is_read_only(client, lang):
    p = client.get("/api/progress", params={"lang": lang, "user": "sample"}).json()
    assert p["sample"] and len(p["daily"]) == 8 and p["compare"]
    assert any(c["now"] > c["before"] for c in p["compare"])
    word = main.CONTENT[lang]["words"][0]
    r = client.post("/api/attempt", data={"word_id": word["id"], "lang": lang, "user": "sample"})
    assert r.status_code == 400


# ------------------------------------------------------------ family voice and privacy
def save_voice(client, consent="yes", user="u"):
    return client.post("/api/family-voice", files={"audio": ("a.wav", b"RIFF")},
                       data={"name": "Amma", "lang": "ta-IN", "user": user, "consent": consent})


def test_family_voice_needs_consent(client):
    assert save_voice(client, consent="no").status_code == 400
    assert client.get("/api/family-voice", params={"user": "u"}).json() == []


def test_voice_belongs_to_its_user(client):
    voice = save_voice(client).json()["voice_id"]
    say = {"text": "அம்மா", "lang": "ta-IN", "voice_id": voice}
    assert client.post("/api/tts", json={**say, "user": "someone-else"}).status_code == 404
    assert client.post("/api/tts", json={**say, "user": "u"}).status_code == 200
    assert client.delete(f"/api/family-voice/{voice}", params={"user": "someone-else"}).status_code == 404
    assert client.delete(f"/api/family-voice/{voice}", params={"user": "u"}).status_code == 200
    assert client.get("/api/family-voice", params={"user": "u"}).json() == []


def test_delete_all_my_data(client):
    save_voice(client)
    attempt(client, main.WORDS["hi-phal"], "right")
    attempt(client, main.WORDS["hi-phal"], "right", user="other")
    assert client.delete("/api/my-data", params={"user": "u"}).status_code == 200
    q = {"lang": "hi-IN"}
    assert client.get("/api/progress", params={**q, "user": "u"}).json()["attempts"] == 0
    assert client.get("/api/family-voice", params={"user": "u"}).json() == []
    assert client.get("/api/progress", params={**q, "user": "other"}).json()["attempts"] == 1


def test_offline_shell_lists_every_app_script(client):
    """The service worker saves these on the first visit. One wrong path would stop it installing."""
    shell = re.findall(r'"(/[^"]*)"', re.search(r"const SHELL = \[(.*?)\]", (main.ROOT / "frontend/sw.js").read_text("utf-8"))[1])
    assert all(client.get(path).status_code == 200 for path in shell)
    scripts = {f"/js/{p.name}" for p in (main.ROOT / "frontend/js").glob("*.js")} - {"/js/report.js", "/js/therapist.js", "/js/account.js", "/js/landing.js"}
    assert scripts <= set(shell)


def test_family_summary_works_when_then_and_now_can_be_compared(client):
    for lang in ("hi-IN", "ta-IN", "te-IN", "kn-IN", "ml-IN", "mr-IN", "en-IN"):
        reply = client.post("/api/report", json={"user": "sample", "lang": lang, "report_language": "English"})
        assert reply.status_code == 200 and reply.json()["text"], lang
