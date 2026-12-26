<div align="center">

<img src="frontend/icon-192.png" alt="SpeechHab logo" width="88">

# SpeechHab

**Short, calm speech practice on your phone, in हिन्दी, தமிழ் and English.**

Say a word. See which letter was off, and how to fix it.

[![tests](https://github.com/Nahul-Alaguraj/SpeechHab/actions/workflows/tests.yml/badge.svg)](https://github.com/Nahul-Alaguraj/SpeechHab/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0B7A72)
![Powered by Sarvam AI](https://img.shields.io/badge/powered%20by-Sarvam%20AI-0B7A72)

</div>

| Practise | See what was off | Know your sounds | Watch it change |
|:---:|:---:|:---:|:---:|
| <img src="docs/img/practice.png" alt="Practice screen with the Hindi word for red, split into letters, and a round record button" width="200"> | <img src="docs/img/feedback.png" alt="Feedback sheet: the letter फू is marked different, with a tip to add a puff of air" width="200"> | <img src="docs/img/sound-map.png" alt="Sound map: a chart of Hindi consonants, each marked clear, needs work or not enough tries" width="200"> | <img src="docs/img/progress.png" alt="Progress screen comparing the first check-in with now" width="200"> |

<p align="center"><sub>Feedback, sound map and progress are shown with simulated or demo data.</sub></p>

## Why

Speech therapy happens in the clinic. Recovery happens at home, in between, where practice is lonely, dull and hard to judge on your own. Few tools help in the languages people speak at home.

SpeechHab makes home practice **short** (3 to 10 minutes), **specific** (this letter, this fix) and **kind** (no scores to chase, no streaks to lose).

> SpeechHab is a practice aid. It does not diagnose or treat anything, and it has not been clinically validated.

## Try it in two minutes

1. Choose a language and do the **check-in**: say 10 to 20 everyday words. You can stop to rest and carry on later.
2. Open **My sounds** and tap a letter to practise it.
3. Open **Progress** and choose **Try with sample data** to see ten days of practice at once.

No API key? It still runs, in demo mode.

## Features

| | |
|---|---|
| **Check-in** | A few words find which sounds to work on. A sound that was off gets two more words, to be sure. |
| **Listen and Repeat** | Every letter is lined up with its sound. The one that was off is pointed out, with one tip. |
| **Sound map** | Your results on the traditional consonant chart, with the number of tries on every letter. |
| **Which Word?** | A listening game with words that sound alike, such as फल and पल. |
| **Sentences** | Written for the sounds you are practising, with Roman script and meaning. |
| **Family voice** | Hear practice words in the voice of someone you know, with their consent. |
| **For the family** | A plain-language summary in English, Hindi or Tamil, and a one-page report to print. |

**Made to be easy to use:** large buttons, a voice guide, three text sizes, high contrast, icons that always have a label, and help on every app screen. An automated accessibility check (axe-core, WCAG 2.2 AA rules) finds no problems on the screens we tested, in the standard and high-contrast looks. You can skip or rest at any time.

## Built with Sarvam

| Sarvam product | What it does here |
|---|---|
| **Saaras** speech to text | Hears what was actually said, word for word |
| **Bulbul** text to speech | Says the model words, prompts and summaries |
| **Sarvam chat model** | Writes practice sentences and family summaries |
| **Voice cloning** (beta) | Family voice |
| **Transliteration** | Roman script, for people who speak a language but do not read its script |
| **Translation** | Shows what a sentence means |

Every call is in [`backend/sarvam_client.py`](backend/sarvam_client.py).

## How it works

```mermaid
flowchart LR
    A[You say a word] --> B[Saaras writes down<br>what it heard]
    B --> C[Both words are<br>split into sounds]
    C --> D[Sounds are compared<br>one by one]
    D --> E[Feedback on<br>the exact letter]
    D --> F[Sound map]
    F --> G[Next session]
    G --> A
```

- **Mistakes are not hidden.** Saaras is never told which word to expect.
- **Bad recordings do not count.** Silence, noise and unrelated words are ignored, not marked wrong.
- **No quick judgements.** A sound gets a label only after three tries.
- **Checked model voices.** A practice clip is used only if Saaras hears the right word back.
- **Checked sentences.** The chat model suggests, and our own sound rules decide what is shown.

## How well does it hear mistakes?

We measured it, and we show the weak spots too. This is from 72 **computer-voice** clips of word pairs that differ by one sound, not from patients or real people.

| | Wrong sound caught | Correct sound flagged by mistake |
|---|:---:|:---:|
| **Used in the app** (Saaras transcript) | **88%** | **26%** |
| Alternative we tested (audio phoneme model) | 67% | 35% |

- **Good at:** puff of air (फ / प), voice on or off (ब / प), र / ल, स / श, and short or long i.
- **Not reliable for:** डाल / दाल and v / w, where it does no better than guessing. The app says so next to those sounds.
- **Strongest in Hindi.** Correct computer speech was fully clear 87% of the time in Hindi, 69% in English and 64% in Tamil. The Tamil and English check-ins are marked as early versions.
- It compares what a speech recogniser wrote, not the sound itself, so it can miss subtle errors.
- The word lists have not been reviewed by a native-speaking linguist.

Full tables and method: [eval/RESULTS.md](eval/RESULTS.md)

## Run it yourself

You need Python 3.10 or newer, and a [Sarvam API key](https://dashboard.sarvam.ai) for real speech.

**macOS or Linux**

```bash
git clone https://github.com/Nahul-Alaguraj/SpeechHab.git
cd SpeechHab
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn backend.main:app --reload
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/Nahul-Alaguraj/SpeechHab.git
cd SpeechHab
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn backend.main:app --reload
```

Open **http://localhost:8000**. To use real speech, put your key after `SARVAM_API_KEY=` in `.env` and restart the server.

<details>
<summary><b>Something not working?</b></summary>

| Problem | Fix |
|---|---|
| "Demo mode: no Sarvam key is set" | Add the key to `.env`, then stop and start the server. |
| The microphone does not work on a phone | Browsers allow it only on `https` links. Deploy the app, or run `cloudflared tunnel --url http://localhost:8000` and open the link it prints. |
| Port 8000 is in use | Add `--port 8001` and open http://localhost:8001. |
| PowerShell blocks `Activate.ps1` | Run `Set-ExecutionPolicy -Scope Process RemoteSigned`, then try again. |

</details>

<details>
<summary><b>Tests and scripts</b></summary>

```bash
python -m pytest backend/tests -q          # no key needed
python scripts/smoke.py                    # live check of the Sarvam APIs
python scripts/eval_pairs.py --synth       # the measurements above
```

The two scripts use your key and spend a few credits.

</details>

<details>
<summary><b>Deploy</b></summary>

The [`Dockerfile`](Dockerfile) is for any host that runs containers. On Render, choose **New > Blueprint**, pick your copy of the repo, and paste your key when asked.

- Paid calls have daily limits, per visitor and in total. At the attempt limit, a visitor moves to demo mode. The limits are listed in [`.env.example`](.env.example).
- Mount a disk at `/var/speechhab` to keep results. Without one, a restart may clear them.

</details>

## Privacy

- **Your practice recordings are not saved.** They go to Sarvam to be turned into text, and we keep only which sounds were clear.
- **No account.** Results are stored under a random code for your device.
- **Family voices need consent.** Sarvam stores the voice, and you can delete it at any time.
- **Delete everything** in Settings, in one step.
- Anyone who has the link to your report can read it, so share it with care.

## Built with

Python, FastAPI and SQLite, with plain JavaScript and no front-end framework. Sources we relied on are in [docs/references.md](docs/references.md).

Made for the Sarvam Year-End Hackathon, Open Innovation track.
