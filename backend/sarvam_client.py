"""Thin wrappers around the Sarvam REST APIs used by SpeechHab.

Products used:
  1. Saaras speech-to-text    POST /speech-to-text
  2. Bulbul text-to-speech    POST /text-to-speech  (model is configurable, so the
                                                     newest model can be dropped in)
  3. Sarvam chat (105B)       POST /v2/chat/completions  (caregiver summaries)
  4. Instant voice cloning    POST /voices/create, POST /voices/clone  (beta)

Without SARVAM_API_KEY the app runs in mock mode: TTS returns a short tone,
STT uses a transcript supplied by the caller, chat uses a template.
"""
from __future__ import annotations

import base64
import io
import math
import os
import struct
import wave

import requests

BASE = os.getenv("SARVAM_BASE_URL", "https://api.sarvam.ai")
TIMEOUT = 40


def api_key() -> str | None:
    return os.getenv("SARVAM_API_KEY") or None


def is_mock() -> bool:
    return api_key() is None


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
    pass


def _check(resp: requests.Response, what: str) -> dict:
    if resp.status_code >= 400:
        raise SarvamError(f"{what} failed ({resp.status_code}): {resp.text[:300]}")
    return resp.json()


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
        r = requests.post(f"{BASE}/voices/clone", headers=_headers(), timeout=TIMEOUT,
                          json={"voice_id": voice_id, "text": text, "language_code": lang})
        data = _check(r, "voice clone synthesis")
        return base64.b64decode(data.get("audio_b64") or data.get("audio"))
    payload = {
        "text": text,
        "language_code": lang,
        "model": model or os.getenv("SARVAM_TTS_MODEL", "bulbul:v3"),
        "speaker": speaker or os.getenv("SARVAM_TTS_SPEAKER", "shubh"),
        "pace": pace,
    }
    r = requests.post(f"{BASE}/text-to-speech", headers=_headers(), json=payload, timeout=TIMEOUT)
    data = _check(r, "text-to-speech")
    return base64.b64decode(data["audios"][0])


# ------------------------------------------------------------------ STT
def speech_to_text(audio: bytes, filename: str, lang: str, mock_transcript: str | None = None) -> dict:
    """Verbatim transcription with Saaras. Audio must be at most 30 seconds."""
    if is_mock():
        return {"transcript": mock_transcript or "", "language_code": lang, "mock": True}
    files = {"file": _audio_part(filename or "audio.webm", audio)}
    data = {"model": "saaras:v4", "mode": "verbatim", "language_code": lang}
    r = requests.post(f"{BASE}/speech-to-text", headers=_headers(), files=files, data=data, timeout=TIMEOUT)
    out = _check(r, "speech-to-text")
    return {"transcript": out.get("transcript", ""), "language_code": out.get("language_code", lang), "mock": False}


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
    r = requests.post(f"{BASE}/v2/chat/completions", headers=headers, json=body, timeout=TIMEOUT)
    return (_check(r, "chat")["choices"][0]["message"]["content"] or "").strip()


# ------------------------------------------------------------------ Voice cloning (beta)
def create_family_voice(audio: bytes, filename: str, name: str, lang: str) -> str:
    """Save a family member's voice from a 10 to 15 second reference clip. Returns voice_id."""
    if is_mock():
        return "mock-voice"
    files = {"file": _audio_part(filename or "ref.wav", audio)}
    r = requests.post(f"{BASE}/voices/create", headers=_headers(), files=files,
                      data={"name": name, "language": lang}, timeout=TIMEOUT)
    data = _check(r, "voice creation")
    # response shape: the SDK exposes created.data.voice_id
    return (data.get("data") or data).get("voice_id")
