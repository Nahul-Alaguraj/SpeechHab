"""Cost caps, retries and what people see when Sarvam fails. Sarvam itself is always faked here."""
import pytest
from fastapi.testclient import TestClient

from backend import main, storage
from backend import sarvam_client as sarvam

WORD = {"word_id": "hi-phal", "lang": "hi-IN", "user": "u"}
CLIP = {"audio": ("a.webm", b"x" * 2000)}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("SARVAM_API_KEY", "test")
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(main, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(sarvam, "RETRY_WAITS", (0, 0))
    return TestClient(main.app)


class Reply:
    def __init__(self, status, body=None):
        self.status_code, self.body, self.content = status, body or {}, b"{}"

    def json(self):
        return self.body


def fake(monkeypatch, *replies):
    calls = []

    def request(method, url, **kwargs):
        calls.append(url)
        return replies[min(len(calls), len(replies)) - 1]
    monkeypatch.setattr(sarvam.requests, "request", request)
    return calls


HEARD = Reply(200, {"transcript": "फल"})
SPEECH = Reply(200, {"audios": ["UklGRg=="]})


def test_visitor_cap_leads_to_demo_mode_not_an_error_page(client, monkeypatch):
    monkeypatch.setenv("SPEECHHAB_CAP_ATTEMPT", "3,100")
    calls = fake(monkeypatch, HEARD)
    for _ in range(3):
        assert client.post("/api/attempt", data=WORD, files=CLIP).json()["perfect"]
    r = client.post("/api/attempt", data=WORD, files=CLIP)
    assert r.status_code == 429 and r.json()["detail"]["code"] == "demo" and "demo mode" in r.json()["detail"]["message"]
    assert len(calls) == 3  # nothing was paid for after the cap
    assert client.get("/api/config").json()["limited"]
    assert client.post("/api/attempt", data=WORD, headers={"X-Demo": "1"}).json()["mock"]
    # simulated attempts stay apart from the three real ones
    assert client.get("/api/progress", params={"user": "u"}).json()["attempts"] == 3


def test_total_cap_covers_all_visitors(client, monkeypatch):
    monkeypatch.setenv("SPEECHHAB_CAP_ATTEMPT", "100,2")
    monkeypatch.setenv("SPEECHHAB_IP_HEADER", "x-real-ip")
    fake(monkeypatch, HEARD)
    codes = [client.post("/api/attempt", data=WORD, files=CLIP, headers={"x-real-ip": f"1.1.1.{i}"}).status_code for i in range(3)]
    assert codes == [200, 200, 429]


def test_same_speech_is_never_paid_for_twice(client, monkeypatch):
    calls = fake(monkeypatch, SPEECH)
    body = {"text": "नमस्ते", "lang": "hi-IN"}
    assert client.post("/api/tts", json=body).content == client.post("/api/tts", json=body).content
    assert len(calls) == 1
    assert client.post("/api/tts", json={"text": "फल", "lang": "hi-IN"}).status_code == 200  # ships with the app
    assert len(calls) == 1 or main.os.getenv("SARVAM_TTS_MODEL", "bulbul:v3") != "bulbul:v3"


def test_retries_when_busy_then_succeeds(client, monkeypatch):
    calls = fake(monkeypatch, Reply(429), Reply(503), HEARD)
    assert client.post("/api/attempt", data=WORD, files=CLIP).status_code == 200
    assert len(calls) == 3


@pytest.mark.parametrize("status,code", [(402, "demo"), (429, "retry"), (500, "retry"), (403, "retry")])
def test_failures_become_clear_messages(client, monkeypatch, status, code):
    fake(monkeypatch, Reply(status, {"error": {"code": "secret_detail"}}))
    r = client.post("/api/attempt", data=WORD, files=CLIP)
    assert r.status_code == 503 and r.json()["detail"]["code"] == code
    assert "secret_detail" not in r.text


def test_logs_hold_no_text_or_audio(client, monkeypatch, caplog):
    fake(monkeypatch, HEARD)
    with caplog.at_level("INFO"):
        client.post("/api/attempt", data=WORD, files=CLIP)
    assert "speech to text 200" in caplog.text and "फल" not in caplog.text


def test_long_recordings_are_refused_before_paying(client, monkeypatch):
    calls = fake(monkeypatch, HEARD)
    monkeypatch.setattr(main, "MAX_AUDIO", 10)
    assert client.post("/api/attempt", data=WORD, files=CLIP).status_code == 413 and not calls


def test_health(client):
    assert client.get("/health").json() == {"ok": True}
