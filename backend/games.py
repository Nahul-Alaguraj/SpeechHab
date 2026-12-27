"""Rules for the speaking games. Pure functions: no network, no database."""
from __future__ import annotations

import random

from .phonemes import clean_words, phonemize
from .profile import rank_pairs, usable_word
from .scoring import align

ENOUGH_LIKE = 0.5  # below this share of matching sounds, it was probably another word


def distance(a: list[str], b: list[str]) -> int:
    return sum(x != y for x, y in align(a, b))


def pick_rounds(words: dict[str, dict], lang: str, pairs: list[dict], profile: dict, n: int,
                unit: str | None = None, rng: random.Random | None = None) -> list[dict]:
    """Three words per round: a checked pair that sounds alike, and one word that sounds clearly different."""
    rng = rng or random.Random()
    ranked = rank_pairs(pairs, profile)
    ranked = [p for p in ranked if p["pattern"] == unit] or ranked
    others = [w for w in words.values() if w["lang"] == lang and w["audio"] and usable_word(w)]
    rounds = []
    for i in range(min(n, 2 * len(ranked))):  # each pair at most twice, once for each word
        pair = [words[w] for w in ranked[i % len(ranked)]["words"]]
        far = [w for w in others if w not in pair and min(distance(w["sounds"], p["sounds"]) for p in pair) >= 2]
        shown = pair + [rng.choice(far)]
        rng.shuffle(shown)
        first = i < len(ranked)
        target = rng.choice(pair) if first else next(w for w in pair if w["id"] != rounds[i % len(ranked)]["target"])
        rounds.append({"target": target["id"], "words": shown})
    return rounds


def closest(heard: str, choices: list[dict], target: str, lang: str) -> dict | None:
    """Which of the shown words was said? A tie goes to the target. None when it sounds like none of them."""
    sounds = phonemize(heard, lang)
    if not sounds:
        return None
    best = min(choices, key=lambda w: (distance(w["sounds"], sounds), w["id"] != target))
    return best if distance(best["sounds"], sounds) <= (1 - ENOUGH_LIKE) * max(len(best["sounds"]), len(sounds)) else None


def show_lines(cfg: dict, lang: str) -> list[dict]:
    """Every radio script line with its own id, and the sounds our rules find in it."""
    return [{"id": f"{lang}.{show['id']}.{i}", "show": show["id"], "text": line["text"], "meaning": line["meaning"],
             "sounds": sorted(set(phonemize(line["text"], lang)))}
            for show in cfg.get("shows", []) for i, line in enumerate(show["lines"])]


def rank_shows(cfg: dict, lang: str, targets: set[str]) -> list[dict]:
    """The script that uses most of this person's sounds comes first."""
    lines = show_lines(cfg, lang)
    out = []
    for show in cfg.get("shows", []):
        mine = [x for x in lines if x["show"] == show["id"]]
        out.append({"id": show["id"], "title": show["title"], "lines": mine,
                    "uses": sorted({s for x in mine for s in x["sounds"]} & targets)})
    return sorted(out, key=lambda s: -len(s["uses"]))


def pace(words: list[dict]) -> int | None:
    """Words per minute from Saaras timestamps. Under three words it says too little."""
    if len(words) < 3 or words[-1]["end"] <= words[0]["start"]:
        return None
    return round(60 * len(words) / (words[-1]["end"] - words[0]["start"]))


def usual(paces: list[float]) -> int | None:
    """This person's own middle pace, once there are five lines to go by. Never compared with other people."""
    known = sorted(p for p in paces if p)
    return round(known[len(known) // 2]) if len(known) >= 5 else None


def tiles(text: str, lang: str) -> list[str]:
    return clean_words(text, lang)
