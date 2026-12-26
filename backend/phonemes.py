"""Lightweight grapheme-to-phoneme conversion for Hindi (Devanagari), Tamil and English.

Hindi and Tamil are abugidas: each consonant letter carries an inherent vowel and
vowel signs (matras) replace it. That makes script-to-sound mapping mostly
rule-based, which is what this module relies on.

Known simplifications (documented so nobody over-claims):
- Hindi: only the word-final inherent "a" is dropped. Medial schwa deletion is not modelled.
- Tamil: stops are not voiced by position (the letter க is always "k").
- English: only words in the content lexicon get phonemes; anything else falls back to letters.
"""
from __future__ import annotations

import unicodedata

# ---------------------------------------------------------------- Hindi
HI_CONS = {
    "क": "k", "ख": "kʰ", "ग": "g", "घ": "gʰ", "ङ": "ŋ",
    "च": "tʃ", "छ": "tʃʰ", "ज": "dʒ", "झ": "dʒʰ", "ञ": "ɲ",
    "ट": "ʈ", "ठ": "ʈʰ", "ड": "ɖ", "ढ": "ɖʰ", "ण": "ɳ",
    "त": "t̪", "थ": "t̪ʰ", "द": "d̪", "ध": "d̪ʰ", "न": "n̪",
    "प": "p", "फ": "pʰ", "ब": "b", "भ": "bʰ", "म": "m",
    "य": "j", "र": "r", "ल": "l", "व": "ʋ", "श": "ʃ", "ष": "ʃ", "स": "s", "ह": "ɦ",
    "ळ": "ɭ",
    # nukta forms (precomposed)
    "क़": "q", "ख़": "x", "ग़": "ɣ", "ज़": "z", "ड़": "ɽ", "ढ़": "ɽʰ", "फ़": "f",
}
# NFC text keeps nukta letters decomposed, so the keys must be too.
HI_CONS = {unicodedata.normalize("NFC", k): v for k, v in HI_CONS.items()}
HI_VOWELS = {  # independent vowels
    "अ": "a", "आ": "aː", "इ": "i", "ई": "iː", "उ": "u", "ऊ": "uː",
    "ऋ": "ri", "ए": "eː", "ऐ": "ɛː", "ओ": "oː", "औ": "ɔː", "ऑ": "ɔ",
}
HI_MATRAS = {
    "ा": "aː", "ि": "i", "ी": "iː", "ु": "u", "ू": "uː", "ृ": "ri",
    "े": "eː", "ै": "ɛː", "ो": "oː", "ौ": "ɔː", "ॉ": "ɔ",
}
HALANT_HI = "्"
NUKTA = "़"

# ---------------------------------------------------------------- Tamil
TA_CONS = {
    "க": "k", "ங": "ŋ", "ச": "tʃ", "ஞ": "ɲ", "ட": "ʈ", "ண": "ɳ",
    "த": "t̪", "ந": "n̪", "ப": "p", "ம": "m", "ய": "j", "ர": "ɾ",
    "ல": "l", "வ": "ʋ", "ழ": "ɻ", "ள": "ɭ", "ற": "r", "ன": "n",
    "ஜ": "dʒ", "ஷ": "ʂ", "ஸ": "s", "ஹ": "h",
}
TA_VOWELS = {
    "அ": "a", "ஆ": "aː", "இ": "i", "ஈ": "iː", "உ": "u", "ஊ": "uː",
    "எ": "e", "ஏ": "eː", "ஐ": "ai", "ஒ": "o", "ஓ": "oː", "ஔ": "au",
}
TA_MATRAS = {
    "ா": "aː", "ி": "i", "ீ": "iː", "ு": "u", "ூ": "uː",
    "ெ": "e", "ே": "eː", "ை": "ai", "ொ": "o", "ோ": "oː", "ௌ": "au",
}
PULLI = "்"

# Two-part Tamil vowel signs that Unicode may decompose (ொ ோ ௌ).
_TA_COMPOSE = {
    "ெ" + "ா": "ொ",
    "ே" + "ா": "ோ",
    "ெ" + "ௗ": "ௌ",
}


def _g2p_abugida(text: str, cons: dict, vowels: dict, matras: dict, virama: str,
                 special: dict | None = None) -> list[str]:
    """Generic abugida G2P. Handles each whitespace-separated word separately."""
    special = special or {}
    out: list[str] = []
    for word in text.split():
        w = unicodedata.normalize("NFC", word)
        for k, v in _TA_COMPOSE.items():
            w = w.replace(k, v)
        phones: list[str] = []
        i = 0
        n = len(w)
        while i < n:
            ch = w[i]
            # precomposed nukta letters are keys of `cons`; also handle decomposed
            if i + 1 < n and w[i + 1] == NUKTA and (ch + NUKTA) in cons:
                ch = ch + NUKTA
                i += 1
            if ch in cons:
                phones.append(cons[ch])
                nxt = w[i + 1] if i + 1 < n else ""
                if nxt in matras:
                    phones.append(matras[nxt])
                    i += 1
                elif nxt == virama:
                    i += 1  # no vowel
                else:
                    phones.append("a")  # inherent vowel
            elif ch in vowels:
                phones.append(vowels[ch])
            elif ch in special:
                phones.append(special[ch])
            # signs we ignore: spaces, punctuation, visarga, aytham
            i += 1
        out.extend(phones)
        # Hindi-style final schwa deletion happens in the caller (language specific)
    return out


def hindi_phonemes(text: str) -> list[str]:
    result: list[str] = []
    for word in text.split():
        word = unicodedata.normalize("NFC", word)
        phones = _g2p_abugida(word, HI_CONS, HI_VOWELS, HI_MATRAS, HALANT_HI,
                              special={"ं": "ⁿ", "ँ": "ⁿ"})
        # drop final inherent "a" (schwa deletion at word end) when the word ends in a consonant letter
        if phones and phones[-1] == "a" and word.rstrip(NUKTA)[-1:] in HI_CONS and len(phones) > 2:
            phones = phones[:-1]
        result.extend(phones)
    return result


def tamil_phonemes(text: str) -> list[str]:
    return _g2p_abugida(text, TA_CONS, TA_VOWELS, TA_MATRAS, PULLI)


# ---------------------------------------------------------------- English
_ENGLISH_LEXICON: dict[str, list[str]] = {}


def register_english(word: str, phonemes: list[str]) -> None:
    _ENGLISH_LEXICON[word.strip().lower()] = list(phonemes)


def english_phonemes(text: str) -> list[str]:
    out: list[str] = []
    for word in text.lower().split():
        word = "".join(c for c in word if c.isalpha())
        if not word:
            continue
        out.extend(_ENGLISH_LEXICON.get(word, list(word)))  # letter fallback
    return out


def is_known_text(text: str, lang: str) -> bool:
    """False for English words outside the lexicon: their sounds would only be a guess from letters."""
    if lang.split("-")[0].lower() != "en":
        return True
    words = ["".join(c for c in w if c.isalpha()) for w in strip_punctuation(text).lower().split()]
    return all(w in _ENGLISH_LEXICON for w in words if w)


def strip_punctuation(text: str) -> str:
    """Drop marks the recognizer adds (। . , ?). A trailing one would hide a word-final schwa."""
    return "".join(" " if unicodedata.category(c)[0] in "PS" else c for c in text)


def phonemize(text: str, lang: str) -> list[str]:
    text = strip_punctuation(text)
    code = lang.split("-")[0].lower()
    if code == "hi":
        return hindi_phonemes(text)
    if code == "ta":
        return tamil_phonemes(text)
    return english_phonemes(text)


def letter_for(sound: str, lang: str) -> str:
    """The letter people know for a sound (pʰ -> फ). Falls back to the sound symbol."""
    code = lang.split("-")[0].lower()
    tables = {"hi": (HI_CONS, HI_VOWELS), "ta": (TA_CONS, TA_VOWELS)}.get(code, ())
    return next((k for t in tables for k, v in t.items() if v == sound), sound)


# ---------------------------------------------------------------- features
# (place, voiced, aspirated) for consonants we give feedback on.
FEATURES: dict[str, tuple[str, bool, bool]] = {
    "k": ("velar", False, False), "kʰ": ("velar", False, True),
    "g": ("velar", True, False), "gʰ": ("velar", True, True),
    "tʃ": ("palatal", False, False), "tʃʰ": ("palatal", False, True),
    "dʒ": ("palatal", True, False), "dʒʰ": ("palatal", True, True),
    "ʈ": ("retroflex", False, False), "ʈʰ": ("retroflex", False, True),
    "ɖ": ("retroflex", True, False), "ɖʰ": ("retroflex", True, True),
    "t̪": ("dental", False, False), "t̪ʰ": ("dental", False, True),
    "d̪": ("dental", True, False), "d̪ʰ": ("dental", True, True),
    "p": ("labial", False, False), "pʰ": ("labial", False, True),
    "b": ("labial", True, False), "bʰ": ("labial", True, True),
    "n̪": ("dental", True, False), "n": ("alveolar", True, False), "ɳ": ("retroflex", True, False),
    "l": ("alveolar", True, False), "ɭ": ("retroflex", True, False), "ɻ": ("retroflex-approximant", True, False),
    "r": ("alveolar-trill", True, False), "ɾ": ("alveolar-tap", True, False),
    "s": ("alveolar", False, False), "ʃ": ("postalveolar", False, False),
}

PLACE_NAMES = {
    "velar": "back of the tongue",
    "palatal": "middle of the tongue",
    "retroflex": "tongue curled back",
    "retroflex-approximant": "tongue curled back, no touch",
    "dental": "tongue tip on the teeth",
    "alveolar": "tongue tip on the ridge",
    "alveolar-trill": "rolled r",
    "alveolar-tap": "tapped r",
    "labial": "lips",
    "postalveolar": "tongue just behind the ridge",
}


def describe_difference(expected: str, heard: str | None) -> str:
    """Plain-language hint on what differs between two sounds."""
    if heard is None:
        return "A sound was left out."
    fe, fh = FEATURES.get(expected), FEATURES.get(heard)
    if not fe or not fh:
        return "This sound came out different."
    notes = []
    if fe[2] != fh[2]:
        notes.append("add a puff of air" if fe[2] else "soften it, no puff of air")
    if fe[1] != fh[1] and fe[0] == fh[0]:
        notes.append("use your voice" if fe[1] else "keep your voice off")
    if fe[0] != fh[0]:
        notes.append("place: " + PLACE_NAMES.get(fe[0], fe[0]))
    return "; ".join(notes) if notes else "This sound came out different."
