"""Loads data/words.json. Languages are data: adding one must not need new logic here."""
from __future__ import annotations

import json
from pathlib import Path

from .phonemes import graphemes, phonemize, register_english, register_language, register_script
from .profile import is_unsure
from .scoring import register_accepted, register_unsure

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def parse_letters(spec: str) -> list[tuple[str, list[str]]]:
    """English spelling is not regular, so the data spells it out: "sh=ʃ i=i p=p"."""
    return [(t, p.split(",") if p else []) for t, p in (part.split("=") for part in spec.split())]


def _load() -> tuple[dict, dict]:
    content = json.loads((DATA / "words.json").read_text(encoding="utf-8"))["languages"]
    words: dict[str, dict] = {}
    for lang, cfg in content.items():
        if "script" in cfg:
            register_script(lang, cfg["script"])
        register_accepted(lang, cfg.get("accepted", {}))
        shaky = [p for p in cfg.get("patterns", []) if p.get("uncertain")]
        register_unsure(lang, lambda e, h, shaky=shaky: any(is_unsure(p, e, h) for p in shaky))
        register_language(lang, cfg.get("spoken", {}), cfg.get("letters", {}))
        for text, phones in cfg.get("lexicon", {}).items():  # likely mishearings, so they can be scored
            register_english(text, phones)
        for w in cfg["words"]:
            if "spelling" in w:
                units = parse_letters(w["spelling"])
                register_english(w["text"], [p for _, ps in units for p in ps], units)
            # Tags are worked out from the sound rules, so they cannot drift from the word list.
            w.update(lang=lang, sounds=phonemize(w["text"], lang), graphemes=graphemes(w["text"], lang))
            w["patterns"] = [p["id"] for p in cfg.get("patterns", []) if set(p["sounds"]) & set(w["sounds"])]
            words[w["id"]] = w
    return content, words


CONTENT, WORDS = _load()
