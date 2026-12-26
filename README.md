# SpeechHab

Short, calm speech-therapy practice on your phone, in **Hindi, Tamil and English**. Built for the Sarvam Year-End Hackathon (Open Innovation).

Patients play small games; the app listens, shows **which sound** was off and how to fix it, and keeps a record that therapists and families can read.

## Why it exists

Therapy happens in clinics, recovery happens in between. Home practice is boring and nobody can see whether it works. SpeechHab makes practice short, kind and measurable, in the languages people actually speak at home.

## How practice is personalised

1. **Check-in** (Hindi for now): 13 words, one per sound group. If a sound is off, two more words check it, up to 20 words.
2. **Sound profile:** accuracy per sound and per pattern (puff of air, voice on or off, र and ल, स and श, tongue position). A sound "needs work" only after at least 3 tries and below 70%.
3. **Practice plan:** about 70% words for the weakest patterns, 20% review, 10% easy wins. A sound counts as clear after 80% in two sessions in a row, and steps back to easier words and a slower voice below 40%.

Silence, noise and unrelated words are never counted as mistakes. Raw audio is not stored, only results. The rules are in `backend/profile.py`.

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

**Limits, stated plainly:** this compares what a speech recognizer heard, not the raw audio, so it can miss subtle distortions. It is a practice aid, not a diagnostic tool, and has not been clinically validated.

### How well does it hear errors?

First measurement, on 72 **computer-voice** clips of minimal pairs (not patients, not real people):

| Scoring | Wrong sound detected | Correct sound flagged by mistake |
|---|---|---|
| Saaras transcript (used in the app) | 88% | 26% |
| Audio phoneme model (`wav2vec2-xlsr-53-espeak`) | 67% | 35% |

It does well on voicing, aspiration, र/ल and स/श. It is **at chance level for retroflex vs dental (डाल / दाल) and for v vs w**, and the app says so. Full table and method: [eval/RESULTS.md](eval/RESULTS.md). Next step: the same test with real recordings.

## Run it

Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env               # then add your SARVAM_API_KEY; it is loaded automatically
uvicorn backend.main:app --reload
```

Open http://localhost:8000. Restart the server after changing `.env`.

**On a phone:** browsers only allow the microphone on `https` links, so `http://<your computer's IP>` will not record. Use an https tunnel, for example `cloudflared tunnel --url http://localhost:8000`, and open the link it prints. Anyone with that link can use your Sarvam credits, so close it when you are done.

Without an API key it runs in **demo mode** with tones for voices and simulated attempts, so the whole flow can be tried.

```bash
python -m pytest backend/tests -q            # tests, no key needed
python scripts/smoke.py                      # live check of the Sarvam APIs
python scripts/eval_pairs.py --synth         # error detection and false alarms
python scripts/check_words.py hi-IN          # words that get flagged even when said well
```

The last three use your key and spend a few credits.

Optional audio-level scoring (experimental, 1.26 GB model): `pip install -r requirements-audio.txt`, put `onnx/model.onnx` and `vocab.json` from [this ONNX export](https://huggingface.co/qnighy/wav2vec2-xlsr-53-espeak-cv-ft-ONNX) in `models/phoneme/`, and set `SPEECHHAB_SCORING=audio`.

## Roadmap

- Game 2 (Which Word?, minimal pairs) and Game 3 (Loud and Clear)
- Therapist view with custom word lists
- Measure detection on real recordings, and hear retroflex vs dental reliably
- Check-in for Tamil and English
- Offline mode and on-device processing for voice privacy
