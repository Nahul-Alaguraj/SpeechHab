"""Practice sentences: the Sarvam chat model proposes, our own sound rules decide.

A sentence is shown only if it is short, in the right script, and really contains a target sound.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata

from . import sarvam_client as sarvam
from .phonemes import clean_words, is_known_text, letter_for, phonemize, script_name
from .scoring import align

MAX_WORDS = 6
SYSTEM = ("You write very short everyday sentences for reading aloud. Simple common words, present tense, kind and "
          "neutral. No names, no health topics, no advice. Reply with a JSON list of strings and nothing else.")


def target_words(text: str, lang: str, targets: set[str]) -> list[str]:
    """The words of a sentence that contain a target sound, by our rules."""
    return [w for w in clean_words(text, lang) if is_known_text(w, lang) and targets & set(phonemize(w, lang))]


def is_good(text: str, lang: str, targets: set[str]) -> bool:
    words = clean_words(text, lang)
    script = script_name(lang)
    letters = [c for c in text if unicodedata.category(c)[0] in "LM"]
    return (2 <= len(words) <= MAX_WORDS and all(unicodedata.name(c, "").startswith(script) for c in letters)
            and bool(target_words(text, lang, targets)))


# Letters that one consonant may reasonably be written with. Vowels, y and h are ignored: spelling them varies too much.
_LOOSE = [(r"chh?|j|sh|z(?!h)", "s"), (r"zh", "l"), (r"[td]", "t"), (r"[pbf]", "p"), (r"[mnⁿ]", "n"), (r"[kgqcx]", "k"), (r"w", "v")]
_SOUND_LETTERS = {"tʃ": "s", "dʒ": "s", "ʃ": "s", "ʂ": "s", "ʈ": "t", "ɖ": "t", "ɽ": "r", "ɾ": "r", "ɭ": "l", "ɻ": "l",
                  "ɳ": "n", "ɲ": "n", "ŋ": "n", "ʋ": "v", "ɣ": "k", "j": "y"}


def _skeleton(text: str) -> str:
    """The consonants of a word in a loose form, without doubles: "Chhaata" and "छाता" both give "st"."""
    for pattern, letter in _LOOSE:
        text = re.sub(pattern, letter, text)
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[^ksltpnvr]", "", text))


def roman_matches(text: str, roman: str, lang: str) -> bool:
    """Is this really the same sentence in Roman letters? The service sometimes swaps in words of another language."""
    ours = clean_words(text, lang)
    theirs = clean_words(roman.lower(), lang)
    return len(ours) == len(theirs) and all(
        _skeleton("".join(_SOUND_LETTERS.get(p.rstrip("ʰ"), p) for p in phonemize(a, lang))) == _skeleton(b)
        for a, b in zip(ours, theirs))


def checked(sentence: dict, lang: str) -> dict:
    """Wrong reading help is worse than none, so it is dropped unless our letter rules agree with it."""
    good = sentence["roman"] and roman_matches(sentence["text"], sentence["roman"], lang)
    return {**sentence, "roman": sentence["roman"] if good else ""}


def parse(reply: str) -> list[str]:
    """The JSON list in a model reply, or nothing if there is none."""
    start, end = reply.find("["), reply.rfind("]")
    try:
        found = json.loads(reply[start:end + 1]) if start >= 0 else []
    except ValueError:
        return []
    return [s.strip() for s in found if isinstance(s, str)]


def write(lang: str, label: str, targets: set[str], examples: list[str], want: int = 3, tries: int = 2) -> list[dict]:
    """Ask, check every sentence, and ask again if too few pass."""
    good: list[str] = []
    letters = ", ".join(sorted(letter_for(t, lang) for t in targets))
    for _ in range(tries):
        reply = sarvam.chat(SYSTEM, f"Language: {label}, in its own script. Write 8 sentences of 3 to 5 words. Each must "
                                    f"use at least one word containing: {letters}. Example words: {', '.join(examples)}.")
        good += [s for s in parse(reply) if s not in good and is_good(s, lang, targets)]
        if len(good) >= want:
            break
    return [describe(s, lang, targets) for s in good[:want]]


def describe(text: str, lang: str, targets: set[str]) -> dict:
    def optional(fn, *args) -> str:
        try:
            return fn(*args)
        except sarvam.SarvamError:
            return ""  # reading help is nice to have: never lose the sentence over it
    return checked({"id": "s-" + hashlib.sha256(f"{lang}|{text}".encode()).hexdigest()[:12], "text": text,
            "practise": target_words(text, lang, targets),
            "roman": optional(sarvam.to_roman, text, lang),
            "meaning": optional(sarvam.translate, text, lang, "en-IN")}, lang)


def words_heard(target: str, transcript: str, lang: str, practise: list[str]) -> list[dict]:
    """Which words of the sentence came through. Whole words only: sentences do not change the sound profile."""
    want = clean_words(target, lang)
    pairs = align([w.lower() for w in want], [w.lower() for w in clean_words(transcript, lang)])
    ok = [h == e for e, h in pairs if e is not None]
    return [{"text": w, "ok": o, "practise": w in practise} for w, o in zip(want, ok)]
