"""SpeechHab API. The rules live in scoring.py and profile.py; this file only connects them."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import os
import shutil
import time
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Must run before sarvam_client is imported: it reads settings at import time.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from . import auth, care, games, guard, path, sample, storage
from . import profile as prof
from . import sarvam_client as sarvam
from . import sentences as sent
from .auth import FormUser, User
from .content import CONTENT, DATA, ROOT, WORDS
from .phonemes import clean_words, letter_for, phonemize, sound_of, sound_tip
from .scoring import compare, mark_letters, score_attempt
from .scoring_backends import get_backend
from .storage import day_of, db, load_attempts, load_checkins, save_attempt, save_checkin

CACHE = Path(os.getenv("SPEECHHAB_CACHE", DATA / "cache"))
AUDIO = DATA / "audio"  # word recordings that Saaras has already checked (scripts/validate_pair_audio.py)
BUNDLED_MODEL = "bulbul:v3"
MAX_AUDIO = 6_000_000
CONSENT_TEXT = "The person speaking agreed to this recording being used as a practice voice"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
app = FastAPI(title="SpeechHab")


class DemoMode:
    """The app sends X-Demo: 1 after a daily cap is reached. That request then costs nothing."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            sarvam.force_mock.set(dict(scope["headers"]).get(b"x-demo") == b"1")
        await self.inner(scope, receive, send)


app.add_middleware(DemoMode)
app.add_middleware(auth.ReadCookie)
app.include_router(auth.api)


@app.exception_handler(sarvam.SarvamError)
def sarvam_failed(_: Request, e: sarvam.SarvamError):
    code = "demo" if e.status == 402 else "retry"  # out of credits: carry on in demo mode
    return JSONResponse({"detail": {"code": code, "message": str(e)}}, status_code=503)


def language(lang: str) -> dict:
    if lang not in CONTENT:
        raise HTTPException(404, "unknown language")
    return CONTENT[lang]


def attempts_of(user: str, lang: str) -> list[dict]:
    cfg = language(lang)
    found = sample.attempts(cfg) if user == sample.USER else load_attempts(user, lang, sarvam.is_mock())
    return prof.relabel(found, cfg["patterns"])


def rows_of(table: str, user: str, lang: str) -> list[dict]:
    return [] if user == sample.USER else storage.rows(table, user, lang, sarvam.is_mock())


def real_user(user: str) -> str:
    if user == sample.USER:
        raise HTTPException(400, "Demo data cannot be changed.")
    return user


def read_audio(audio: UploadFile | None) -> bytes:
    blob = audio.file.read(MAX_AUDIO + 1) if audio else b""
    if len(blob) > MAX_AUDIO:
        raise HTTPException(413, "That recording is too long.")
    return blob


# ------------------------------------------------------------------ config / content
# Checked recordings can be fetched as plain files, which lets the browser keep them for weak connections.
_USE_BUNDLED = sarvam.is_mock() or os.getenv("SARVAM_TTS_MODEL", BUNDLED_MODEL) == BUNDLED_MODEL
for _w in WORDS.values():
    _w["audio"] = _USE_BUNDLED and (AUDIO / f"{_w['id']}.wav").exists()


@app.get("/health")
def health():
    with db() as con:
        con.execute("SELECT 1")
    return {"ok": True}


@app.get("/api/config")
def config(request: Request):
    return {
        "mock": sarvam.is_mock(),
        "limited": not sarvam.is_mock() and guard.is_over("attempt", request),
        "consent_text": CONSENT_TEXT,
        "account": auth.current(),
        "languages": [{"code": c, "label": v["label"], "native": v["native"], "ui": v["ui"],
                       "checkin": bool(v.get("checkin")), "pairs": any(p["tts_verified"] for p in v.get("pairs", []))}
                      for c, v in CONTENT.items()],
    }


class Setup(BaseModel):
    user: User
    langs: list[str] = Field(min_length=1, max_length=len(CONTENT))
    minutes: Literal[3, 5, 10]


@app.post("/api/setup")
def setup(req: Setup):
    """What an account practises and for how long, so it is the same on every device. Without an account the browser keeps it."""
    if not auth.is_account(req.user):
        raise HTTPException(400, "Please log in first.")
    langs = list(dict.fromkeys(req.langs))
    for lang in langs:
        language(lang)
    with db() as con:
        storage.put(con, "prefs", "user", user=req.user, langs=",".join(langs), minutes=req.minutes)
    return {"ok": True}


@app.get("/api/words")
def words(lang: str):
    return language(lang)["words"]


# ------------------------------------------------------------------ text to speech (cached)
class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    lang: str
    pace: float = Field(1.0, ge=0.5, le=2.0)
    voice_id: str | None = None
    user: User = "guest"


def _bundled(text: str, lang: str) -> Path | None:
    if os.getenv("SARVAM_TTS_MODEL", BUNDLED_MODEL) != BUNDLED_MODEL and not sarvam.is_mock():
        return None
    word = next((w for w in language(lang)["words"] if w["text"] == text), None)
    path = AUDIO / f"{word['id']}.wav" if word else None
    return path if path and path.exists() else None


def _voice_folder(voice_id: str) -> Path:
    return CACHE / ("voice-" + hashlib.sha256(voice_id.encode()).hexdigest()[:16])


@app.post("/api/tts")
def tts(req: TTSRequest, request: Request):
    folder = CACHE
    if req.voice_id:
        with db() as con:
            if not con.execute("SELECT 1 FROM voices WHERE user=? AND voice_id=?", (req.user, req.voice_id)).fetchone():
                raise HTTPException(404, "That voice is not saved here.")
        folder = _voice_folder(req.voice_id)
    elif bundled := _bundled(req.text, req.lang):
        return FileResponse(bundled, media_type="audio/wav")
    setup = f"{os.getenv('SARVAM_TTS_MODEL', '')}|{os.getenv('SARVAM_TTS_SPEAKER', '')}"
    key = hashlib.sha256(f"{req.text}|{req.lang}|{req.pace}|{setup}".encode()).hexdigest()
    path = folder / f"{key}.wav"
    if path.exists():  # a cached word is never paid for twice, and still plays in demo mode
        return FileResponse(path, media_type="audio/wav")
    guard.spend("tts", request)
    audio = sarvam.text_to_speech(req.text, req.lang, req.pace, req.voice_id)
    if not sarvam.is_mock():  # demo tones are not worth keeping, and must not hide the real voice later
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
    return Response(audio, media_type="audio/wav")


# ------------------------------------------------------------------ mock helpers
_SWAPS = {
    "hi": {"ट": "त", "त": "ट", "ख": "क", "फ": "प", "भ": "ब", "ध": "द", "ड": "द", "द": "ड", "घ": "ग", "ग": "क",
           "ब": "प", "श": "स", "स": "श", "र": "ल", "ल": "र", "क": "ग", "प": "ब"},
    "ta": {"ழ": "ல", "ல": "ழ", "ள": "ல", "ண": "ம", "ந": "ம", "ன": "ம", "ற": "ல", "ர": "ல", "ட": "த", "த": "ட",
           "ப": "ம", "ம": "ப", "வ": "ப", "க": "த"},
    "en": {"three": "free", "thank": "tank", "thumb": "tum", "very": "wary", "wary": "very", "ship": "sheep",
           "sheep": "ship", "fish": "fist", "sun": "shun", "rain": "lane", "lamp": "ramp", "tree": "three",
           "van": "ban", "water": "walter", "shoe": "sea", "chair": "share"},
}


def _mutate(word: dict, lang: str) -> str:
    """A believable wrong attempt for demo mode: swap the word's focus sound if we can."""
    text, swaps = word["text"], CONTENT[lang].get("demo_swaps") or _SWAPS.get(lang.split("-")[0], {})
    if text in swaps:
        return swaps[text]
    if lang.startswith("en"):
        return "tea" if text != "tea" else "sea"
    letters = sorted((a for a in swaps if a in text), key=lambda a: phonemize(a, lang)[:1] != [word.get("focus")])
    return text.replace(letters[0], swaps[letters[0]], 1) if letters else text[:-1]


# ------------------------------------------------------------------ attempt
def with_letters(word: dict, result: dict) -> dict:
    """Say how each letter went, with a tip for the one that was off."""
    lang, letters = word["lang"], mark_letters(word["graphemes"], result["sounds"])
    for g in letters:
        if g["problem"]:
            g["problem"] = {**g["problem"], "tip": sound_tip(g["problem"]["expected"]),
                            "letter": letter_for(g["problem"]["expected"], lang),
                            "heard_letter": letter_for(g["problem"]["heard"], lang) if g["problem"]["heard"] else None}
    return {**result, "letters": letters}


@app.post("/api/attempt")
def attempt(
    request: Request,
    word_id: str = Form(...),
    lang: str = Form(...),
    user: FormUser = "guest",
    cue_level: int = Form(0),
    mock: str = Form("right"),
    session: str = Form(""),
    kind: str = Form("practice"),
    audio: UploadFile | None = File(None),
):
    word = WORDS.get(word_id)
    if not word or word["lang"] != lang:
        raise HTTPException(404, "unknown word")
    real_user(user)
    blob = read_audio(audio)
    if not sarvam.is_mock() and not blob:
        raise HTTPException(400, "No sound was recorded.")
    guard.spend("attempt", request)
    mock_transcript = word["text"] if mock == "right" else _mutate(word, lang)
    result = get_backend().score(word["text"], blob, audio.filename if audio else "", lang, mock_transcript)
    if not result["usable"]:
        return result  # bad data is never stored
    if kind == "name" and not result["unsure"] and result["accuracy"] < games.ENOUGH_LIKE:
        # A picture can have two names. Another word is not a mistake, so it is never stored as one.
        return {**result, "usable": False, "unusable_reason": "another word"}
    save_attempt(user, lang, word_id, result, cue_level, session, kind)
    return with_letters(word, result)


# ------------------------------------------------------------------ progress
def _events(user: str, lang: str, attempts: list[dict]) -> list[dict]:
    """Every completed try in any game. A spoken pick is already an attempt, so only tapped ones are added."""
    return ([{k: a[k] for k in ("session", "ts", "kind", "accuracy")} for a in attempts]
            + [{**p, "kind": "pick", "accuracy": None} for p in rows_of("picks", user, lang) if not p["spoken"]]
            + [{**x, "accuracy": None} for x in rows_of("lines", user, lang)])


def _progress(user: str, lang: str, rows: list[dict] | None = None) -> dict:
    rows = attempts_of(user, lang) if rows is None else rows
    daily: dict[str, list[float]] = {}
    for r in rows:
        daily.setdefault(day_of(r["ts"]), []).append(r["accuracy"])
    today = time.time()
    with db() as con:
        note = con.execute("SELECT text FROM summaries WHERE user=? AND lang=?", (user, lang)).fetchone()
    return {
        "attempts": len(rows),
        "daily": [{"day": d, "accuracy": round(sum(v) / len(v), 3), "n": len(v)} for d, v in sorted(daily.items())],
        "week": [{"day": d, "practised": d in daily} for d in (day_of(today - 86400 * i) for i in range(6, -1, -1))],
        "compare": prof.baseline_vs_now(rows, language(lang)["patterns"]),
        "sessions": path.sessions(_events(user, lang, rows), rows_of("feels", user, lang))[:60],
        "summary": note["text"] if note else None,
        "sample": user == sample.USER,
    }


@app.get("/api/progress")
def progress(user: User = "guest", lang: str = "hi-IN"):
    return _progress(user, lang)


# ------------------------------------------------------------------ check-in, profile, plan
@app.get("/api/checkin/next")
def checkin_next(lang: str, session: str = Query(min_length=1, max_length=64), user: User = "guest", skip: str = ""):
    cfg = language(lang)
    if not cfg.get("checkin"):
        raise HTTPException(404, "no check-in for this language yet")
    done = [a for a in attempts_of(user, lang) if a["session"] == session]
    skipped = [w for w in dict.fromkeys(skip.split(",")) if w in WORDS]
    word_id = prof.next_checkin_word(cfg["words"], cfg["checkin"], done, skipped)
    if user != sample.USER:  # remembered, so someone who stops to rest can carry on later
        save_checkin(user, lang, session, sarvam.is_mock(), skipped, done=word_id is None)
    return {"word": WORDS.get(word_id), "step": len(done) + len(skipped) + 1, "most": prof.MAX_CHECKIN}


def _chart(cfg: dict, lang: str, sounds: list[dict]) -> list[dict]:
    """The consonant chart, one cell per letter, with this person's results filled in."""
    known = {s["sound"]: s for s in sounds}
    unsure = {s for p in cfg["patterns"] if p.get("uncertain") for s in p["sounds"]}
    can_practise = {s for w in cfg["words"] if prof.usable_word(w) for s in w["sounds"]}
    rows = []
    for row in cfg["chart"]:
        cells = row.get("sounds") or [sound_of(x, lang) for x in row["letters"]]
        names = row.get("letters") or [letter_for(s, lang) for s in cells]
        rows.append({"label": row["label"], "cells": [
            {"letter": name, "sound": s, "n": 0, "accuracy": None, "status": "unknown", "heard_letter": None,
             **{k: v for k, v in known.get(s, {}).items() if k in ("n", "accuracy", "status", "heard_letter")},
             "tip": sound_tip(s), "uncertain": s in unsure, "practise": s in can_practise}
            for name, s in zip(names, cells)]})
    return rows


def _profile(user: str, lang: str, attempts: list[dict] | None = None) -> dict:
    cfg = language(lang)
    attempts = attempts_of(user, lang) if attempts is None else attempts
    result = prof.build_profile(attempts, cfg["patterns"])
    for s in result["sounds"]:
        s["letter"] = letter_for(s["sound"], lang)
        s["heard_letter"] = letter_for(s["often_heard_as"], lang) if s["often_heard_as"] else None
    result["chart"] = _chart(cfg, lang, result["sounds"])
    checkins = [] if user == sample.USER else load_checkins(user, lang, sarvam.is_mock())
    result |= prof.checkin_state(attempts, checkins, time.time())
    result["focus"] = [p["label"] for p in prof.pick_targets(result, cfg["patterns"])[0]]
    result["sample"] = user == sample.USER
    return result


@app.get("/api/profile")
def profile(lang: str, user: User = "guest"):
    return _profile(user, lang)


def _pattern(cfg: dict, unit: str) -> dict:
    found = next((p for p in cfg["patterns"] if p["id"] == unit), None)
    if not found:
        raise HTTPException(404, "unknown unit")
    return found


# ------------------------------------------------------------------ learning path
@app.get("/api/path")
def learning_path(lang: str, user: User = "guest"):
    cfg, now = language(lang), time.time()
    profile_now, attempts, lessons = _profile(user, lang), attempts_of(user, lang), rows_of("lessons", user, lang)
    events = _events(user, lang, attempts)
    log = path.sessions(events, [])
    from_others = care.for_person(user, lang)
    return {**from_others, "units": path.build_units(profile_now, cfg.get("pairs", []), lessons),
            "checked_in": profile_now["checked_in"], "checkin_open": profile_now["checkin_open"],
            "focus": profile_now["focus"], "xp": path.xp(events, lessons),
            "seconds_today": path.seconds_today(log, day_of, now),
            "badges": path.badges(log, lessons, profile_now["checked_in"], profile_now),
            "recap": path.recap(log, prof.baseline_vs_now(attempts, cfg["patterns"]), now)}


class Lesson(BaseModel):
    user: User
    lang: str
    unit: str
    step: str = Field(pattern="^(listen|words|sentences|check)$")
    session: str = Field(min_length=1, max_length=64)


@app.post("/api/lesson")
def finish_lesson(req: Lesson):
    """Finished means at least one try was made. How it went does not matter."""
    _pattern(language(req.lang), req.unit)
    real_user(req.user)
    if not any(e["session"] == req.session for e in _events(req.user, req.lang, attempts_of(req.user, req.lang))):
        raise HTTPException(400, "This lesson has no tries yet.")
    storage.add("lessons", user=req.user, lang=req.lang, session=req.session, unit=req.unit, step=req.step, mock=int(sarvam.is_mock()))
    return {"ok": True, "xp": path.XP_LESSON}


class Feel(BaseModel):
    user: User
    lang: str
    session: str = Field(min_length=1, max_length=64)
    score: int = Field(ge=1, le=5)
    note: str = Field("", max_length=200)


@app.post("/api/feel")
def feel(req: Feel):
    language(req.lang)
    real_user(req.user)
    storage.add("feels", **req.model_dump(), mock=int(sarvam.is_mock()))
    return {"ok": True}


@app.get("/api/export.csv")
def export(lang: str, user: User):
    out = io.StringIO()
    table = csv.writer(out)
    table.writerow(["day", "time (IST)", "activity", "word", "sound", "heard as", "result", "demo data"])
    for a in attempts_of(user, lang):
        when = time.gmtime(a["ts"] + storage.IST)
        for s in a["sounds"]:
            table.writerow([time.strftime("%Y-%m-%d", when), time.strftime("%H:%M", when), a["kind"], WORDS[a["word_id"]]["text"],
                            s["expected"] or "", s["heard"] or "", {"ok": "clear", "unsure": "not sure"}.get(s["status"], s["status"]),
                            "yes" if user == sample.USER or sarvam.is_mock() else "no"])
    # The mark at the start makes Excel read Hindi and Tamil correctly.
    return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="speechhab-{lang}.csv"'})


@app.get("/api/session")
def session(lang: str, user: User = "guest", n: int = Query(4, ge=1, le=20), sound: str | None = None,
            unit: str | None = None, pictures: bool = False, tricky: bool = False):
    cfg = language(lang)
    bank = [w for w in cfg["words"] if not pictures or w["id"] in cfg["pictures"]]
    if sound and not any(sound in w["sounds"] for w in cfg["words"] if prof.usable_word(w)):
        raise HTTPException(404, "no words for this sound yet")
    profile_now, only = _profile(user, lang), {sound} if sound else None
    if unit:
        pattern = _pattern(cfg, unit)
        weak = {s["sound"] for s in profile_now["sounds"] if s["status"] in ("needs_work", "step_back")}
        only = (weak & set(pattern["sounds"])) or set(pattern["sounds"])
    if tricky:
        only = prof.pick_targets(profile_now, cfg["patterns"])[1]
        if not only:
            raise HTTPException(404, {"code": "info", "message": "No tricky sounds yet. A sound shows up here after at least three tries. Say It is a good place to start."})
    plan = prof.build_session(bank, profile_now, cfg["patterns"], n, only=only)
    if unit:
        plan["focus"] = [pattern["label"]]
    if sound:
        plan["focus"] = [letter_for(sound, lang)]
    plan["items"] = [{**WORDS[i["id"]], "kind": i["kind"], "pace": i["pace"]} for i in plan["items"]]
    return plan


# ------------------------------------------------------------------ Which Word?
@app.get("/api/pairs")
def pairs(lang: str, user: User = "guest", n: int = Query(5, ge=1, le=10)):
    cfg = language(lang)
    labels = {p["id"]: p["label"] for p in cfg["patterns"]}
    ranked = prof.rank_pairs(cfg.get("pairs", []), _profile(user, lang))[:n]
    return [{"id": p["id"], "label": labels.get(p["pattern"], ""), "words": [WORDS[w] for w in p["words"]]} for p in ranked]


# ------------------------------------------------------------------ Pick and Say
@app.get("/api/pick")
def pick(lang: str, user: User = "guest", n: int = Query(5, ge=1, le=10), unit: str | None = None):
    return games.pick_rounds(WORDS, lang, language(lang).get("pairs", []), _profile(user, lang), n, unit)


@app.post("/api/pick/hear")
def pick_hear(request: Request, user: FormUser, lang: str = Form(...), target: str = Form(...), choices: str = Form(...),
              session: str = Form(...), mock: str = Form("right"), audio: UploadFile | None = File(None)):
    """Which of the shown words was said? When it is the target, listening and speaking are both settled."""
    language(lang)
    real_user(user)
    shown = [WORDS[w] for w in choices.split(",") if w in WORDS and WORDS[w]["lang"] == lang]
    if target not in {w["id"] for w in shown}:
        raise HTTPException(400, "unknown words")
    blob = read_audio(audio)
    if not sarvam.is_mock() and not blob:
        raise HTTPException(400, "No sound was recorded.")
    guard.spend("attempt", request)
    pretend = WORDS[target] if mock == "right" else min((w for w in shown if w["id"] != target),
                                                        key=lambda w: games.distance(w["sounds"], WORDS[target]["sounds"]))
    said = sarvam.speech_to_text(blob, audio.filename or "" if audio else "", lang, pretend["text"])["transcript"]
    word = games.closest(said, shown, target, lang)
    if not word or not score_attempt(word["text"], said, lang)["usable"]:
        return {"usable": False}
    heard = phonemize(said, lang)
    if word["id"] != target:  # the wrong word heard, or the right word said unclearly? Only the person knows.
        return {"usable": True, "ask": True, "word": word["id"], "heard": heard}
    return {"usable": True, "ask": False, "word": word["id"], **_save_pick(user, lang, session, target, target, heard)}


def _save_pick(user: str, lang: str, session: str, target: str, meant: str, heard: list[str]) -> dict:
    result = {**compare(WORDS[meant]["sounds"], heard, lang), "mock": sarvam.is_mock()} if heard else None
    spoken = bool(result and result["usable"])
    storage.add("picks", user=user, lang=lang, session=session, word_id=meant, correct=int(meant == target),
                spoken=int(spoken), mock=int(sarvam.is_mock()))
    if not result:
        return {}
    if spoken:
        save_attempt(user, lang, meant, result, 0, session, "pick")
    return with_letters(WORDS[meant], result)


class Pick(BaseModel):
    user: User
    lang: str
    session: str = Field(min_length=1, max_length=64)
    target: str
    meant: str
    heard: list[str] = Field([], max_length=30)  # empty when the word was tapped and not said


@app.post("/api/pick/meant")
def pick_meant(req: Pick):
    language(req.lang)
    real_user(req.user)
    if any(WORDS.get(w, {}).get("lang") != req.lang for w in (req.target, req.meant)):
        raise HTTPException(404, "unknown word")
    return {"right": req.target == req.meant, **_save_pick(req.user, req.lang, req.session, req.target, req.meant, req.heard)}


# ------------------------------------------------------------------ On Air, and lines said word by word
@app.get("/api/shows")
def shows(lang: str, user: User = "guest"):
    cfg = language(lang)
    return games.rank_shows(cfg, lang, prof.pick_targets(_profile(user, lang), cfg["patterns"])[1])


def _line(line: str, lang: str) -> dict:
    found = next((x for x in games.show_lines(language(lang), lang) if x["id"] == line), None)
    if not found:
        with db() as con:
            row = con.execute("SELECT body FROM sentences WHERE id=? AND lang=?", (line, lang)).fetchone()
        if not row:
            raise HTTPException(404, "unknown sentence")
        found = json.loads(row["body"])
    return found


@app.post("/api/line")
def say_line(request: Request, user: FormUser, line: str = Form(...), lang: str = Form(...), session: str = Form(...),
             kind: str = Form(..., pattern="^(onair|sentence|build)$"), word: int | None = Form(None),
             mock: str = Form("right"), audio: UploadFile | None = File(None)):
    """Which words came through. Sound results are not touched: running speech is harder to judge than one word."""
    real_user(user)
    text = _line(line, lang)
    want = clean_words(text["text"], lang)
    if word is not None:
        if not 0 <= word < len(want):
            raise HTTPException(404, "unknown word")
        want = [want[word]]
    blob = read_audio(audio)
    if not sarvam.is_mock() and not blob:
        raise HTTPException(400, "No sound was recorded.")
    guard.spend("attempt", request)
    pretend = " ".join(want if mock == "right" else want[:-1])
    heard = sarvam.speech_to_text(blob, audio.filename or "" if audio else "", lang, pretend, timing=kind == "onair")
    if not heard["transcript"].strip():
        return {"usable": False}
    out = {"usable": True, "words": sent.words_heard(" ".join(want), heard["transcript"], lang, text.get("practise", []))}
    if kind == "onair":
        out |= {"pace": games.pace(heard["words"]), "usual": games.usual([x["pace"] for x in rows_of("lines", user, lang)])}
    if word is None:  # one whole line is one try
        storage.add("lines", user=user, lang=lang, session=session, kind=kind, line=line, pace=out.get("pace"), mock=int(sarvam.is_mock()))
    return out


# ------------------------------------------------------------------ practice sentences
@app.get("/api/sentences")
def sentences(request: Request, lang: str, user: User = "guest", unit: str | None = None):
    cfg = language(lang)
    if sarvam.is_mock():
        raise HTTPException(503, {"code": "info", "message": "Sentences are written live by Sarvam, so they are not in demo mode."})
    profile_now = _profile(user, lang)
    targets = (set(_pattern(cfg, unit)["sounds"]) if unit
               else prof.pick_targets(profile_now, cfg["patterns"])[1] or set(cfg["patterns"][0]["sounds"]))
    targets &= {s for w in cfg["words"] for s in w["sounds"]}
    key = ",".join(sorted(targets))
    with db() as con:
        rows = con.execute("SELECT body FROM sentences WHERE lang=? AND sounds=?", (lang, key)).fetchall()
    if rows:  # the same sounds were asked for before: reuse
        return [sent.checked(json.loads(r["body"]), lang) for r in rows]
    guard.spend("sentences", request)
    examples = [w["text"] for w in cfg["words"] if w.get("focus") in targets][:6]
    found = sent.write(lang, cfg["label"], targets, examples)
    if not found:
        raise HTTPException(503, {"code": "retry", "message": "No sentence passed our sound check this time. Please try again."})
    with db() as con:
        for s in found:
            storage.put(con, "sentences", "id", id=s["id"], lang=lang, sounds=key, body=json.dumps(s, ensure_ascii=False))
    return found


# ------------------------------------------------------------------ family summary (Sarvam chat)
class ReportRequest(BaseModel):
    user: User = "guest"
    lang: str = "hi-IN"
    report_language: str = Field("Hindi", pattern="^(" + "|".join(v["label"] for v in CONTENT.values()) + ")$")


SUMMARY_RULES = (
    "You write short, warm, plain-language progress notes for the family of a person doing speech practice at home. "
    "No jargon, no medical claims, no diagnosis, no promises. Use only the data given. First, at most 4 short sentences: "
    "what went well and what to keep practising. Then a blank line, then exactly two lines starting with '• ' that say "
    "what the family can do this week. Plain text only.")


@app.post("/api/report")
def report(req: ReportRequest, request: Request):
    p = _progress(req.user, req.lang)
    if not p["attempts"]:
        return {"text": "No practice yet. Once there are a few attempts, a summary will appear here.", "mock": sarvam.is_mock()}
    profile_now = _profile(req.user, req.lang)
    patterns = [x for x in profile_now["patterns"] if x["n"] >= prof.MIN_TRIES and not x["uncertain"]]
    guard.spend("report", request)
    facts = {"days_practised": len(p["daily"]), "words_tried": p["attempts"],
             "patterns": [{"name": x["label"], "examples": x["example"], "percent_clear": round(100 * x["accuracy"])} for x in patterns],
             "then_and_now": [{"name": c["label"], "first_check_in": round(100 * c["before"]), "now": round(100 * c["now"])}
                              for c in p["compare"]]}  # "not sure" patterns are already left out
    text = sarvam.chat(SUMMARY_RULES, f"Write the note in {req.report_language}. Data: {json.dumps(facts, ensure_ascii=False)}")
    if not text:  # demo mode
        weak = patterns[0]["label"] if patterns else "a few sounds"
        text = (f"[Demo summary] {p['attempts']} words tried on {len(p['daily'])} days. Keep practising: {weak}.\n\n"
                "• Practise together for 5 minutes on most days.\n• Rest when it feels tiring. Rest days are fine.")
    elif req.user != sample.USER:
        with db() as con:
            storage.put(con, "summaries", "user,lang", user=req.user, lang=req.lang, text=text, ts=time.time())
    return {"text": text, "mock": sarvam.is_mock()}


@app.get("/report")
def report_page():
    return FileResponse(ROOT / "frontend" / "report.html")


# ------------------------------------------------------------------ family voice
@app.post("/api/family-voice")
def family_voice(request: Request, audio: UploadFile = File(...), name: str = Form(..., min_length=1, max_length=60),
                 lang: str = Form("hi-IN"), user: FormUser = "guest", consent: str = Form("no")):
    if consent != "yes":
        raise HTTPException(400, "The voice owner must agree to this recording being used as a practice voice.")
    real_user(user)
    language(lang)
    blob = read_audio(audio)
    guard.spend("voice", request)
    voice_id = sarvam.create_family_voice(blob, audio.filename or "ref.wav", name, lang)
    with db() as con:
        con.execute("INSERT INTO voices VALUES (?,?,?,?,?)", (user, lang, name, voice_id, time.time()))
    return {"voice_id": voice_id, "name": name}


@app.get("/api/family-voice")
def list_family_voices(user: User = "guest"):
    with db() as con:
        rows = con.execute("SELECT name, voice_id, lang FROM voices WHERE user=? ORDER BY ts DESC", (user,)).fetchall()
    return [dict(r) for r in rows]


def _remove_voice(user: str, voice_id: str) -> None:
    sarvam.delete_family_voice(voice_id)  # first, so a failure leaves it listed and it can be tried again
    shutil.rmtree(_voice_folder(voice_id), ignore_errors=True)
    with db() as con:
        con.execute("DELETE FROM voices WHERE user=? AND voice_id=?", (user, voice_id))


@app.delete("/api/family-voice/{voice_id}")
def delete_family_voice(voice_id: str, user: User):
    if voice_id not in {v["voice_id"] for v in list_family_voices(user)}:
        raise HTTPException(404, "That voice is not saved here.")
    _remove_voice(user, voice_id)
    return {"ok": True}


@app.delete("/api/my-data")
def delete_my_data(user: User, response: Response):
    """Everything we hold for this person: results, summaries, voices here and at Sarvam, voice audio, and the account."""
    real_user(user)
    for v in list_family_voices(user):
        _remove_voice(user, v["voice_id"])
    with db() as con:
        for table in storage.PERSONAL:
            con.execute(f"DELETE FROM {table} WHERE user=?", (user,))
    care.forget(user)
    if auth.is_account(user):
        auth.forget(user, response)
    return {"ok": True}


AUDIO.mkdir(exist_ok=True)


def _view(user: str, lang: str) -> dict:
    return {"profile": _profile(user, lang), "progress": _progress(user, lang)}


def _demo_view(lang: str, seed: int, days_ago: int) -> dict:
    """A made-up person for the therapist demo. Same rules as real results."""
    cfg = language(lang)
    rows = prof.relabel(sample.attempts(cfg, time.time() - days_ago * 86400, seed), cfg["patterns"])
    return {"profile": _profile(sample.USER, lang, rows), "progress": _progress(sample.USER, lang, rows)}


app.include_router(care.build(_view, _demo_view))


@app.get("/login")
def login_page():
    return FileResponse(ROOT / "frontend" / "login.html")


@app.get("/signup")
def signup_page():
    return FileResponse(ROOT / "frontend" / "signup.html")


@app.get("/therapist")
def therapist_page():
    return FileResponse(ROOT / "frontend" / "therapist.html")


@app.get("/app")
def app_page():
    return FileResponse(ROOT / "frontend" / "app.html")


app.mount("/audio", StaticFiles(directory=AUDIO), name="audio")
app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
