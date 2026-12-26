from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Must run before sarvam_client is imported: it reads settings at import time.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from . import sarvam_client as sarvam
from .phonemes import register_english
from .scoring import register_accepted
from .scoring_backends import get_backend

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = DATA / "cache"
DB_PATH = Path(os.getenv("SPEECHHAB_DB", DATA / "speechhab.db"))
CACHE.mkdir(parents=True, exist_ok=True)

CONTENT = json.loads((DATA / "words.json").read_text(encoding="utf-8"))["languages"]
WORDS: dict[str, dict] = {}
for _lang, _cfg in CONTENT.items():
    register_accepted(_lang, _cfg.get("accepted", {}))
    for _text, _phones in _cfg.get("lexicon", {}).items():  # likely mishearings, so they can be scored
        register_english(_text, _phones)
    for _w in _cfg["words"]:
        _w["lang"] = _lang
        WORDS[_w["id"]] = _w
        if _w.get("phonemes"):
            register_english(_w["text"], _w["phonemes"])

app = FastAPI(title="SpeechHab")


# ------------------------------------------------------------------ storage
def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS attempts (
        id INTEGER PRIMARY KEY, user TEXT, lang TEXT, word_id TEXT, ts REAL,
        accuracy REAL, perfect INTEGER, cue_level INTEGER, sounds TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS voices (
        user TEXT, lang TEXT, name TEXT, voice_id TEXT, ts REAL)""")
    return con


# ------------------------------------------------------------------ config / content
@app.get("/api/config")
def config():
    return {
        "mock": sarvam.is_mock(),
        "tts_model": os.getenv("SARVAM_TTS_MODEL", "bulbul:v3"),
        "languages": [{"code": c, "label": v["label"], "native": v["native"], "ui": v["ui"]}
                      for c, v in CONTENT.items()],
    }


@app.get("/api/words")
def words(lang: str):
    if lang not in CONTENT:
        raise HTTPException(404, "unknown language")
    return CONTENT[lang]["words"]


# ------------------------------------------------------------------ text to speech (cached)
class TTSRequest(BaseModel):
    text: str
    lang: str
    pace: float = 1.0
    voice_id: str | None = None


@app.post("/api/tts")
def tts(req: TTSRequest):
    key = hashlib.sha256(f"{req.text}|{req.lang}|{req.pace}|{req.voice_id}|{os.getenv('SARVAM_TTS_MODEL','')}|{sarvam.is_mock()}".encode()).hexdigest()
    path = CACHE / f"{key}.wav"
    if not path.exists():
        try:
            path.write_bytes(sarvam.text_to_speech(req.text, req.lang, req.pace, req.voice_id))
        except sarvam.SarvamError as e:
            raise HTTPException(502, str(e))
    return Response(path.read_bytes(), media_type="audio/wav")


# ------------------------------------------------------------------ mock helpers
_SWAPS = {
    "hi": {"ट": "त", "त": "ट", "ख": "क", "फ": "प", "ड": "द", "द": "ड", "घ": "ग"},
    "ta": {"ழ": "ல", "ல": "ழ", "ண": "ன", "ந": "ன", "ற": "ர"},
    "en": {"th": "s", "v": "w", "w": "v", "ee": "i"},
}


def _mutate(text: str, lang: str) -> str:
    swaps = _SWAPS.get(lang.split("-")[0], {})
    for a, b in swaps.items():
        if a in text:
            return text.replace(a, b, 1)
    return text[:-1] if len(text) > 2 else text


# ------------------------------------------------------------------ attempt
@app.post("/api/attempt")
async def attempt(
    word_id: str = Form(...),
    lang: str = Form(...),
    user: str = Form("guest"),
    cue_level: int = Form(0),
    mock: str = Form("right"),
    audio: UploadFile | None = File(None),
):
    word = WORDS.get(word_id)
    if not word or word["lang"] != lang:
        raise HTTPException(404, "unknown word")
    blob = await audio.read() if audio else b""
    mock_transcript = word["text"] if mock == "right" else _mutate(word["text"], lang)
    if not sarvam.is_mock() and not blob:
        raise HTTPException(400, "no audio received")
    try:
        result = get_backend().score(word["text"], blob, audio.filename if audio else "", lang, mock_transcript)
    except sarvam.SarvamError as e:
        raise HTTPException(502, str(e))
    if not result["usable"]:
        return result  # bad data is never stored
    con = db()
    con.execute("INSERT INTO attempts (user,lang,word_id,ts,accuracy,perfect,cue_level,sounds) VALUES (?,?,?,?,?,?,?,?)",
                (user, lang, word_id, time.time(), result["accuracy"], int(result["perfect"]), cue_level,
                 json.dumps(result["sounds"], ensure_ascii=False)))
    con.commit()
    con.close()
    return result


# ------------------------------------------------------------------ progress
def _progress(user: str, lang: str) -> dict:
    con = db()
    rows = con.execute("SELECT * FROM attempts WHERE user=? AND lang=? ORDER BY ts", (user, lang)).fetchall()
    con.close()
    per_sound: dict[str, list[int]] = {}
    daily: dict[str, list[float]] = {}
    for r in rows:
        day = time.strftime("%Y-%m-%d", time.localtime(r["ts"]))
        daily.setdefault(day, []).append(r["accuracy"])
        for s in json.loads(r["sounds"]):
            if s["expected"]:
                per_sound.setdefault(s["expected"], []).append(1 if s["status"] == "ok" else 0)
    return {
        "attempts": len(rows),
        "daily": [{"day": d, "accuracy": round(sum(v) / len(v), 3), "n": len(v)} for d, v in sorted(daily.items())],
        "sounds": sorted(
            [{"sound": k, "accuracy": round(sum(v) / len(v), 3), "n": len(v)} for k, v in per_sound.items()],
            key=lambda x: x["accuracy"]),
    }


@app.get("/api/progress")
def progress(user: str = "guest", lang: str = "hi-IN"):
    return _progress(user, lang)


# ------------------------------------------------------------------ caregiver report (Sarvam chat)
class ReportRequest(BaseModel):
    user: str = "guest"
    lang: str = "hi-IN"
    report_language: str = "Hindi"


@app.post("/api/report")
def report(req: ReportRequest):
    p = _progress(req.user, req.lang)
    if p["attempts"] == 0:
        return {"text": "No practice yet. Once there are a few attempts, a summary will appear here.", "mock": sarvam.is_mock()}
    hardest = p["sounds"][:2]
    best = p["sounds"][-1:] if len(p["sounds"]) > 2 else []
    facts = (f"Attempts: {p['attempts']}. Daily accuracy: {p['daily']}. "
             f"Sounds needing most practice: {hardest}. Strongest sound: {best}.")
    system = ("You write short, warm, plain-language progress notes for the family of a person doing speech therapy. "
              "No jargon, no medical claims, no diagnosis. Say what improved, what to keep practising, and one kind "
              "encouragement. Maximum 5 sentences.")
    try:
        text = sarvam.chat(system, f"Write the note in {req.report_language}. Data: {facts}")
    except sarvam.SarvamError as e:
        raise HTTPException(502, str(e))
    if not text:  # mock mode
        weak = ", ".join(s["sound"] for s in hardest) or "a few sounds"
        text = (f"[Demo summary] {p['attempts']} attempts so far. Keep practising: {weak}. "
                "Short, relaxed sessions are working well.")
    return {"text": text, "mock": sarvam.is_mock()}


# ------------------------------------------------------------------ family voice
@app.post("/api/family-voice")
async def family_voice(audio: UploadFile = File(...), name: str = Form(...), lang: str = Form("hi-IN"),
                       user: str = Form("guest"), consent: str = Form("no")):
    if consent != "yes":
        raise HTTPException(400, "The voice owner must agree to this recording being used as a practice voice.")
    try:
        voice_id = sarvam.create_family_voice(await audio.read(), audio.filename or "ref.wav", name, lang)
    except sarvam.SarvamError as e:
        raise HTTPException(502, str(e))
    con = db()
    con.execute("INSERT INTO voices VALUES (?,?,?,?,?)", (user, lang, name, voice_id, time.time()))
    con.commit()
    con.close()
    return {"voice_id": voice_id, "name": name}


@app.get("/api/family-voice")
def list_family_voices(user: str = "guest"):
    con = db()
    rows = con.execute("SELECT name, voice_id, lang FROM voices WHERE user=? ORDER BY ts DESC", (user,)).fetchall()
    con.close()
    return [dict(r) for r in rows]


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
