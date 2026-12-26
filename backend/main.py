from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Must run before sarvam_client is imported: it reads settings at import time.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from . import profile as prof
from . import sarvam_client as sarvam
from .phonemes import letter_for, phonemize, register_english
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
        # Tags are worked out from the sound rules, so they cannot drift from the word list.
        _w["sounds"] = phonemize(_w["text"], _lang)
        _w["patterns"] = [_p["id"] for _p in _cfg.get("patterns", []) if set(_p["sounds"]) & set(_w["sounds"])]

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
    have = {r["name"] for r in con.execute("PRAGMA table_info(attempts)")}
    for col, kind in (("session", "TEXT"), ("kind", "TEXT"), ("mock", "INTEGER")):
        if col not in have:  # databases made before Day 2
            con.execute(f"ALTER TABLE attempts ADD COLUMN {col} {kind}")
    return con


def _day(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def load_attempts(user: str, lang: str) -> list[dict]:
    """Oldest first. Simulated attempts never mix with real ones."""
    con = db()
    rows = con.execute("SELECT * FROM attempts WHERE user=? AND lang=? AND COALESCE(mock, 0)=? ORDER BY ts",
                       (user, lang, int(sarvam.is_mock()))).fetchall()
    con.close()
    return [{**dict(r), "sounds": json.loads(r["sounds"]), "session": r["session"] or _day(r["ts"])} for r in rows]


def language(lang: str) -> dict:
    if lang not in CONTENT:
        raise HTTPException(404, "unknown language")
    return CONTENT[lang]


# ------------------------------------------------------------------ config / content
@app.get("/api/config")
def config():
    return {
        "mock": sarvam.is_mock(),
        "tts_model": os.getenv("SARVAM_TTS_MODEL", "bulbul:v3"),
        "languages": [{"code": c, "label": v["label"], "native": v["native"], "ui": v["ui"],
                       "checkin": bool(v.get("checkin"))}
                      for c, v in CONTENT.items()],
    }


@app.get("/api/words")
def words(lang: str):
    return language(lang)["words"]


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
    "hi": {"ट": "त", "त": "ट", "ख": "क", "फ": "प", "भ": "ब", "ड": "द", "द": "ड", "घ": "ग", "ग": "क", "ब": "प",
           "श": "स", "स": "श", "र": "ल", "ल": "र"},
    "ta": {"ழ": "ல", "ல": "ழ", "ண": "ன", "ந": "ண", "ற": "ல"},
    "en": {"three": "free", "thank": "tank", "very": "wary", "wary": "very", "ship": "sheep", "sheep": "ship"},
}


def _mutate(word: dict, lang: str) -> str:
    """A believable wrong attempt for demo mode: swap the word's focus sound if we can."""
    text, swaps = word["text"], _SWAPS.get(lang.split("-")[0], {})
    letters = sorted((a for a in swaps if a in text),
                     key=lambda a: phonemize(a, lang)[:1] != [word.get("focus")])
    if letters:
        return text.replace(letters[0], swaps[letters[0]], 1)
    return text[:-1] if len(text) > 2 else text


# ------------------------------------------------------------------ attempt
@app.post("/api/attempt")
async def attempt(
    word_id: str = Form(...),
    lang: str = Form(...),
    user: str = Form("guest"),
    cue_level: int = Form(0),
    mock: str = Form("right"),
    session: str = Form(""),
    kind: str = Form("practice"),
    audio: UploadFile | None = File(None),
):
    word = WORDS.get(word_id)
    if not word or word["lang"] != lang:
        raise HTTPException(404, "unknown word")
    blob = await audio.read() if audio else b""
    mock_transcript = word["text"] if mock == "right" else _mutate(word, lang)
    if not sarvam.is_mock() and not blob:
        raise HTTPException(400, "no audio received")
    try:
        result = get_backend().score(word["text"], blob, audio.filename if audio else "", lang, mock_transcript)
    except sarvam.SarvamError as e:
        raise HTTPException(502, str(e))
    if not result["usable"]:
        return result  # bad data is never stored
    con = db()
    con.execute("INSERT INTO attempts (user,lang,word_id,ts,accuracy,perfect,cue_level,sounds,session,kind,mock) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (user, lang, word_id, time.time(), result["accuracy"], int(result["perfect"]), cue_level,
                 json.dumps(result["sounds"], ensure_ascii=False), session or None, kind, int(result["mock"])))
    con.commit()
    con.close()
    return result


# ------------------------------------------------------------------ progress
def _progress(user: str, lang: str) -> dict:
    rows = load_attempts(user, lang)
    per_sound: dict[str, list[int]] = {}
    daily: dict[str, list[float]] = {}
    for r in rows:
        daily.setdefault(_day(r["ts"]), []).append(r["accuracy"])
        for s in r["sounds"]:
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


# ------------------------------------------------------------------ check-in, profile, plan
@app.get("/api/checkin/next")
def checkin_next(lang: str, session: str, user: str = "guest", skip: str = ""):
    cfg = language(lang)
    if not cfg.get("checkin"):
        raise HTTPException(404, "no check-in for this language yet")
    done = [a for a in load_attempts(user, lang) if a["session"] == session]
    skipped = [w for w in skip.split(",") if w]
    word_id = prof.next_checkin_word(cfg["words"], cfg["checkin"], done, skipped)
    return {"word": WORDS.get(word_id), "step": len(done) + len(skipped) + 1, "most": prof.MAX_CHECKIN}


def _profile(user: str, lang: str) -> dict:
    cfg = language(lang)
    attempts = load_attempts(user, lang)
    result = prof.build_profile(attempts, cfg.get("patterns", []))
    for s in result["sounds"]:
        s["letter"] = letter_for(s["sound"], lang)
        s["heard_letter"] = letter_for(s["often_heard_as"], lang) if s["often_heard_as"] else None
    result["checked_in"] = any(a["kind"] == "checkin" for a in attempts)
    return result


@app.get("/api/profile")
def profile(lang: str, user: str = "guest"):
    return _profile(user, lang)


@app.get("/api/session")
def session(lang: str, user: str = "guest", n: int = Query(4, ge=1, le=20)):
    cfg = language(lang)
    plan = prof.build_session(cfg["words"], _profile(user, lang), cfg.get("patterns", []), n)
    plan["items"] = [{**WORDS[i["id"]], "kind": i["kind"], "pace": i["pace"]} for i in plan["items"]]
    return plan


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
