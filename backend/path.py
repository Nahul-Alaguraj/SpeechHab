"""The learning path, points, levels, badges and session log. Pure functions: no network, no database.

Points reward effort only: nothing here looks at whether a try was right, except the level of a sound pattern.
docs/metrics.md explains every number in plain words.
"""
from __future__ import annotations

from collections.abc import Callable

from .profile import MIN_TRIES

XP_TRY = 5
XP_LESSON = 20
LONGEST_GAP = 60     # seconds between two tries that still count as practising
FIRST_TRY = 15       # seconds counted for the first try of a session
STEPS = ("listen", "words", "sentences", "check")
ORDER = {"step_back": 0, "needs_work": 1, "improving": 2, "unknown": 3, "unsure": 4, "clear": 5}


def steps_for(pattern: dict, pairs: list[dict]) -> list[str]:
    """Patterns without a checked word pair have nothing to listen to, so they start with words."""
    has_pairs = any(p["pattern"] == pattern["id"] and p["tts_verified"] for p in pairs)
    return [s for s in STEPS if s != "listen" or has_pairs]


def level(lessons: int, pattern: dict) -> int:
    """1 to 5. Two come from finished lessons, two from clear sounds with enough tries behind them."""
    accuracy, n = pattern["accuracy"] or 0, pattern["n"]
    return 1 + (lessons >= 2) + (lessons >= 5) + (n >= 6 and accuracy >= 0.7) + (n >= 12 and accuracy >= 0.8)


def build_units(profile: dict, pairs: list[dict], lessons: list[dict]) -> list[dict]:
    """One unit per sound pattern, weakest first. A step opens when the one before it is finished, not passed."""
    units = []
    for p in sorted(profile["patterns"], key=lambda p: (ORDER[p["status"]], p["accuracy"] or 0)):
        mine = [x for x in lessons if x["unit"] == p["id"]]
        done = {x["step"] for x in mine}
        steps = steps_for(p, pairs)
        following = next((s for s in steps if s not in done), None)
        units.append({**{k: p.get(k) for k in ("id", "label", "example", "note", "status", "uncertain", "n", "accuracy")},
                      "level": level(len(mine), p), "lessons": len(mine),
                      "steps": [{"id": s, "state": "done" if s in done else "next" if s == following else "later"}
                                for s in steps]})
    return units


def sessions(events: list[dict], feels: list[dict]) -> list[dict]:
    """Newest first. An event is any completed try: {"session", "ts", "kind", "accuracy" or None}."""
    how = {f["session"]: f for f in feels}
    found: dict[str, list[dict]] = {}
    for e in sorted(events, key=lambda e: e["ts"]):
        found.setdefault(e["session"], []).append(e)
    out = []
    for key, tries in found.items():
        times = [e["ts"] for e in tries]
        seconds = FIRST_TRY + sum(min(b - a, LONGEST_GAP) for a, b in zip(times, times[1:]))
        scored = [e["accuracy"] for e in tries if e.get("accuracy") is not None]
        out.append({"session": key, "ts": times[0], "seconds": round(seconds), "kind": tries[0]["kind"], "tries": len(tries),
                    "clear": round(sum(scored) / len(scored), 3) if scored else None,
                    "feel": how[key]["score"] if key in how else None, "note": how[key]["note"] if key in how else ""})
    return sorted(out, key=lambda s: -s["ts"])


def xp(events: list[dict], lessons: list[dict]) -> int:
    return XP_TRY * len(events) + XP_LESSON * len(lessons)


def badges(log: list[dict], lessons: list[dict], checked_in: bool, profile: dict) -> list[dict]:
    tried = sum(s["n"] >= MIN_TRIES for s in profile["sounds"])
    rules = [("checkin", "First check-in", checked_in), ("sessions", "Five sessions", len(log) >= 5),
             ("sounds", "Ten sounds explored", tried >= 10), ("onair", "First radio show", any(s["kind"] == "onair" for s in log)),
             ("recheck", "Did a re-check", any(x["step"] == "check" for x in lessons))]
    return [{"id": i, "label": label, "got": bool(got)} for i, label, got in rules]


def recap(log: list[dict], compare: list[dict], now: float) -> dict | None:
    """The last seven days in numbers. One improvement, and only when both points have enough tries."""
    week = [s for s in log if s["ts"] > now - 7 * 86400]
    if not week:
        return None
    better = max((c for c in compare if c["now"] > c["before"]), key=lambda c: c["now"] - c["before"], default=None)
    return {"sessions": len(week), "minutes": max(1, round(sum(s["seconds"] for s in week) / 60)),
            "tries": sum(s["tries"] for s in week), "better": better}


def seconds_today(log: list[dict], day_of: Callable[[float], str], now: float) -> int:
    return sum(s["seconds"] for s in log if day_of(s["ts"]) == day_of(now))
