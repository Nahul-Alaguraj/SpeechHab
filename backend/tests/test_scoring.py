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
