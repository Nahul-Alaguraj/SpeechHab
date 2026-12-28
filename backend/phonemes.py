"""Lightweight grapheme-to-phoneme conversion for Hindi (Devanagari), Tamil and English.

Hindi and Tamil are abugidas: each consonant letter carries an inherent vowel and
vowel signs (matras) replace it. That makes script-to-sound mapping mostly
rule-based, which is what this module relies on.

Known simplifications (documented so nobody over-claims):
- Hindi: only the word-final inherent "a" is dropped. Medial schwa deletion is not modelled.
- Tamil: stops are not voiced by position (the letter க is always "k").
- English: only words in the content lexicon get phonemes; anything else falls back to letters.
- Other Indian languages bring their own letter table in data/words.json. Sounds that change with position are not modelled.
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


Unit = tuple[str, list[str]]  # (letters as written, their sounds)


def _abugida_units(word: str, cons: dict, vowels: dict, matras: dict, virama: str,
                   special: dict | None = None, join_conjuncts: bool = False) -> list[Unit]:
    """Split one word into written units with their sounds.

    A unit is a consonant with its vowel sign, or a lone vowel. With join_conjuncts, a consonant
    without a vowel is kept with the next one (ब् + बा), because Devanagari draws them as one shape.
    """
    special = special or {}
    w = unicodedata.normalize("NFC", word)
    for k, v in _TA_COMPOSE.items():
        w = w.replace(k, v)
    units: list[Unit] = []
    joining = False

    def add(text: str, phones: list[str], join: bool) -> None:
        if join and units:
            units[-1] = (units[-1][0] + text, units[-1][1] + phones)
        else:
            units.append((text, phones))

    i, n = 0, len(w)
    while i < n:
        ch = w[i]
        if i + 1 < n and w[i + 1] == NUKTA and (ch + NUKTA) in cons:
            ch += NUKTA
            i += 1
        if ch in cons:
            nxt = w[i + 1] if i + 1 < n else ""
            if nxt in matras:
                add(ch + nxt, [cons[ch], matras[nxt]], joining)
                joining = False
                i += 1
            elif nxt == virama:
                add(ch + nxt, [cons[ch]], joining)
                joining = join_conjuncts
                i += 1
            else:
                add(ch, [cons[ch], "a"], joining)  # inherent vowel
                joining = False
        elif ch in vowels:
            add(ch, [vowels[ch]], False)
            joining = False
        else:  # nasal signs belong to the letter before; other marks carry no sound
            add(ch, [special[ch]] if ch in special else [], True)
        i += 1
    return units


def _hindi_units(word: str) -> list[Unit]:
    word = unicodedata.normalize("NFC", word)
    units = _abugida_units(word, HI_CONS, HI_VOWELS, HI_MATRAS, HALANT_HI,
                           special={"ं": "ⁿ", "ँ": "ⁿ"}, join_conjuncts=True)
    # Word-final inherent "a" is silent (schwa deletion) when the word ends in a consonant letter.
    if units and units[-1][1][-1:] == ["a"] and word.rstrip(NUKTA)[-1:] in HI_CONS \
            and sum(len(p) for _, p in units) > 2:
        units[-1] = (units[-1][0], units[-1][1][:-1])
    return units


def _tamil_units(word: str) -> list[Unit]:
    return _abugida_units(word, TA_CONS, TA_VOWELS, TA_MATRAS, PULLI)


# ---------------------------------------------------------------- other Indian scripts, from data
_SCRIPTS: dict[str, dict] = {}  # {"te": {"name", "cons", "vowels", "signs", "virama", "marks", "respell"}}


def register_script(lang: str, script: dict | str) -> None:
    """A letter table such as {"consonants": "క=k గ=g", ...}, or "hi" to share the Hindi rules (Marathi does)."""
    if isinstance(script, str):
        _SCRIPTS[_code(lang)] = {"like": script}
        return

    def table(spec: str) -> dict[str, str]:
        return {unicodedata.normalize("NFC", k): v for k, v in (part.split("=") for part in spec.split())}
    _SCRIPTS[_code(lang)] = {
        "name": script["name"], "cons": table(script["consonants"]), "vowels": table(script["vowels"]),
        "signs": table(script["signs"]), "marks": table(script["marks"]), "virama": script["virama"],
        "respell": script.get("respell", {})}


def _base(lang: str) -> str:
    code = _code(lang)
    return _SCRIPTS.get(code, {}).get("like", code)


def script_name(lang: str) -> str:
    """The Unicode name of the script, for checking that text is really written in it."""
    base = _base(lang)
    return {"hi": "DEVANAGARI", "ta": "TAMIL", "en": "LATIN"}.get(base) or _SCRIPTS[base]["name"]


def _data_units(word: str, script: dict) -> list[Unit]:
    word = unicodedata.normalize("NFC", word)
    for spelling, usual in script["respell"].items():  # two accepted spellings of the same sounds
        word = word.replace(spelling, usual)
    return _abugida_units(word, script["cons"], script["vowels"], script["signs"], script["virama"],
                          special=script["marks"], join_conjuncts=True)


def _tables(lang: str) -> tuple[dict, ...]:
    """Letter tables, consonants first."""
    base = _base(lang)
    if base in _SCRIPTS:
        return tuple(_SCRIPTS[base][k] for k in ("cons", "vowels", "marks"))
    return {"hi": (HI_CONS, HI_VOWELS), "ta": (TA_CONS, TA_VOWELS)}.get(base, ())


# ---------------------------------------------------------------- English
_ENGLISH: dict[str, list[Unit]] = {}


def register_english(word: str, phonemes: list[str], units: list[Unit] | None = None) -> None:
    _ENGLISH[word.strip().lower()] = units or [(word, list(phonemes))]


def _english_units(word: str) -> list[Unit]:
    word = "".join(c for c in word.lower() if c.isalpha())
    return _ENGLISH.get(word) or [(c, [c]) for c in word]  # letter fallback


# ---------------------------------------------------------------- shared
_SPOKEN: dict[str, dict[str, str]] = {}   # {language: {"3": "three"}}: the recognizer may write digits
_LETTERS: dict[str, dict[str, str]] = {}  # {language: {sound: letters people know}}


def register_language(lang: str, spoken: dict[str, str], letters: dict[str, str]) -> None:
    _SPOKEN[lang], _LETTERS[lang] = spoken, letters


def _code(lang: str) -> str:
    return lang.split("-")[0].lower()


def strip_punctuation(text: str) -> str:
    """Drop marks the recognizer adds (। . , ?). A trailing one would hide a word-final schwa."""
    return "".join(" " if unicodedata.category(c)[0] in "PS" else c for c in text)


def clean_words(text: str, lang: str) -> list[str]:
    spoken = _SPOKEN.get(lang, {})
    return [spoken.get(w, w) for w in strip_punctuation(text).split()]


def is_known_text(text: str, lang: str) -> bool:
    """False for English words outside the lexicon: their sounds would only be a guess from letters."""
    if _code(lang) != "en":
        return True
    words = ["".join(c for c in w if c.isalpha()) for w in clean_words(text.lower(), lang)]
    return all(w in _ENGLISH for w in words if w)


def graphemes(text: str, lang: str) -> list[dict]:
    """Written units with their sounds, for showing which letter was off."""
    base = _base(lang)
    if base in _SCRIPTS:
        def split(word: str) -> list[Unit]:
            return _data_units(word, _SCRIPTS[base])
    else:
        split = {"hi": _hindi_units, "ta": _tamil_units}.get(base, _english_units)
    return [{"text": t, "phonemes": list(p)} for word in clean_words(text, lang) for t, p in split(word)]


def phonemize(text: str, lang: str) -> list[str]:
    return [p for g in graphemes(text, lang) for p in g["phonemes"]]


def letter_for(sound: str, lang: str) -> str:
    """The letter people know for a sound (pʰ -> फ). Falls back to the sound symbol."""
    named = _LETTERS.get(lang, {})
    if sound in named:
        return named[sound]
    return next((k for t in _tables(lang) for k, v in t.items() if v == sound), sound)


def sound_of(letter: str, lang: str) -> str | None:
    """The consonant sound of a single letter (ख -> kʰ)."""
    return next(iter(_tables(lang)), {}).get(unicodedata.normalize("NFC", letter))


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


# How to make sounds that the feature table does not cover.
_TIPS = {
    "m": "Close your lips and hum.", "ŋ": "Hum with the back of the tongue raised.",
    "ɲ": "Hum with the middle of the tongue raised.", "j": "Glide, as at the start of 'yes'.",
    "ʋ": "Top teeth touch the lower lip lightly, voice on.", "w": "Round your lips. Teeth do not touch the lip.",
    "θ": "Tongue tip lightly between the teeth, and blow.", "f": "Top teeth on the lower lip, and blow.",
    "ɦ": "A soft breath with your voice on.", "h": "A soft breath out.",
    "i": "Short and relaxed.", "iː": "Long, with lips spread as in a smile.",
}


def sound_tip(sound: str) -> str:
    """One plain line on how a sound is made."""
    if sound in _TIPS:
        return _TIPS[sound]
    f = FEATURES.get(sound)
    if not f:
        return "Listen once, slowly, then copy it."
    place = PLACE_NAMES[f[0]].capitalize()
    if sound in ("s", "ʃ"):
        return f"{place}, and let the air hiss through."
    if sound[0] in "nɳlɭɻrɾ":
        return f"{place}, voice on."
    return f"{place}, voice {'on' if f[1] else 'off'}, {'with a puff of air' if f[2] else 'no puff of air'}."


def describe_difference(expected: str, heard: str | None) -> str:
    """Plain-language hint on what differs between two sounds."""
    if heard is None:
        return "A sound was left out."
    fe, fh = FEATURES.get(expected), FEATURES.get(heard)
    if not fe or not fh:
        return sound_tip(expected)
    notes = []
    if fe[2] != fh[2]:
        notes.append("add a puff of air" if fe[2] else "soften it, no puff of air")
    if fe[1] != fh[1] and fe[0] == fh[0]:
        notes.append("use your voice" if fe[1] else "keep your voice off")
    if fe[0] != fh[0]:
        notes.append("place: " + PLACE_NAMES.get(fe[0], fe[0]))
    return "; ".join(notes) if notes else sound_tip(expected)
