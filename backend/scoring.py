"""Sound-level scoring: align the expected phonemes against the heard phonemes."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, asdict

from .phonemes import describe_difference, is_known_text, phonemize


@dataclass
class SoundResult:
    index: int
    expected: str | None   # None means an extra sound was heard
    heard: str | None      # None means the sound was left out
    status: str            # "ok" | "swapped" | "missing" | "extra" | "unsure"
    hint: str = ""


def align(expected: list[str], heard: list[str],
          same: Callable[[str, str], bool] = lambda e, h: e == h) -> list[tuple[str | None, str | None]]:
    """Levenshtein alignment. Returns a list of (expected, heard) pairs."""
    n, m = len(expected), len(heard)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = 0 if same(expected[i - 1], heard[j - 1]) else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
    pairs: list[tuple[str | None, str | None]] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + (0 if same(expected[i - 1], heard[j - 1]) else 1):
            pairs.append((expected[i - 1], heard[j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            pairs.append((expected[i - 1], None))
            i -= 1
        else:
            pairs.append((None, heard[j - 1]))
            j -= 1
    pairs.reverse()
    return pairs


# Regional pronunciations that are not errors: {language: {sound: {accepted sounds}}}. Filled from words.json.
_ACCEPTED: dict[str, dict[str, set[str]]] = {}


def register_accepted(lang: str, variants: dict[str, list[str]]) -> None:
    _ACCEPTED[lang] = {sound: set(others) for sound, others in variants.items()}


# Differences the recognizer cannot hear. {language: test(expected, heard)}. Filled from words.json.
_UNSURE: dict[str, Callable[[str, str], bool]] = {}


def register_unsure(lang: str, test: Callable[[str, str], bool]) -> None:
    _UNSURE[lang] = test


def _why_unusable(expected: list[str], heard: list[str]) -> str | None:
    """Bad data must not label a sound as weak, so it is reported and never stored."""
    if not heard:
        return "nothing heard"
    if len(heard) > 2 * len(expected) + 3:
        return "more than one word heard"
    return None


def compare(expected: list[str], heard: list[str], lang: str,
            same: Callable[[str, str], bool] | None = None) -> dict:
    """Mark every expected sound as ok, swapped, missing, or note an extra one."""
    accepted = _ACCEPTED.get(lang, {})
    unsure = _UNSURE.get(lang, lambda e, h: False)

    def matches(e: str, h: str) -> bool:
        return e == h or h in accepted.get(e, ()) or bool(same and same(e, h))

    sounds: list[SoundResult] = []
    ok = 0
    for idx, (e, h) in enumerate(align(expected, heard, matches)):
        if e is not None and h is not None and matches(e, h):
            sounds.append(SoundResult(idx, e, h, "ok"))
            ok += 1
        elif e is not None and h is not None and unsure(e, h):
            # At chance level in our tests, so calling this a mistake would be a coin toss.
            sounds.append(SoundResult(idx, e, h, "unsure"))
        elif e is not None and h is not None:
            sounds.append(SoundResult(idx, e, h, "swapped", describe_difference(e, h)))
        elif e is not None:
            sounds.append(SoundResult(idx, e, None, "missing", "A sound was left out."))
        else:
            sounds.append(SoundResult(idx, None, h, "extra", "An extra sound was added."))
    first_problem = next((s for s in sounds if s.status not in ("ok", "unsure") and s.expected), None)
    judged = len(expected) - sum(s.status == "unsure" for s in sounds)
    problem = _why_unusable(expected, heard)
    return {
        "expected": expected,
        "heard": heard,
        "accuracy": round(ok / judged, 3) if judged else 0.0,
        "perfect": bool(expected) and ok == len(expected) == len(sounds),
        "unsure": bool(judged < len(expected) and ok == judged and len(sounds) == len(expected)),
        "sounds": [asdict(s) for s in sounds],
        "first_problem": asdict(first_problem) if first_problem else None,
        "usable": problem is None,
        "unusable_reason": problem,
    }


def score_attempt(target_text: str, heard_text: str, lang: str) -> dict:
    result = compare(phonemize(target_text, lang), phonemize(heard_text, lang), lang)
    if result["usable"] and not is_known_text(heard_text, lang):
        # We have no sounds for this word, so we cannot say which sound was off.
        result["usable"], result["unusable_reason"] = False, "word not in our sound list"
    return result


def mark_letters(graphemes: list[dict], sounds: list[dict]) -> list[dict]:
    """Attach each result to the letter it belongs to, so the screen can point at the letter that was off."""
    results = [s for s in sounds if s["expected"]]
    out, at = [], 0
    for g in graphemes:
        mine = results[at:at + len(g["phonemes"])]
        at += len(g["phonemes"])
        problem = next((s for s in sorted(mine, key=lambda s: s["status"] == "unsure") if s["status"] != "ok"), None)
        out.append({**g, "ok": problem is None, "problem": problem})
    return out
