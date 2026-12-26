"""Live API smoke test: text to speech -> speech to text in each language, then one chat call.

Run from the repo root:  python scripts/smoke.py
Uses the real key from .env and spends a few credits.
"""
from __future__ import annotations

import sys
import unicodedata
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
load_dotenv(ROOT / ".env")  # before sarvam_client, which reads settings at import time

from backend import sarvam_client as sarvam  # noqa: E402

# Short sentences, not single words: this checks the APIs work, not how well single words are heard.
PHRASES = {"hi-IN": "मुझे पानी चाहिए", "ta-IN": "எனக்கு தண்ணீர் வேண்டும்", "en-IN": "I would like some water"}


def normalise(text: str) -> str:
    """Ignore case, spacing and punctuation. Combining vowel signs are kept."""
    return "".join(c for c in text.lower() if unicodedata.category(c)[0] in "LMN")


def main() -> int:
    if sarvam.is_mock():
        print("SARVAM_API_KEY is not set: nothing to test.")
        return 1
    failures = 0
    for lang, text in PHRASES.items():
        try:
            audio = sarvam.text_to_speech(text, lang)
            heard = sarvam.speech_to_text(audio, "smoke.wav", lang)["transcript"]
            ok = normalise(text) == normalise(heard)
            print(f"{'PASS' if ok else 'FAIL'}  {lang}  said {text!r}, heard {heard!r}")
        except Exception as e:  # report every language, even if one breaks
            ok = False
            print(f"FAIL  {lang}  {type(e).__name__}: {e}")
        failures += not ok
    try:
        reply = sarvam.chat("Reply in one short sentence.", "Say hello in Hindi.")
        print(f"{'PASS' if reply else 'FAIL'}  chat  {reply!r}")
        failures += not reply
    except Exception as e:
        print(f"FAIL  chat  {type(e).__name__}: {e}")
        failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
