import json
import random
from pathlib import Path

from backend import profile as pr
from backend.phonemes import phonemize
from backend.scoring import score_attempt

HI = json.loads((Path(__file__).resolve().parents[2] / "data/words.json").read_text(encoding="utf-8"))["languages"]["hi-IN"]
PATTERNS = HI["patterns"]
WORDS = [{**w, "sounds": phonemize(w["text"], "hi-IN")} for w in HI["words"]]
BY_ID = {w["id"]: w for w in WORDS}


def attempt(target, heard, session="s1", ts=0.0, word_id="x"):
    return {"ts": ts, "session": session, "word_id": word_id, "sounds": score_attempt(target, heard, "hi-IN")["sounds"]}


def sound(profile, s):
    return next(x for x in profile["sounds"] if x["sound"] == s)


def pattern(profile, pid):
    return next(x for x in profile["patterns"] if x["id"] == pid)


def test_two_errors_are_not_enough_to_call_a_sound_weak():
    p = pr.build_profile([attempt("फल", "पल", ts=i) for i in range(2)], PATTERNS)
    assert sound(p, "pʰ")["status"] == "unknown"


def test_three_errors_mark_the_sound_and_its_pattern():
    p = pr.build_profile([attempt("फल", "पल", ts=i) for i in range(3)], PATTERNS)
    s = sound(p, "pʰ")
    assert s["status"] == "step_back" and s["often_heard_as"] == "p"
    assert pattern(p, "aspiration")["status"] == "step_back"
    assert pattern(p, "sibilants")["status"] == "unknown"


def test_needs_work_threshold():
    def acc(right, wrong):
        words = ["फल"] * right + ["पल"] * wrong
        return sound(pr.build_profile([attempt("फल", h, ts=i) for i, h in enumerate(words)], PATTERNS), "pʰ")["status"]
    assert acc(6, 4) == "needs_work"
    assert acc(7, 3) == "improving"


def test_voicing_error_is_not_counted_as_retroflex():
    p = pr.build_profile([attempt("दाल", "ताल", ts=i) for i in range(3)], PATTERNS)
    assert pattern(p, "voicing")["accuracy"] == 0
    assert pattern(p, "retroflex")["status"] == "unsure"


def test_missing_sound_fits_no_pattern():
    assert not any(pr.is_pattern_error(p, "s", None) for p in PATTERNS)


def test_graduates_only_after_two_good_sessions():
    one = [attempt("फल", "फल", "s1", i) for i in range(5)]
    assert sound(pr.build_profile(one, PATTERNS), "pʰ")["status"] == "improving"
    two = one + [attempt("फल", "फल", "s2", 10 + i) for i in range(5)]
    assert sound(pr.build_profile(two, PATTERNS), "pʰ")["status"] == "clear"


def test_steps_back_after_a_hard_session():
    a = [attempt("फल", "फल", "s1", i) for i in range(5)]
    a += [attempt("फल", h, "s2", 10 + i) for i, h in enumerate(["पल", "पल", "फल"])]
    assert sound(pr.build_profile(a, PATTERNS), "pʰ")["status"] == "step_back"


def test_therapist_advice_only_when_results_are_very_low_or_drop():
    good = [attempt("किताब", "किताब", f"s{d}", d * 100 + i) for d in range(3) for i in range(3)]
    assert pr.see_therapist(good) is None
    assert pr.see_therapist(good + [attempt("किताब", "मेला", "s9", 900 + i) for i in range(3)]) == "sudden_drop"
    assert pr.see_therapist([attempt("किताब", "मे", "s1", i) for i in range(4)]) == "very_low"
    # one weak sound among clear ones is not a reason
    assert pr.see_therapist([attempt("फल", "पल", ts=i) for i in range(5)]) is None


# ------------------------------------------------------------ check-in
def run_checkin(wrong_focus):
    done = []
    while (wid := pr.next_checkin_word(WORDS, HI["checkin"], done, [])) is not None:
        w = BY_ID[wid]
        sounds = [{"expected": s, "heard": s, "status": "ok"} for s in w["sounds"]]
        if w["focus"] in wrong_focus:
            for s in sounds:
                if s["expected"] == w["focus"]:
                    s.update(status="swapped", heard="m")
        done.append({"ts": len(done), "session": "c", "word_id": wid, "sounds": sounds})
    return [a["word_id"] for a in done]


def test_checkin_asks_only_probes_when_all_is_clear():
    assert run_checkin(set()) == HI["checkin"]


def test_checkin_asks_two_more_words_for_a_wrong_sound():
    asked = run_checkin({"pʰ"})
    assert len(asked) == len(HI["checkin"]) + 2
    assert sum(BY_ID[i]["focus"] == "pʰ" for i in asked) == 3


def test_checkin_never_repeats_and_stops_at_the_limit():
    asked = run_checkin({w["focus"] for w in WORDS})
    assert len(asked) == pr.MAX_CHECKIN == len(set(asked))


def test_a_difference_we_cannot_hear_is_not_judged():
    p = pr.build_profile([attempt("डाल", "दाल", ts=i) for i in range(4)] + [attempt("डाल", "डाल", ts=9)], PATTERNS)
    d = next(s for s in p["sounds"] if s["sound"] == "ɖ")
    assert d["status"] == "unsure" and pattern(p, "retroflex")["accuracy"] is None
    assert not pr.pick_targets(p, PATTERNS)[1]


def test_old_results_are_relabelled():
    old = {"sounds": [{"expected": "ɖ", "heard": "d̪", "status": "swapped"}, {"expected": "l", "heard": "r", "status": "swapped"}]}
    assert [s["status"] for s in pr.relabel([old], PATTERNS)[0]["sounds"]] == ["unsure", "swapped"]


def test_checkin_state_for_old_and_stale_sessions():
    said = [{"session": "old", "kind": "checkin"}]
    assert pr.checkin_state(said, [], 0)["checked_in"]  # from before check-ins were tracked
    half = [{"session": "old", "skipped": [], "done": False, "ts": 0}]
    assert pr.checkin_state(said, half, 60) == {"checked_in": False, "checkin_open": {"session": "old", "skipped": []}}
    assert pr.checkin_state(said, half, pr.RESUME_WITHIN + 1)["checkin_open"] is None


def test_checkin_skips_words_and_still_ends():
    assert pr.next_checkin_word(WORDS, HI["checkin"], [], HI["checkin"]) is None


def test_word_bank_has_enough_words_for_every_probe():
    for wid in HI["checkin"]:
        focus = BY_ID[wid]["focus"]
        assert focus in BY_ID[wid]["sounds"]
        assert sum(w["focus"] == focus and pr.usable_word(w) for w in WORDS) >= 3, focus


def test_every_word_contains_its_focus_sound():
    assert [w["id"] for w in WORDS if w["focus"] not in w["sounds"]] == []


# ------------------------------------------------------------ plan
def test_session_mix_adds_up():
    assert [pr._split(n) for n in (4, 6, 10)] == [(3, 1, 0), (4, 1, 1), (7, 2, 1)]


def test_session_targets_the_weak_sound_without_repeats():
    a = [attempt("फल", "पल", ts=i) for i in range(4)] + [attempt("खाना", "काना", ts=9 + i) for i in range(4)]
    s = pr.build_session(WORDS, pr.build_profile(a, PATTERNS), PATTERNS, 6, random.Random(1))
    assert s["personalised"] and s["focus"] == ["Puff of air"]
    ids = [i["id"] for i in s["items"]]
    assert len(ids) == len(set(ids)) == 6
    target = [i for i in s["items"] if i["kind"] == "target"]
    assert len(target) == 4
    assert all({"pʰ", "kʰ"} & set(BY_ID[i["id"]]["sounds"]) for i in target)
    assert target[0]["pace"] < 1  # stepped back: slower model


def test_reliable_patterns_are_practised_before_uncertain_ones():
    a = [attempt("दाल", "डाल", ts=i) for i in range(4)] + [attempt("साल", "शाल", ts=9 + i) for i in range(4)]
    chosen, _ = pr.pick_targets(pr.build_profile(a, PATTERNS), PATTERNS)
    assert [p["id"] for p in chosen] == ["sibilants"]


def test_session_without_a_profile_starts_easy():
    s = pr.build_session(WORDS, pr.build_profile([], PATTERNS), PATTERNS, 4, random.Random(1))
    assert not s["personalised"] and len(s["items"]) == 4
    assert all(BY_ID[i["id"]]["level"] == 1 for i in s["items"])


def test_words_we_cannot_score_are_never_practised():
    s = pr.build_session(WORDS, pr.build_profile([], PATTERNS), PATTERNS, 99, random.Random(1))
    assert not {"hi-daal-dd", "hi-teen-tin"} & {i["id"] for i in s["items"]}


def test_baseline_vs_now_needs_enough_tries_on_both_sides():
    first = [{**attempt("फल", "पल", "c", i), "kind": "checkin"} for i in range(3)]
    assert pr.baseline_vs_now(first + [attempt("फल", "फल", "s2", 10)], PATTERNS) == []
    rows = pr.baseline_vs_now(first + [attempt("फल", "फल", "s2", 10 + i) for i in range(4)], PATTERNS)
    asp = next(r for r in rows if r["id"] == "aspiration")
    assert (asp["before"], asp["before_n"], asp["now"], asp["now_n"]) == (0, 3, 1, 4)


def test_only_verified_pairs_weakest_pattern_first():
    p = pr.build_profile([attempt("साल", "शाल", ts=i) for i in range(4)], PATTERNS)
    ranked = pr.rank_pairs(HI["pairs"], p)
    assert ranked[0]["pattern"] == "sibilants"
    assert all(x["tts_verified"] for x in ranked)
