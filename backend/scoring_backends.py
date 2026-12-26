"""Two ways to hear an attempt, behind one interface.

- TranscriptBackend: Saaras verbatim transcript, turned into sounds by our letter-to-sound rules.
- AudioBackend: a phoneme recognizer that works on the audio itself (optional, experimental).

scripts/eval_pairs.py compares them. SPEECHHAB_SCORING=transcript|audio picks one for the app.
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


def get_backend(name: str | None = None) -> ScoringBackend:
    name = name or os.getenv("SPEECHHAB_SCORING", "transcript")
    if name == "audio" and not sarvam.is_mock():
        return AudioBackend()
    return TranscriptBackend()
