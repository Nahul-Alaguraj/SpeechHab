# SpeechHab

Short, calm speech-therapy practice on your phone, in **Hindi, Tamil and English**. Built for the Sarvam Year-End Hackathon (Open Innovation).

Patients play small games; the app listens, shows **which sound** was off and how to fix it, and keeps a record that therapists and families can read.

## Why it exists

Therapy happens in clinics, recovery happens in between. Home practice is boring and nobody can see whether it works. SpeechHab makes practice short, kind and measurable, in the languages people actually speak at home.

## Sarvam products used

| Product | Used for | Where |
|---|---|---|
| Saaras (speech to text, verbatim mode) | Hearing what the patient actually said | `backend/sarvam_client.py` |
| Bulbul (text to speech) | Model pronunciation, spoken prompts (voice-first mode) | `backend/sarvam_client.py` |
| Sarvam chat model | Plain-language summaries for families | `backend/sarvam_client.py`, `/api/report` |
| Instant voice cloning (beta) | Practice words in a family member's voice (with their consent) | `backend/sarvam_client.py`, `/api/family-voice` |

## How the scoring works

1. The target word is turned into expected sounds (`backend/phonemes.py`). Hindi and Tamil are written phonetically, so this is rule-based.
2. Saaras transcribes the attempt in verbatim mode, and that text is turned into sounds the same way.
3. The two sound sequences are aligned (`backend/scoring.py`). Each sound is marked clear, swapped, missing or extra, with a plain-language hint (for example "add a puff of air").

**Limits, stated plainly:** this compares what a speech recognizer heard, not the raw audio, so it can miss subtle distortions. A dedicated phoneme recognizer is on the roadmap. It is a practice aid, not a diagnostic tool, and has not been clinically validated.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # add your SARVAM_API_KEY
export $(grep -v '^#' .env | xargs)
uvicorn backend.main:app --reload
```

Open http://localhost:8000 on your phone's browser (same Wi-Fi) or desktop. Without an API key it runs in **demo mode** with tones for voices and simulated attempts, so the whole flow can be tried.

```bash
python -m pytest backend/tests -q
```

## Roadmap

- Game 2 (Which Word?, minimal pairs) and Game 3 (Loud and Clear)
- Therapist view with custom word lists
- Dedicated phoneme recognizer for subtler errors
- Offline mode and on-device processing for voice privacy
