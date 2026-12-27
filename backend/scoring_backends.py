"""Two ways to hear an attempt, behind one interface.

- TranscriptBackend: Saaras verbatim transcript, turned into sounds by our letter-to-sound rules.
- AudioBackend: a phoneme recognizer that works on the audio itself (optional, experimental).
- EnsembleBackend: both. Where they disagree, the sound is "not sure" (optional, see eval/RESULTS.md).

scripts/eval_pairs.py compares them. SPEECHHAB_SCORING=transcript|audio|both picks one for the app.
"""
from __future__ import annotations

import os
from typing import Protocol

from . import sarvam_client as sarvam
from .scoring import compare, score_attempt


class ScoringBackend(Protocol):
    name: str

    def score(self, target: str, audio: bytes, filename: str, lang: str,
              mock_transcript: str | None = None) -> dict:
        """Return a scoring.compare() result plus `transcript` and `mock`."""


class TranscriptBackend:
    name = "transcript"

    def score(self, target, audio, filename, lang, mock_transcript=None):
        stt = sarvam.speech_to_text(audio, filename, lang, mock_transcript)
        return {**score_attempt(target, stt["transcript"], lang),
                "transcript": stt["transcript"], "mock": stt["mock"]}


class AudioBackend:
    name = "audio"

    def score(self, target, audio, filename, lang, mock_transcript=None):
        from . import audio_phonemes as ap  # heavy optional dependency, loaded only when used
        from .phonemes import phonemize
        heard = ap.recognize(audio)
        result = compare(phonemize(target, lang), heard, lang, same=ap.same_sound)
        return {**result, "transcript": " ".join(heard), "mock": False}


def merge(transcript: dict, audio: dict) -> dict:
    """Keep a sound's result only when both backends agree on whether it was clear."""
    heard_clear = [s["status"] == "ok" for s in audio["sounds"] if s["expected"]]
    sounds, at = [], 0
    for s in transcript["sounds"]:
        if s["expected"]:
            agree = (s["status"] == "ok") == heard_clear[at]
            s = s if agree or s["status"] == "unsure" else {**s, "status": "unsure", "hint": ""}
            at += 1
        sounds.append(s)
    judged = [s for s in sounds if s["expected"] and s["status"] != "unsure"]
    ok = sum(s["status"] == "ok" for s in judged)
    return {**transcript, "sounds": sounds, "accuracy": round(ok / len(judged), 3) if judged else 0.0,
            "perfect": all(s["status"] == "ok" for s in sounds),
            "unsure": ok == len(judged) < len(sounds) and all(s["expected"] for s in sounds),
            "first_problem": next((s for s in judged if s["status"] != "ok"), None)}


class EnsembleBackend:
    name = "both"

    def score(self, target, audio, filename, lang, mock_transcript=None):
        first = TranscriptBackend().score(target, audio, filename, lang)
        return merge(first, AudioBackend().score(target, audio, filename, lang)) if first["usable"] else first


def get_backend(name: str | None = None) -> ScoringBackend:
    name = name or os.getenv("SPEECHHAB_SCORING", "transcript")
    if name == "audio" and not sarvam.is_mock():
        return AudioBackend()
    if name == "both" and not sarvam.is_mock():
        return EnsembleBackend()
    return TranscriptBackend()
