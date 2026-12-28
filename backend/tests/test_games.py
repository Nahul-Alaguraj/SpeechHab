"""The learning path, points and speaking games: rules first, then the API in demo mode."""
import random

import pytest

from backend import games, main, path
from backend.tests.test_api import attempt, client  # noqa: F401  (client is a fixture)

LANGS = list(main.CONTENT)
Q = {"lang": "hi-IN", "user": "u"}


def event(session, ts, kind="practice", accuracy=1.0):
    return {"session": session, "ts": ts, "kind": kind, "accuracy": accuracy}


def pattern(**kw):
    return {"id": "p", "label": "P", "example": "", "status": "unknown", "accuracy": None, "n": 0, **kw}


# ------------------------------------------------------------ path, points, levels
def test_points_reward_effort_and_never_accuracy():
    good, bad = [event("a", i, accuracy=1.0) for i in range(4)], [event("a", i, accuracy=0.0) for i in range(4)]
    assert path.xp(good, []) == path.xp(bad, []) == 4 * path.XP_TRY


def test_weakest_pattern_comes_first_and_uncertain_ones_after():
    profile = {"patterns": [pattern(id="a", status="clear", accuracy=0.9, n=9), pattern(id="b", status="unsure", n=9),
                            pattern(id="c", status="needs_work", accuracy=0.5, n=9)]}
    assert [u["id"] for u in path.build_units(profile, [], [])] == ["c", "b", "a"]


def test_next_step_opens_when_the_last_one_is_finished():
    pairs = [{"pattern": "p", "tts_verified": True}]
    states = lambda lessons: [s["state"] for s in path.build_units({"patterns": [pattern()]}, pairs, lessons)[0]["steps"]]
    assert states([]) == ["next", "later", "later", "later"]
    assert states([{"unit": "p", "step": "listen"}]) == ["done", "next", "later", "later"]
    assert [s["id"] for s in path.build_units({"patterns": [pattern()]}, [], [])[0]["steps"]][0] == "words"


def test_levels_need_lessons_and_enough_tries():
    assert path.level(0, pattern(accuracy=1.0, n=3)) == 1
    assert path.level(5, pattern()) == 3
    assert path.level(5, pattern(accuracy=0.8, n=12)) == 5


def test_long_breaks_do_not_count_as_practice_time():
    log = path.sessions([event("a", 0), event("a", 20), event("a", 4000)], [{"session": "a", "score": 4, "note": "ok"}])
    assert log[0]["seconds"] == path.FIRST_TRY + 20 + path.LONGEST_GAP and log[0]["feel"] == 4


# ------------------------------------------------------------ game rules
@pytest.mark.parametrize("lang", LANGS)
def test_pick_rounds_have_one_target_and_a_clearly_different_word(lang):
    cfg = main.CONTENT[lang]
    for r in games.pick_rounds(main.WORDS, lang, cfg["pairs"], {"patterns": []}, 6, rng=random.Random(1)):
        ids = [w["id"] for w in r["words"]]
        assert len(set(ids)) == 3 and r["target"] in ids and all(w["audio"] for w in r["words"])
        pair = next(p["words"] for p in cfg["pairs"] if p["tts_verified"] and set(p["words"]) <= set(ids))
        assert r["target"] in pair


def test_closest_word_wins_and_noise_matches_nothing():
    words = [main.WORDS[w] for w in ("hi-phal", "hi-pal", "hi-kitab")]
    assert games.closest("पल", words, "hi-phal", "hi-IN")["id"] == "hi-pal"
    assert games.closest("नमस्ते", words, "hi-phal", "hi-IN") is None
    assert games.closest("", words, "hi-phal", "hi-IN") is None


def test_pace_needs_enough_words_and_a_personal_baseline():
    words = [{"start": i, "end": i + 0.5} for i in range(4)]
    assert games.pace(words) == round(60 * 4 / 3.5) and games.pace(words[:2]) is None
    assert games.usual([90, 100]) is None and games.usual([80, 90, 100, 110, None, 120]) == 100


@pytest.mark.parametrize("lang", LANGS)
def test_every_script_line_is_short_and_in_the_right_script(lang):
    from backend.phonemes import script_name
    import unicodedata
    for line in games.show_lines(main.CONTENT[lang], lang):
        assert 2 <= len(games.clean_words(line["text"], lang)) <= 8
        assert all(unicodedata.name(c).startswith(script_name(lang)) for c in line["text"] if unicodedata.category(c)[0] in "LM")


# ------------------------------------------------------------ API
def hear(client, mock, session="g1"):
    return client.post("/api/pick/hear", data={**Q, "session": session, "target": "hi-phal", "choices": "hi-phal,hi-pal,hi-kitab", "mock": mock}).json()


def test_pick_and_say_settles_both_when_the_target_is_said(client):  # noqa: F811
    r = hear(client, "right")
    assert not r["ask"] and r["perfect"]
    assert client.get("/api/path", params=Q).json()["xp"] == path.XP_TRY  # one try, not two


def test_pick_and_say_asks_before_blaming_anyone(client):  # noqa: F811
    r = hear(client, "wrong")
    assert r["ask"] and r["word"] == "hi-pal"
    assert client.get("/api/profile", params=Q).json()["attempts"] == 0  # nothing is stored until we know
    body = {**Q, "session": "g1", "target": "hi-phal", "heard": r["heard"]}
    misheard = client.post("/api/pick/meant", json={**body, "meant": "hi-pal"}).json()
    assert not misheard["right"] and misheard["perfect"]
    unclear = client.post("/api/pick/meant", json={**body, "meant": "hi-phal"}).json()
    assert unclear["right"] and not unclear["perfect"]


def test_tapping_is_practice_too_but_never_a_sound_result(client):  # noqa: F811
    client.post("/api/pick/meant", json={**Q, "session": "t", "target": "hi-phal", "meant": "hi-phal"})
    assert client.get("/api/path", params=Q).json()["xp"] == path.XP_TRY
    assert client.get("/api/profile", params=Q).json()["attempts"] == 0


def test_another_name_for_a_picture_is_not_a_mistake(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(main, "_mutate", lambda word, lang: "किताब")
    r = client.post("/api/attempt", data={**Q, "word_id": "hi-billi", "mock": "wrong", "kind": "name"}).json()
    assert not r["usable"] and client.get("/api/profile", params=Q).json()["attempts"] == 0


@pytest.mark.parametrize("lang", LANGS)
def test_name_it_only_uses_words_with_a_clear_picture(client, lang):  # noqa: F811
    items = client.get("/api/session", params={"lang": lang, "user": "u", "n": 6, "pictures": True}).json()["items"]
    assert len(items) == 6 and {i["id"] for i in items} <= set(main.CONTENT[lang]["pictures"])


@pytest.mark.parametrize("lang", LANGS)
def test_radio_show_and_line_by_line(client, lang):  # noqa: F811
    q = {"lang": lang, "user": "u"}
    shows = client.get("/api/shows", params=q).json()
    line = shows[0]["lines"][0]
    form = {**q, "line": line["id"], "session": "r", "kind": "onair"}
    assert all(w["ok"] for w in client.post("/api/line", data=form).json()["words"])
    assert not all(w["ok"] for w in client.post("/api/line", data={**form, "mock": "wrong"}).json()["words"])
    one = client.post("/api/line", data={**form, "kind": "build", "word": 0}).json()
    assert len(one["words"]) == 1
    assert client.post("/api/line", data={**form, "word": 99}).status_code == 404
    assert client.get("/api/progress", params=q).json()["sessions"][0]["tries"] == 2  # whole lines only


def test_lesson_needs_a_try_and_moves_the_path_on(client):  # noqa: F811
    lesson = {**Q, "unit": "sibilants", "step": "words", "session": "w1"}
    assert client.post("/api/lesson", json=lesson).status_code == 400
    attempt(client, main.WORDS["hi-sher"], "wrong", session="w1", kind="practice")
    client.post("/api/lesson", json=lesson)
    client.post("/api/lesson", json=lesson)  # sent twice by a bad connection: counted once
    now = client.get("/api/path", params=Q).json()
    unit = next(u for u in now["units"] if u["id"] == "sibilants")
    assert unit["lessons"] == 1 and now["xp"] == path.XP_TRY + path.XP_LESSON


def test_unit_practice_uses_the_sounds_of_the_unit(client):  # noqa: F811
    items = client.get("/api/session", params={**Q, "unit": "sibilants", "n": 4}).json()["items"]
    assert sum(bool({"s", "ʃ"} & set(i["sounds"])) for i in items) >= 3
    assert client.get("/api/session", params={**Q, "unit": "nope"}).status_code == 404


def test_feeling_export_and_delete(client):  # noqa: F811
    attempt(client, main.WORDS["hi-daal"], "right", session="f1", kind="practice")
    assert client.post("/api/feel", json={**Q, "session": "f1", "score": 9}).status_code == 422
    client.post("/api/feel", json={**Q, "session": "f1", "score": 4, "note": "tired"})
    assert client.get("/api/progress", params=Q).json()["sessions"][0]["feel"] == 4
    rows = client.get("/api/export.csv", params=Q).text.strip().splitlines()
    assert len(rows) == 1 + len(main.WORDS["hi-daal"]["sounds"]) and "tired" not in rows[1]
    client.delete("/api/my-data", params={"user": "u"})
    assert client.get("/api/path", params=Q).json()["xp"] == 0 and client.get("/api/progress", params=Q).json()["sessions"] == []


def test_sample_data_works_everywhere_and_cannot_be_changed(client):  # noqa: F811
    s = {"lang": "hi-IN", "user": "sample"}
    assert client.get("/api/path", params=s).json()["units"] and client.get("/api/progress", params=s).json()["sessions"]
    assert client.post("/api/feel", json={**s, "session": "x", "score": 3}).status_code == 400
