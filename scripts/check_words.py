"""Find practice words that get flagged even when a computer voice says them correctly.

  python scripts/check_words.py hi-IN      (spends credits; audio and transcripts are cached in eval/audio/words)
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

from eval_pairs import AUDIO, SPEAKERS, hear_transcript  # also loads .env and the language data
from backend import sarvam_client as sarvam
from backend.content import CONTENT
from backend.scoring import score_attempt


def run(lang: str) -> int:
    folder = AUDIO / "words"
    folder.mkdir(parents=True, exist_ok=True)

    def job(args):
        word, speaker = args
        path = folder / f"{word['id']}__{speaker}.wav"
        if not path.exists():
            path.write_bytes(sarvam.text_to_speech(word["text"], lang, speaker=speaker, model="bulbul:v3"))
        heard = hear_transcript(path, lang)
        return word, heard, score_attempt(word["text"], heard, lang)

    words = CONTENT[lang]["words"]
    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(job, [(w, s) for w in words for s in SPEAKERS]))
    clear = 0
    for word in words:
        mine = [(h, r) for w, h, r in results if w is word]
        clear += sum(r["perfect"] for _, r in mine)
        if not all(r["perfect"] for _, r in mine):
            # * marks a wrong focus sound, which is the one the check-in looks at
            print(f"{word['id']:16} {word['text']:10}", ", ".join(
                h + ("" if r["perfect"] else " (off)") +
                ("*" if any(s["expected"] == word.get("focus") and s["status"] != "ok" for s in r["sounds"]) else "")
                for h, r in mine))
    print(f"\n{clear} of {len(results)} correct clips scored as clear")
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else "hi-IN"))
