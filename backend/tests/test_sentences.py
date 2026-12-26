import backend.content  # noqa: F401  (loads the English word sounds these rules look up)
from backend import sentences as sent


def test_sentence_must_contain_a_target_sound():
    assert sent.is_good("दादी फूल लाई।", "hi-IN", {"pʰ"})
    assert not sent.is_good("दादी घर आई।", "hi-IN", {"pʰ"})


def test_sentence_must_be_short_and_in_the_right_script():
    assert not sent.is_good("फूल", "hi-IN", {"pʰ"})
    assert not sent.is_good("मैं आज सुबह बाज़ार से ताज़ा फूल लाया हूँ", "hi-IN", {"pʰ"})
    assert not sent.is_good("Yeh phool hai", "hi-IN", {"pʰ"})
    assert not sent.is_good("फूल very अच्छा", "hi-IN", {"pʰ"})


def test_english_counts_only_words_we_have_sounds_for():
    assert sent.is_good("The fish is here", "en-IN", {"i"})
    assert not sent.is_good("This city is big", "en-IN", {"i"})


def test_parse_survives_chatter():
    assert sent.parse('Here: ["a b", 3, " c "] ok') == ["a b", "c"]
    assert sent.parse("no list") == [] and sent.parse('["broken') == []


def test_bad_sentences_are_rejected_and_asked_again(monkeypatch):
    replies = iter(['["दादी घर आई"]', '["दादी फूल लाई", "फल मीठा है", "यह फूल है"]'])
    monkeypatch.setattr(sent.sarvam, "chat", lambda *a, **k: next(replies))
    monkeypatch.setattr(sent.sarvam, "to_roman", lambda *a: "roman")
    monkeypatch.setattr(sent.sarvam, "translate", lambda *a: "meaning")
    got = sent.write("hi-IN", "Hindi", {"pʰ"}, ["फल"])
    assert [s["text"] for s in got] == ["दादी फूल लाई", "फल मीठा है", "यह फूल है"]
    assert got[0]["practise"] == ["फूल"]


def test_words_heard():
    got = sent.words_heard("दादी फूल लाई।", "दादी पूल लाई", "hi-IN", ["फूल"])
    assert [(w["text"], w["ok"]) for w in got] == [("दादी", True), ("फूल", False), ("लाई", True)]
