"""Sound-level scoring: align the expected phonemes against the heard phonemes."""
from __future__ import annotations

from dataclasses import dataclass, asdict

from .phonemes import phonemize, describe_difference


@dataclass
class SoundResult:
    index: int
    expected: str | None   # None means an extra sound was heard
    heard: str | None      # None means the sound was left out
    status: str            # "ok" | "swapped" | "missing" | "extra"
    hint: str = ""


def align(expected: list[str], heard: list[str]) -> list[tuple[str | None, str | None]]:
    """Levenshtein alignment. Returns a list of (expected, heard) pairs."""
    n, m = len(expected), len(heard)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = 0 if expected[i - 1] == heard[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
    pairs: list[tuple[str | None, str | None]] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + (0 if expected[i - 1] == heard[j - 1] else 1):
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


def score_attempt(target_text: str, heard_text: str, lang: str) -> dict:
    expected = phonemize(target_text, lang)
    heard = phonemize(heard_text, lang)
    pairs = align(expected, heard)
    sounds: list[SoundResult] = []
    idx = 0
    ok = 0
    for e, h in pairs:
        if e is not None and h is not None and e == h:
            sounds.append(SoundResult(idx, e, h, "ok"))
            ok += 1
        elif e is not None and h is not None:
            sounds.append(SoundResult(idx, e, h, "swapped", describe_difference(e, h)))
        elif e is not None:
            sounds.append(SoundResult(idx, e, None, "missing", "A sound was left out."))
        else:
            sounds.append(SoundResult(idx, None, h, "extra", "An extra sound was added."))
        idx += 1
    accuracy = round(ok / len(expected), 3) if expected else 0.0
    first_problem = next((s for s in sounds if s.status != "ok" and s.expected), None)
    return {
        "expected": expected,
        "heard": heard,
        "accuracy": accuracy,
        "perfect": bool(expected) and ok == len(expected) and len(heard) == len(expected),
        "sounds": [asdict(s) for s in sounds],
        "first_problem": asdict(first_problem) if first_problem else None,
    }
