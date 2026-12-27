"""Thin wrappers around the Sarvam REST APIs used by SpeechHab.

Products used:
  1. Saaras speech-to-text    POST /speech-to-text
  2. Bulbul text-to-speech    POST /text-to-speech  (model is configurable, so the
                                                     newest model can be dropped in)
  3. Sarvam chat (105B)       POST /v2/chat/completions  (caregiver summaries)
  4. Instant voice cloning    POST /voices/create, POST /voices/clone, DELETE /voices/delete/{id}  (beta)
  5. Text translation         POST /translate       (what a practice sentence means)
  6. Transliteration          POST /transliterate   (reading help in Roman letters)

Without SARVAM_API_KEY the app runs in mock mode: TTS returns a short tone,
STT uses a transcript supplied by the caller, chat uses a template.
"""
from __future__ import annotations

import base64
import io
import logging
import math
import os
import struct
import time
import wave
from contextvars import ContextVar

import requests

BASE = os.getenv("SARVAM_BASE_URL", "https://api.sarvam.ai")
TIMEOUT = 30
RETRY_ON = {429, 503}
RETRY_WAITS = (0.5, 1.5)  # seconds before the 2nd and 3rd try
log = logging.getLogger("speechhab.sarvam")
force_mock: ContextVar[bool] = ContextVar("force_mock", default=False)  # set per request (demo mode)


def api_key() -> str | None:
    return os.getenv("SARVAM_API_KEY") or None


def is_mock() -> bool:
    return force_mock.get() or api_key() is None


def _headers() -> dict:
    return {"api-subscription-key": api_key() or ""}


_AUDIO_TYPES = {
    ".webm": "audio/webm", ".mp4": "audio/mp4", ".m4a": "audio/mp4", ".wav": "audio/wav",
    ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".aac": "audio/aac", ".flac": "audio/flac",
}


def _audio_part(filename: str, audio: bytes) -> tuple[str, bytes, str]:
    """Multipart file entry with an explicit content type, which Sarvam requires."""
    ext = os.path.splitext(filename)[1].lower()
    return filename, audio, _AUDIO_TYPES.get(ext, "application/octet-stream")


class SarvamError(RuntimeError):
    """`message` is safe to show to a person. The technical reason goes to the log."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


_MESSAGES = {
    402: "The voice service has run out of credits for now. You can keep exploring in demo mode.",
    429: "The voice service is busy. Please wait a moment and try again.",
    503: "The voice service is busy. Please wait a moment and try again.",
}


def _request(what: str, method: str, path: str, **kwargs) -> dict:
    """One Sarvam call, with retries when busy. Logs timing and status only: no text, no audio."""
    status = None
    for wait in (*RETRY_WAITS, None):
        start = time.monotonic()
        try:
            resp = requests.request(method, f"{BASE}{path}", timeout=TIMEOUT,
                                    **{"headers": _headers(), **kwargs})
        except requests.RequestException as e:
            log.warning("%s failed: %s after %d ms", what, type(e).__name__, (time.monotonic() - start) * 1000)
            raise SarvamError("We could not reach the voice service. Please check the connection and try again.") from e
        status = resp.status_code
        log.info("%s %d in %d ms", what, status, (time.monotonic() - start) * 1000)
        if status < 400:
            return resp.json() if resp.content else {}
        if status not in RETRY_ON or wait is None:
            break
        time.sleep(wait)
    try:
        log.warning("%s error code: %s", what, resp.json()["error"]["code"])
    except (ValueError, KeyError, TypeError):
        pass
    raise SarvamError(_MESSAGES.get(status, "The voice service had a problem. Please try again."), status)


# ------------------------------------------------------------------ TTS
def _tone_wav(seconds: float = 0.6, freq: float = 440.0, rate: int = 22050) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = bytearray()
        for i in range(int(seconds * rate)):
            env = min(1.0, i / 800, (int(seconds * rate) - i) / 800)
            frames += struct.pack("<h", int(9000 * env * math.sin(2 * math.pi * freq * i / rate)))
        w.writeframes(bytes(frames))
    return buf.getvalue()


def text_to_speech(text: str, lang: str, pace: float = 1.0, voice_id: str | None = None,
                   speaker: str | None = None, model: str | None = None) -> bytes:
    """Return WAV bytes. Uses a cloned family voice when voice_id is given."""
    if is_mock():
        return _tone_wav()
    if voice_id:
        # This endpoint takes form fields, not JSON. (None, value) makes requests send multipart.
        fields = {"voice_id": voice_id, "text": text, "language_code": lang, "pace": str(pace)}
        data = _request("voice clone speech", "POST", "/voices/clone", files={k: (None, v) for k, v in fields.items()})
        return base64.b64decode(data.get("audio_b64") or data.get("audio"))
    payload = {
        "text": text,
        "language_code": lang,
        "model": model or os.getenv("SARVAM_TTS_MODEL", "bulbul:v3"),
        "speaker": speaker or os.getenv("SARVAM_TTS_SPEAKER", "shubh"),
        "pace": pace,
    }
    data = _request("text to speech", "POST", "/text-to-speech", json=payload)
    return base64.b64decode(data["audios"][0])


# ------------------------------------------------------------------ STT
def speech_to_text(audio: bytes, filename: str, lang: str, mock_transcript: str | None = None, timing: bool = False) -> dict:
    """Verbatim transcription with Saaras. Audio must be at most 30 seconds. `timing` adds start and end per word."""
    if is_mock():
        return {"transcript": mock_transcript or "", "language_code": lang, "mock": True, "words": []}
    files = {"file": _audio_part(filename or "audio.webm", audio)}
    data = {"model": "saaras:v4", "mode": "verbatim", "language_code": lang}
    if timing:
        data["timestamp_granularity"] = "word"
    out = _request("speech to text", "POST", "/speech-to-text", files=files, data=data)
    return {"transcript": out.get("transcript", ""), "language_code": out.get("language_code", lang), "mock": False,
            "words": out.get("words") or []}


# ------------------------------------------------------------------ Chat
def chat(system: str, user: str, max_tokens: int = 2048) -> str:
    # Reasoning tokens count toward max_tokens: a low limit can leave the visible reply empty.
    if is_mock():
        return ""
    headers = {**_headers(), "Authorization": f"Bearer {api_key()}"}
    body = {
        "model": os.getenv("SARVAM_CHAT_MODEL", "sarvam-105b-conversations"),
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0.4,
        "max_tokens": max_tokens,
    }
    reply = _request("chat", "POST", "/v2/chat/completions", headers=headers, json=body)
    return (reply["choices"][0]["message"]["content"] or "").strip()


# ------------------------------------------------------------------ Translation and transliteration
def translate(text: str, source: str, target: str) -> str:
    if is_mock() or source == target:
        return ""
    return _request("translate", "POST", "/translate", json={
        "input": text, "source_language_code": source, "target_language_code": target,
        "model": "mayura:v1", "mode": "formal"})["translated_text"].strip()


def to_roman(text: str, source: str) -> str:
    """Reading help for people who speak the language but do not read its script."""
    if is_mock() or source.startswith("en"):
        return ""
    return _request("transliterate", "POST", "/transliterate", json={
        "input": text, "source_language_code": source, "target_language_code": "en-IN"})["transliterated_text"].strip()


# ------------------------------------------------------------------ Voice cloning (beta)
def create_family_voice(audio: bytes, filename: str, name: str, lang: str) -> str:
    """Save a family member's voice from a 10 to 15 second reference clip. Returns voice_id."""
    if is_mock():
        return "mock-voice"
    files = {"file": _audio_part(filename or "ref.wav", audio)}
    data = _request("voice create", "POST", "/voices/create", files=files, data={"name": name, "language": lang})
    return data["data"]["voice_id"]


def delete_family_voice(voice_id: str) -> None:
    if voice_id == "mock-voice":
        return
    try:
        _request("voice delete", "DELETE", f"/voices/delete/{voice_id}")
    except SarvamError as e:
        if e.status != 404:  # already gone is fine
            raise
