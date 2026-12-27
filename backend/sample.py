"""Demo data: ten days of made-up practice, so the progress screens can be seen without waiting.

Built in memory from a fixed seed and never stored. The app labels it as demo data everywhere.
"""
from __future__ import annotations

import random
import time

from .profile import is_pattern_error, usable_word

USER = "sample"
DAYS_AGO = (10, 9, 8, 6, 5, 4, 2, 1)  # with rest days in between


def _swap(sound: str, patterns: list[dict]) -> str | None:
    """A swap this pattern describes, taken from its own sounds."""
    for p in patterns:
        if sound in p["sounds"] and not p.get("uncertain"):
            for other in (sound.replace("ʰ", ""), *p["sounds"]):
                if is_pattern_error(p, sound, other):
                    return other
    return None


def attempts(cfg: dict, now: float | None = None, seed: int = 7) -> list[dict]:
    now = now or time.time()
    rng = random.Random(seed)
    by_id = {w["id"]: w for w in cfg["words"]}
    pool = [w for w in cfg["words"] if usable_word(w)]
    first = [p for p in cfg["patterns"] if not p.get("uncertain")]
    hard = set(first[0]["sounds"])                       # improves from low to good
    medium = set(first[1]["sounds"][:3]) - hard          # improves a little
    out = []
    for i, ago in enumerate(DAYS_AGO):
        share = i / (len(DAYS_AGO) - 1)
        day = now - ago * 86400
        focus = [w for w in pool if hard & set(w["sounds"])]
        words = [by_id[w] for w in cfg["checkin"]] + focus[:4] if i == 0 else rng.sample(pool, 5) + rng.sample(focus, min(4, len(focus)))
        for k, w in enumerate(words):
            sounds = []
            for n, s in enumerate(w["sounds"]):
                chance = 0.75 - 0.5 * share if s in hard else 0.35 - 0.2 * share if s in medium else 0.16 - 0.13 * share
                other = _swap(s, cfg["patterns"]) if rng.random() < chance else None
                sounds.append({"index": n, "expected": s, "heard": other or s,
                               "status": "swapped" if other else "ok", "hint": ""})
            good = sum(s["status"] == "ok" for s in sounds)
            out.append({"ts": day + k * 20, "session": f"sample-{i}", "kind": "checkin" if i == 0 else "practice",
                        "word_id": w["id"], "sounds": sounds, "accuracy": round(good / len(sounds), 3)})
    return out
