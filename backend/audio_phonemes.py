"""Phonemes straight from audio, using facebook/wav2vec2-xlsr-53-espeak-cv-ft (Apache-2.0) as ONNX.

Optional: needs requirements-audio.txt and the model files in models/phoneme/ (see README).
The full model is a 1.26 GB download, too big for most free hosting tiers.
"""
from __future__ import annotations

import io
import json
import math
import os
from functools import lru_cache
from pathlib import Path

import numpy as np

MODEL_DIR = Path(os.getenv("SPEECHHAB_PHONEME_MODEL",
                           Path(__file__).resolve().parent.parent / "models" / "phoneme"))
RATE = 16000

# Sounds the model does not separate reliably. Both sides are folded before comparing, so the
# model is not blamed for a difference it cannot hear (it never outputs aspiration or retroflex here).
_GROUPS = {
    "a": "a aː ʌ ə ɑ ɑː ɐ ɜ əɜ æ", "i": "i ɪ", "iː": "iː", "u": "u uː ʊ", "o": "o oː ɔ ɔː oʊ",
    "e": "e eː ɛ ɛː eɪ", "ai": "ai aɪ",
    "p": "p pʰ ph", "b": "b bʰ", "k": "k kʰ kh", "g": "g ɡ gʰ ɡʰ",
    "t": "t t̪ ʈ tʰ t̪ʰ ʈʰ th t[", "d": "d d̪ ɖ dʰ d̪ʰ ɖʰ d[",
    "tʃ": "tʃ tʃʰ tɕ", "dʒ": "dʒ dʒʰ dʑ", "n": "n n̪ ɳ", "l": "l ɭ", "r": "r ɾ ɹ ɻ ɽ ʁ",
    "s": "s", "ʃ": "ʃ ɕ ʂ s.", "v": "v ʋ",
}
_FOLD = {sound: group for group, sounds in _GROUPS.items() for sound in sounds.split()}


def fold(sound: str) -> str:
    sound = sound.rstrip("0123456789")  # tone digits from other languages
    return _FOLD.get(sound, sound)


def same_sound(expected: str, heard: str) -> bool:
    return fold(expected) == fold(heard)


def _decode(audio: bytes) -> np.ndarray:
    """Any browser recording -> 16 kHz mono float samples."""
    import av  # bundles ffmpeg, so webm/mp4 work without a system install
    out = []
    with av.open(io.BytesIO(audio)) as box:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)
        for frame in box.decode(audio=0):
            out += [f.to_ndarray()[0] for f in resampler.resample(frame)]
        out += [f.to_ndarray()[0] for f in resampler.resample(None)]
    x = np.concatenate(out).astype(np.float32) / 32768
    return (x - x.mean()) / math.sqrt(float(x.var()) + 1e-7)


@lru_cache(maxsize=1)
def _model():
    import onnxruntime as ort
    vocab = json.loads((MODEL_DIR / "vocab.json").read_text(encoding="utf-8"))
    session = ort.InferenceSession(str(MODEL_DIR / "model.onnx"), providers=["CPUExecutionProvider"])
    return session, {i: p for p, i in vocab.items()}


def recognize(audio: bytes) -> list[str]:
    session, vocab = _model()
    logits = session.run(None, {"input_values": _decode(audio)[None]})[0][0]
    phones, last = [], -1
    for i in logits.argmax(-1):
        if i != last and i > 3:  # 0-3 are special tokens; repeats are one sound (CTC)
            phones.append(vocab[int(i)])
        last = i
    return phones
