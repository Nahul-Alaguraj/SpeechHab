"""Schema check for data/words.json. Runs in CI, so a broken language file never ships."""
import pytest

from backend.content import CONTENT, DATA, WORDS
from backend.phonemes import phonemize, sound_of
from backend.profile import usable_word

LANGS = list(CONTENT)
RULES = {"aspirated", "curled", "voiced", "within", "any"}


@pytest.mark.parametrize("lang", LANGS)
def test_language_file(lang):
    cfg = CONTENT[lang]
    assert {"listen", "your_turn", "great", "try_again", "rest"} <= set(cfg["ui"])
    ids = [w["id"] for w in cfg["words"]]
    texts = [w["text"] for w in cfg["words"]]
    assert len(ids) == len(set(ids)) and len(texts) == len(set(texts))
    for w in cfg["words"]:
        assert w["gloss"] and w["emoji"] and w["level"] in (1, 2, 3), w["id"]
        assert w["focus"] in w["sounds"], w["id"]
        assert "".join(g["text"] for g in w["graphemes"]) == w["text"], w["id"]
    for p in cfg["patterns"]:
        assert p["rule"] in RULES and p["label"] and p["sounds"]


@pytest.mark.parametrize("lang", LANGS)
def test_checkin_words_exist_and_have_followups(lang):
    cfg = CONTENT[lang]
    for wid in cfg["checkin"]:
        same = [w for w in cfg["words"] if w["focus"] == WORDS[wid]["focus"] and usable_word(w)]
        assert WORDS[wid] in same and len(same) >= (2 if cfg.get("early") else 3), wid


@pytest.mark.parametrize("lang", LANGS)
def test_practice_words_have_checked_audio(lang):
    missing = [w["id"] for w in CONTENT[lang]["words"] if usable_word(w) and not (DATA / "audio" / f"{w['id']}.wav").exists()]
    assert missing == []


@pytest.mark.parametrize("lang", LANGS)
def test_pairs(lang):
    cfg = CONTENT[lang]
    for p in cfg["pairs"]:
        a, b = (WORDS[w] for w in p["words"])
        assert a["sounds"] != b["sounds"], p["id"]
        assert p["pattern"] in {x["id"] for x in cfg["patterns"]}
        assert p["tts_verified"] == all((DATA / "audio" / f"{w}.wav").exists() for w in p["words"]), p["id"]


def test_chart_letters_are_known():
    for lang, cfg in CONTENT.items():
        for row in cfg["chart"]:
            assert all(sound_of(x, lang) for x in row.get("letters", [])), row


# A few conversions written out by hand, so a change to the rules cannot go unnoticed.
# Not yet confirmed by a native-speaking linguist.
@pytest.mark.parametrize("text,lang,sounds", [
    ("घोड़ा", "hi-IN", "gʰ oː ɽ aː"), ("डिब्बा", "hi-IN", "ɖ i b b aː"), ("खरगोश", "hi-IN", "kʰ a r a g oː ʃ"),
    ("மழை", "ta-IN", "m a ɻ ai"), ("கண்", "ta-IN", "k a ɳ"), ("பறவை", "ta-IN", "p a r a ʋ ai"),
    ("three", "en-IN", "θ r iː"), ("3", "en-IN", "θ r iː"), ("chicken", "en-IN", "tʃ i k ə n"),
])
def test_golden_sounds(text, lang, sounds):
    assert phonemize(text, lang) == sounds.split()
