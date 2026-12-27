"""Sound profile, check-in and practice plan. Pure functions: no network, no database.

An attempt is {"ts": float, "session": str, "word_id": str, "sounds": [scoring.SoundResult as dict]}.
A pattern comes from data/words.json and groups sounds that go wrong in the same way.
"""
from __future__ import annotations

import random
from collections import Counter

from .phonemes import FEATURES

MIN_TRIES = 3        # one noisy recording must not label a sound as weak
WEAK_BELOW = 0.70
GRADUATE_AT = 0.80   # in each of the last two sessions
STEP_BACK_BELOW = 0.40
UNSURE_SHARE = 0.3   # above this share of "not sure" tries, a sound is not judged at all
RECENT = 12          # tries per sound that count, so old results fade out
MAX_CHECKIN = 20
FOLLOW_UPS = 2
RESUME_WITHIN = 7 * 86400  # an older half-finished check-in starts fresh, because speech changes


# ---------------------------------------------------------------- patterns
def _feature(sound: str | None, rule: str) -> bool | None:
    f = FEATURES.get(sound or "")
    if not f:
        return None
    return {"voiced": f[1], "aspirated": f[2], "curled": f[0].startswith("retroflex")}[rule]


def is_pattern_error(pattern: dict, expected: str, heard: str | None) -> bool:
    """Did this swap go wrong in the way the pattern describes? A left-out sound fits no pattern."""
    if heard is None or heard == expected:
        return False
    if pattern["rule"] == "any":
        return True
    if pattern["rule"] == "within":
        return heard in pattern["sounds"]
    a, b = _feature(expected, pattern["rule"]), _feature(heard, pattern["rule"])
    return a is not None and b is not None and a != b


def is_unsure(pattern: dict, expected: str, heard: str | None) -> bool:
    """A swap that only shows a difference we cannot hear, such as ड heard as द."""
    if not pattern.get("uncertain") or expected not in pattern["sounds"] or not is_pattern_error(pattern, expected, heard):
        return False
    if pattern["rule"] == "any":
        return True
    same_otherwise = pattern["rule"] != "curled" or FEATURES[expected][1:3] == FEATURES[heard][1:3]
    return heard in pattern["sounds"] and same_otherwise


def relabel(attempts: list[dict], patterns: list[dict]) -> list[dict]:
    """Results saved before "not sure" existed get the same treatment as new ones."""
    shaky = [p for p in patterns if p.get("uncertain")]
    return [{**a, "sounds": [{**s, "status": "unsure"} if s["status"] == "swapped"
                             and any(is_unsure(p, s["expected"], s["heard"]) for p in shaky) else s
                             for s in a["sounds"]]} for a in attempts]


# ---------------------------------------------------------------- profile
def _tries(attempts: list[dict]) -> dict[str, list[dict]]:
    """{sound: [{ok, heard, session}, ...]} in time order."""
    out: dict[str, list[dict]] = {}
    for a in sorted(attempts, key=lambda a: a["ts"]):
        for s in a["sounds"]:
            if s["expected"] and s["status"] != "unsure":
                out.setdefault(s["expected"], []).append(
                    {"ok": s["status"] == "ok", "heard": s["heard"], "session": a["session"]})
    return out


def _share(flags: list[bool]) -> float:
    return round(sum(flags) / len(flags), 3)


def _status(n: int, accuracy: float, by_session: list[float]) -> str:
    if n < MIN_TRIES:
        return "unknown"
    if len(by_session) >= 2 and min(by_session[-2:]) >= GRADUATE_AT:
        return "clear"
    if by_session[-1] < STEP_BACK_BELOW:
        return "step_back"
    if accuracy < WEAK_BELOW:
        return "needs_work"
    return "improving"


def _summary(tries: list[dict]) -> dict:
    sessions: dict[str, list[bool]] = {}
    for t in tries:
        sessions.setdefault(t["session"], []).append(t["ok"])
    accuracy = _share([t["ok"] for t in tries[-RECENT:]])
    return {"n": len(tries), "accuracy": accuracy,
            "status": _status(len(tries), accuracy, [_share(v) for v in sessions.values()])}


def build_profile(attempts: list[dict], patterns: list[dict]) -> dict:
    tries = _tries(attempts)
    not_sure = Counter(s["expected"] for a in attempts for s in a["sounds"] if s["status"] == "unsure")
    sounds = [{"sound": s, "n": 0, "accuracy": None, "status": "unsure", "often_heard_as": None}
              for s in not_sure if s not in tries]
    for sound, ts in tries.items():
        swaps = Counter(t["heard"] for t in ts[-RECENT:] if not t["ok"] and t["heard"])
        sounds.append({"sound": sound, **_summary(ts),
                       "often_heard_as": swaps.most_common(1)[0][0] if swaps else None})
        if not_sure[sound] >= UNSURE_SHARE * (len(ts) + not_sure[sound]):
            sounds[-1]["status"] = "unsure"  # a few clear tries do not settle it when the rest were a coin toss
    rolled = []
    for p in patterns:
        ts = [{**t, "ok": not is_pattern_error(p, s, t["heard"])} for s in p["sounds"] for t in tries.get(s, [])]
        info = {k: p.get(k) for k in ("id", "label", "example", "note")} | {"uncertain": bool(p.get("uncertain"))}
        if ts and p.get("uncertain"):
            rolled.append({**info, "n": len(ts), "accuracy": None, "status": "unsure"})
            continue
        if not ts:
            rolled.append({**info, "n": 0, "accuracy": None, "status": "unknown"})
            continue
        # Sessions of different sounds are merged, so keep them in the order they happened.
        order = {a["session"]: a["ts"] for a in sorted(attempts, key=lambda a: a["ts"], reverse=True)}
        ts.sort(key=lambda t: order[t["session"]])
        n = len(ts)
        recent = _summary(ts)
        rolled.append({**info, "n": n, "accuracy": recent["accuracy"], "status": recent["status"]})
    return {"attempts": len(attempts), "advice": see_therapist(attempts),
            "sounds": sorted(sounds, key=lambda s: (s["n"] < MIN_TRIES, s["accuracy"] or 0, -s["n"])),
            "patterns": sorted(rolled, key=lambda p: (p["accuracy"] is None, p["accuracy"] or 0))}


def see_therapist(attempts: list[dict]) -> str | None:
    """Very low results everywhere, or a sudden drop. Returns a reason code, never a diagnosis."""
    tries = _tries(attempts)
    measured = [_share([t["ok"] for t in ts]) for ts in tries.values() if len(ts) >= MIN_TRIES]
    if len(measured) >= 5 and max(measured) < WEAK_BELOW and sum(measured) / len(measured) < STEP_BACK_BELOW:
        return "very_low"
    sessions: dict[str, list[bool]] = {}
    for a in sorted(attempts, key=lambda a: a["ts"]):
        sessions.setdefault(a["session"], []).extend(s["status"] == "ok" for s in a["sounds"] if s["expected"] and s["status"] != "unsure")
    scores = [_share(v) for v in sessions.values() if len(v) >= 10]  # skip very short sessions
    if len(scores) >= 3 and sum(scores[:-1]) / len(scores[:-1]) - scores[-1] >= 0.3:
        return "sudden_drop"
    return None


# ---------------------------------------------------------------- check-in
def next_checkin_word(words: list[dict], probes: list[str], done: list[dict], skipped: list[str]) -> str | None:
    """One probe word per sound group, then two more words for each sound that was wrong.

    `done` is this check-in's attempts in order. Returns a word id, or None when finished.
    """
    if len(done) + len(skipped) >= MAX_CHECKIN:
        return None
    seen = {a["word_id"] for a in done} | set(skipped)
    for wid in probes:
        if wid not in seen:
            return wid
    focus = {w["id"]: w.get("focus") for w in words}
    for a in done:
        sound = focus.get(a["word_id"])
        if a["word_id"] not in probes or all(s["status"] in ("ok", "unsure") for s in a["sounds"] if s["expected"] == sound):
            continue
        more = [w["id"] for w in words if w.get("focus") == sound and w["id"] not in probes and usable_word(w)]
        for wid in more[:FOLLOW_UPS]:
            if wid not in seen:
                return wid
    return None


def checkin_state(attempts: list[dict], checkins: list[dict], now: float) -> dict:
    """Has a check-in been finished, and is there a half-finished one to carry on with?

    `checkins` are newest first. Sessions from before check-ins were tracked count as finished.
    """
    tracked = {c["session"] for c in checkins}
    answered = {a["session"] for a in attempts if a.get("kind") == "checkin"}
    last = checkins[0] if checkins else None
    can_resume = (last and not last["done"] and now - last["ts"] < RESUME_WITHIN
                  and (last["session"] in answered or last["skipped"]))
    return {"checked_in": any(c["done"] for c in checkins) or bool(answered - tracked),
            "checkin_open": {"session": last["session"], "skipped": last["skipped"]} if can_resume else None}


# ---------------------------------------------------------------- plan
def usable_word(word: dict) -> bool:
    return word.get("practice", True)


def _split(n: int) -> tuple[int, int, int]:
    """70% target, 20% review, 10% easy, rounded so the parts add up to n."""
    exact = [0.7 * n, 0.2 * n, 0.1 * n]
    parts = [int(x + 1e-9) for x in exact]
    for i in sorted(range(3), key=lambda i: parts[i] - exact[i])[: n - sum(parts)]:
        parts[i] += 1
    return parts[0], parts[1], parts[2]


def pick_targets(profile: dict, patterns: list[dict]) -> tuple[list[dict], set[str]]:
    """Top 3 weak patterns (ones we hear reliably come first) and the sounds to practise for them."""
    weak = {s["sound"] for s in profile["sounds"] if s["status"] in ("needs_work", "step_back")}
    by_id = {p["id"]: p for p in patterns}
    chosen = [p for p in profile["patterns"] if p["status"] in ("needs_work", "step_back")]
    # A pattern can average out as fine while one of its sounds is weak.
    chosen += [p for p in profile["patterns"] if p not in chosen and p["n"]
               and p["status"] != "clear" and weak & set(by_id[p["id"]]["sounds"])
               and any(s["sound"] in by_id[p["id"]]["sounds"] and s["sound"] in weak
                       and is_pattern_error(by_id[p["id"]], s["sound"], s["often_heard_as"])
                       for s in profile["sounds"])]
    chosen = sorted(chosen, key=lambda p: p["uncertain"])[:3]
    known = {s["sound"]: s for s in profile["sounds"]}
    targets: set[str] = set()
    for p in chosen:
        inside = [s for s in by_id[p["id"]]["sounds"] if s in known]
        targets |= {s for s in inside if s in weak} or {s for s in inside if (known[s]["accuracy"] or 0) < WEAK_BELOW}
    covered = {s for p in patterns for s in p["sounds"]}
    return chosen, targets | (weak - covered)


def build_session(words: list[dict], profile: dict, patterns: list[dict], n: int,
                  rng: random.Random | None = None, only: set[str] | None = None) -> dict:
    """Choose n words. `words` need id, level, focus and sounds. `only` practises just these sounds."""
    rng = rng or random.Random()
    pool = [w for w in words if usable_word(w)]
    chosen, targets = ([], only) if only else pick_targets(profile, patterns)
    status = {s["sound"]: s["status"] for s in profile["sounds"]}
    step_back = {s for s in targets if status.get(s) == "step_back"}
    improving = {s for s, st in status.items() if st == "improving"}
    weak = {s for s, st in status.items() if st in ("needs_work", "step_back")}

    def rank(w: dict, wanted: set[str]) -> tuple:
        # The word's own focus sound first. After a step back, easier words come first.
        return (w.get("focus") not in wanted, w["level"] if w.get("focus") in step_back else 0, rng.random())

    groups = {
        "target": sorted((w for w in pool if targets & set(w["sounds"])), key=lambda w: rank(w, targets)),
        "review": sorted((w for w in pool if improving & set(w["sounds"]) and not targets & set(w["sounds"])),
                         key=lambda w: rank(w, improving)),
        "easy": sorted((w for w in pool if not weak & set(w["sounds"])), key=lambda w: (w["level"], rng.random())),
    }
    picked: dict[str, list[dict]] = {"target": [], "review": [], "easy": []}
    used: set[str] = set()

    def take(kind: str, count: int) -> None:
        for w in groups[kind]:
            if count <= 0:
                return
            if w["id"] not in used:
                used.add(w["id"])
                count -= 1
                slow = w.get("focus") in step_back
                picked[kind].append({"id": w["id"], "kind": kind, "pace": 0.8 if slow else 1.0})

    for kind, count in zip(("target", "review", "easy"), _split(n)):
        take(kind, count)
    for kind in ("easy", "review", "target"):  # fill gaps when a group runs out of words
        take(kind, min(n, len(pool)) - len(used))
    # Start with an easy win, then the main work.
    return {"personalised": bool(targets), "focus": [p["label"] for p in chosen],
            "items": picked["easy"][:1] + picked["target"] + picked["review"] + picked["easy"][1:]}


def baseline_vs_now(attempts: list[dict], patterns: list[dict]) -> list[dict]:
    """First check-in against the latest tries since then. Only patterns with enough tries on both sides."""
    first = next((a["session"] for a in attempts if a.get("kind") == "checkin"), None)
    before = [a for a in attempts if a["session"] == first]
    after = [a for a in attempts if a["session"] != first]
    out = []
    for p in patterns:
        if p.get("uncertain"):
            continue

        def tries(some: list[dict]) -> list[bool]:
            return [not is_pattern_error(p, s["expected"], s["heard"])
                    for a in some for s in a["sounds"] if s["expected"] in p["sounds"]]
        old, new = tries(before), tries(after)[-RECENT:]
        if len(old) >= MIN_TRIES and len(new) >= MIN_TRIES:
            out.append({"id": p["id"], "label": p["label"],
                        "before": _share(old), "before_n": len(old), "now": _share(new), "now_n": len(new)})
    return out


def rank_pairs(pairs: list[dict], profile: dict) -> list[dict]:
    """Verified pairs only, the ones this person mixes up first."""
    accuracy = {p["id"]: p["accuracy"] for p in profile["patterns"] if p["accuracy"] is not None}
    return sorted((p for p in pairs if p["tts_verified"]), key=lambda p: accuracy.get(p["pattern"], 1.0))
