"""Practice sentences: the Sarvam chat model proposes, our own sound rules decide.

A sentence is shown only if it is short, in the right script, and really contains a target sound.
"""
from __future__ import annotations

import hashlib
import json
import unicodedata

from . import sarvam_client as sarvam
from .phonemes import clean_words, is_known_text, letter_for, phonemize
from .scoring import align

MAX_WORDS = 6
SCRIPT = {"hi": "DEVANAGARI", "ta": "TAMIL", "en": "LATIN"}
SYSTEM = ("You write very short everyday sentences for reading aloud. Simple common words, present tense, kind and "
          "neutral. No names, no health topics, no advice. Reply with a JSON list of strings and nothing else.")


def target_words(text: str, lang: str, targets: set[str]) -> list[str]:
    """The words of a sentence that contain a target sound, by our rules."""
    return [w for w in clean_words(text, lang) if is_known_text(w, lang) and targets & set(phonemize(w, lang))]


def is_good(text: str, lang: str, targets: set[str]) -> bool:
    words = clean_words(text, lang)
    script = SCRIPT[lang.split("-")[0]]
    letters = [c for c in text if unicodedata.category(c)[0] in "LM"]
    return (2 <= len(words) <= MAX_WORDS and all(unicodedata.name(c, "").startswith(script) for c in letters)
            and bool(target_words(text, lang, targets)))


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
    return {"id": "s-" + hashlib.sha256(f"{lang}|{text}".encode()).hexdigest()[:12], "text": text,
            "practise": target_words(text, lang, targets),
            "roman": optional(sarvam.to_roman, text, lang),
            "meaning": optional(sarvam.translate, text, lang, "en-IN")}


def words_heard(target: str, transcript: str, lang: str, practise: list[str]) -> list[dict]:
    """Which words of the sentence came through. Whole words only: sentences do not change the sound profile."""
    want = clean_words(target, lang)
    pairs = align([w.lower() for w in want], [w.lower() for w in clean_words(transcript, lang)])
    ok = [h == e for e, h in pairs if e is not None]
    return [{"text": w, "ok": o, "practise": w in practise} for w, o in zip(want, ok)]
