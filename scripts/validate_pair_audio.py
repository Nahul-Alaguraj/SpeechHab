"""Make model audio for every word, and keep only clips that Saaras hears back as the same word.

Text to speech sometimes says a word wrong, which would teach the wrong sound. Each clip is synthesised with the
released bulbul:v3 model, transcribed, and saved to data/audio/<word id>.wav only if the transcript matches.
A pair in data/words.json gets "tts_verified": true only when both of its words have such a clip.

Words that fail all six tries go to data/audio/rejected.json and are not tried again: with enough retries,
anything passes by luck. Remove a word from that file only if its spelling or the voice model changed.

  python scripts/validate_pair_audio.py            only new words (spends credits)
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor

import words_io
from eval_pairs import SPEAKERS  # also loads .env

from backend import sarvam_client as sarvam
from backend.content import CONTENT, DATA
from backend.phonemes import clean_words
from backend.scoring import score_attempt

AUDIO = DATA / "audio"
ROUNDS = 2  # speech varies between runs, so each voice gets a second chance


def matches(word: dict, heard: str, strict: bool) -> bool:
    """Pairs need the exact word. Other words may differ in spelling if every sound is the same."""
    exact = [w.lower() for w in clean_words(heard, word["lang"])] == [word["text"]]
    return exact or (not strict and score_attempt(word["text"], heard, word["lang"])["perfect"])


def make(word: dict, strict: bool) -> dict:
    tried = []
    for _ in range(ROUNDS):
        for speaker in SPEAKERS:
            audio = sarvam.text_to_speech(word["text"], word["lang"], speaker=speaker, model="bulbul:v3")
            heard = sarvam.speech_to_text(audio, "check.wav", word["lang"])["transcript"]
            tried.append(heard)
            if matches(word, heard, strict):
                (AUDIO / f"{word['id']}.wav").write_bytes(audio)
                return {"id": word["id"], "ok": True, "speaker": speaker, "tries": len(tried), "heard": tried}
    return {"id": word["id"], "ok": False, "tries": len(tried), "heard": tried}


def safe(args) -> dict:
    try:
        return make(*args)
    except sarvam.SarvamError as e:
        return {"id": args[0]["id"], "ok": False, "tries": 0, "heard": [], "error": str(e)}


def run() -> int:
    if sarvam.is_mock():
        print("SARVAM_API_KEY is not set.")
        return 1
    AUDIO.mkdir(exist_ok=True)
    in_pairs = {w for cfg in CONTENT.values() for p in cfg.get("pairs", []) for w in p["words"]}
    rejected_file = AUDIO / "rejected.json"
    rejected = json.loads(rejected_file.read_text(encoding="utf-8")) if rejected_file.exists() else {}
    todo = [(w, w["id"] in in_pairs) for cfg in CONTENT.values() for w in cfg["words"]
            if w["id"] not in rejected and not (AUDIO / f"{w['id']}.wav").exists()]
    with ThreadPoolExecutor(6) as pool:
        for r in pool.map(safe, todo):
            if not r["ok"] or r["tries"] > 1:
                print("ok  " if r["ok"] else "FAIL", r["id"], r["tries"], r["heard"], r.get("error", ""))
            if not r["ok"] and "error" not in r:
                rejected[r["id"]] = r["heard"]
    rejected_file.write_text(json.dumps(rejected, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    have = {p.stem for p in AUDIO.glob("*.wav")}
    data = words_io.load()
    for lang, cfg in data["languages"].items():
        for pair in cfg.get("pairs", []):
            pair["tts_verified"] = set(pair["words"]) <= have
        ids = {w["id"] for w in cfg["words"]}
        ok = [p["id"] for p in cfg["pairs"] if p["tts_verified"]]
        print(f"{lang}: {len(ids & have)} of {len(ids)} words verified, {len(ok)} of {len(cfg['pairs'])} pairs: {', '.join(ok)}")
    words_io.save(data)
    return 0


if __name__ == "__main__":
    sys.exit(run())
