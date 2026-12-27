"""How often do we catch a deliberate error, and how often do we flag correct speech?

Every clip of a minimal pair is used twice:
  - scored against the word that was said  -> any flag on the contrast sound is a FALSE ALARM
  - scored against the other word          -> a flag on the contrast sound is a DETECTION

Clips live in eval/audio/<source>/ (git-ignored) and are named  <pair id>__<0 or 1>__<speaker>.<ext>
where 0 or 1 is the word that was really said, e.g. eval/audio/human/hi-phal-pal__1__amma.webm = "पल".

  python scripts/eval_pairs.py --synth                 make computer-voice clips first (spends credits)
  python scripts/eval_pairs.py --source human          measure your own recordings
  python scripts/eval_pairs.py --backends transcript audio both
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
load_dotenv(ROOT / ".env")

from backend import content  # noqa: E402,F401  (loads the language data)
from backend import sarvam_client as sarvam  # noqa: E402
from backend.phonemes import phonemize  # noqa: E402
from backend.scoring import align, compare, score_attempt  # noqa: E402
from backend.scoring_backends import merge  # noqa: E402

AUDIO = ROOT / "eval" / "audio"
SPEAKERS = ("shubh", "ritu", "priya")  # bulbul:v3 voices
EXTS = {".wav", ".webm", ".mp4", ".m4a", ".ogg", ".mp3"}


def make_synthetic(pairs: list[dict]) -> None:
    folder = AUDIO / "tts"
    folder.mkdir(parents=True, exist_ok=True)

    def job(args):
        pair, said, speaker = args
        path = folder / f"{pair['id']}__{said}__{speaker}.wav"
        if not path.exists():
            path.write_bytes(sarvam.text_to_speech(pair["words"][said], pair["lang"],
                                                   speaker=speaker, model="bulbul:v3"))

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(job, [(p, k, s) for p in pairs for k in (0, 1) for s in SPEAKERS]))


def hear_transcript(path: Path, lang: str) -> str:
    """Saaras transcript, kept next to the clip so re-running is free."""
    cache = path.with_suffix(".txt")
    if not cache.exists():
        cache.write_text(sarvam.speech_to_text(path.read_bytes(), path.name, lang)["transcript"], encoding="utf-8")
    return cache.read_text(encoding="utf-8")


def contrast_sounds(target: str, other: str, lang: str) -> set[int]:
    """Positions in the target word that differ from the other word of the pair."""
    pos, found = -1, set()
    for e, h in align(phonemize(target, lang), phonemize(other, lang)):
        pos += e is not None
        if e != h:
            found.add(max(pos, 0))
    return found


def verdict(result: dict, positions: set[int]) -> str:
    """What the app says about the contrast sound: "flag", "unsure" or "ok"."""
    expected_only = [s for s in result["sounds"] if s["expected"]]
    said = {expected_only[i]["status"] for i in positions}
    return "flag" if said - {"ok", "unsure"} else "unsure" if "unsure" in said else "ok"


def hear_phonemes(path: Path) -> list[str]:
    """What the audio model heard, kept next to the clip because it takes about a second each."""
    from backend import audio_phonemes as ap
    cache = path.with_suffix(".phones.json")
    if not cache.exists():
        cache.write_text(json.dumps(ap.recognize(path.read_bytes()), ensure_ascii=False), encoding="utf-8")
    return json.loads(cache.read_text(encoding="utf-8"))


def evaluate(backend: str, clips: list[tuple[dict, int, Path]]) -> dict[str, dict]:
    texts = phones = [None] * len(clips)
    if backend != "audio":
        with ThreadPoolExecutor(5) as pool:
            texts = list(pool.map(lambda c: hear_transcript(c[2], c[0]["lang"]), clips))
    if backend != "transcript":
        phones = [hear_phonemes(path) for _, _, path in clips]
    heard = list(zip(texts, phones))

    def score(target, h, lang):
        text, sounds = h
        by_text = score_attempt(target, text, lang) if text is not None else None
        if sounds is None:
            return by_text
        from backend import audio_phonemes as ap
        by_audio = compare(phonemize(target, lang), sounds, lang, same=ap.same_sound)
        return by_audio if by_text is None else merge(by_text, by_audio)

    table: dict[str, dict] = {}
    for (pair, said, _), h in zip(clips, heard):
        lang = pair["lang"]
        own, other = pair["words"][said], pair["words"][1 - said]
        right, wrong = score(own, h, lang), score(other, h, lang)
        for key in (f"{lang[:2]} {pair['contrast']}", "ALL"):
            row = table.setdefault(key, dict(clips=0, skipped=0, detected=0, false_alarm=0, unsure=0, word_false_alarm=0))
            row["clips"] += 1
            if not right["usable"]:
                row["skipped"] += 1  # the app would ask again instead of scoring
                continue
            row["detected"] += verdict(wrong, contrast_sounds(other, own, lang)) == "flag"
            on_right = verdict(right, contrast_sounds(own, other, lang))
            row["false_alarm"] += on_right == "flag"
            row["unsure"] += on_right == "unsure"
            row["word_false_alarm"] += not (right["perfect"] or right["unsure"])
    return table


def pct(n: int, total: int) -> str:
    return f"{round(100 * n / total)}% ({n}/{total})" if total else "-"


def print_table(name: str, source: str, table: dict[str, dict]) -> None:
    print(f"\n### Backend: {name}, clips: {source}\n")
    print("| Contrast | Clips | Not scored | Errors detected | False alarm on that sound | Correct, but not sure | Any false alarm in word |")
    print("|---|---|---|---|---|---|---|")
    for key, r in sorted(table.items(), key=lambda kv: kv[0] == "ALL"):
        n = r["clips"] - r["skipped"]
        print(f"| {key} | {r['clips']} | {r['skipped']} | {pct(r['detected'], n)} | "
              f"{pct(r['false_alarm'], n)} | {pct(r['unsure'], n)} | {pct(r['word_false_alarm'], n)} |")


def run() -> int:
    args = argparse.ArgumentParser()
    args.add_argument("--source", default="tts", help="folder inside eval/audio (tts, human, ...)")
    args.add_argument("--synth", action="store_true", help="create the computer-voice clips first")
    args.add_argument("--backends", nargs="+", default=["transcript"], choices=["transcript", "audio", "both"])
    opt = args.parse_args()
    if sarvam.is_mock():
        print("SARVAM_API_KEY is not set: nothing real to measure.")
        return 1
    pairs = json.loads((ROOT / "eval" / "pairs.json").read_text(encoding="utf-8"))["pairs"]
    if opt.synth:
        make_synthetic(pairs)
    by_id = {p["id"]: p for p in pairs}
    clips = []
    for path in sorted((AUDIO / opt.source).glob("*__*__*")):
        pair_id, said, _ = path.stem.split("__", 2)
        if path.suffix.lower() in EXTS and pair_id in by_id and said in ("0", "1"):
            clips.append((by_id[pair_id], int(said), path))
    if not clips:
        print(f"No clips in eval/audio/{opt.source}. Add recordings, or run with --synth.")
        return 1
    for name in opt.backends:
        print_table(name, opt.source, evaluate(name, clips))
    return 0


if __name__ == "__main__":
    sys.exit(run())
