from backend import scoring
from backend.phonemes import phonemize, register_english
from backend.scoring import score_attempt


def test_hindi_basic():
    assert phonemize("पानी", "hi-IN") == ["p", "aː", "n̪", "iː"]


def test_hindi_final_schwa_dropped_medial_kept():
    assert phonemize("घर", "hi-IN") == ["gʰ", "a", "r"]
    assert phonemize("किताब", "hi-IN") == ["k", "i", "t̪", "aː", "b"]


def test_hindi_aspiration_swap_detected():
    r = score_attempt("फल", "पल", "hi-IN")
    assert not r["perfect"]
    assert r["first_problem"]["expected"] == "pʰ"
    assert r["first_problem"]["heard"] == "p"
    assert "puff of air" in r["first_problem"]["hint"]


def test_hindi_retroflex_vs_dental():
    r = score_attempt("टीन", "तीन", "hi-IN")
    assert r["first_problem"]["status"] == "swapped"
    assert "tongue curled back" in r["first_problem"]["hint"]


def test_hindi_perfect():
    r = score_attempt("दाल", "दाल", "hi-IN")
    assert r["perfect"] and r["accuracy"] == 1.0


def test_tamil_zha_vs_la():
    assert phonemize("மழை", "ta-IN") == ["m", "a", "ɻ", "ai"]
    r = score_attempt("மழை", "மலை", "ta-IN")
    assert r["first_problem"]["expected"] == "ɻ"
    assert r["first_problem"]["heard"] == "l"


def test_tamil_pulli_no_inherent_vowel():
    assert phonemize("தண்ணீர்", "ta-IN") == ["t̪", "a", "ɳ", "ɳ", "iː", "ɾ"]


def test_missing_sound():
    r = score_attempt("பழம்", "பம்", "ta-IN")
    assert any(s["status"] == "missing" for s in r["sounds"])


def test_english_lexicon():
    register_english("three", ["θ", "r", "iː"])
    r = score_attempt("three", "free", "en-IN")  # unknown 'free' falls back to letters
    assert not r["perfect"]


def test_punctuation_from_recognizer_is_ignored():
    assert score_attempt("घर", "घर।", "hi-IN")["perfect"]
    assert score_attempt("மழை", "மழை.", "ta-IN")["perfect"]
    assert score_attempt("three", "Three.", "en-IN")["perfect"]


def test_unusable_recordings_are_flagged_not_scored_as_errors():
    assert not score_attempt("फल", "", "hi-IN")["usable"]
    assert not score_attempt("फल", "आज मौसम बहुत अच्छा है", "hi-IN")["usable"]
    assert not score_attempt("three", "zebra", "en-IN")["usable"]
    assert score_attempt("फल", "पल", "hi-IN")["usable"]


def test_accepted_variant_is_not_an_error(monkeypatch):
    monkeypatch.setitem(scoring._ACCEPTED, "hi-IN", {"pʰ": {"f"}})
    assert score_attempt("फल", "फ़ल", "hi-IN")["perfect"]


def test_nukta_letters_match_in_both_unicode_forms():
    assert phonemize("पे\u095c", "hi-IN") == phonemize("पे\u0921\u093c", "hi-IN") == ["p", "eː", "ɽ"]
