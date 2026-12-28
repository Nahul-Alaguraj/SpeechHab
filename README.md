<div align="center">

<img src="frontend/icon-192.png" alt="SpeechHab logo" width="88">

# SpeechHab

**Short, calm speech practice on your phone, in हिन्दी, தமிழ், తెలుగు, ಕನ್ನಡ, മലയാളം, मराठी and English.**

Say a word. See which letter was off, and how to fix it.

[![tests](https://github.com/Nahul-Alaguraj/SpeechHab/actions/workflows/tests.yml/badge.svg)](https://github.com/Nahul-Alaguraj/SpeechHab/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0B7A72)
![Powered by Sarvam AI](https://img.shields.io/badge/powered%20by-Sarvam%20AI-0B7A72)

</div>

| Follow your path | Say a word | See what was off | Know your sounds | Watch it change |
|:---:|:---:|:---:|:---:|:---:|
| <img src="docs/img/today.png" alt="Today screen: start a session, points for effort, and a path of short lessons for each sound" width="160"> | <img src="docs/img/practice.png" alt="Practice screen with the Hindi word for flower, split into letters, and a round record button" width="160"> | <img src="docs/img/feedback.png" alt="Feedback sheet: the letter फू is marked different, with a tip to add a puff of air" width="160"> | <img src="docs/img/sound-map.png" alt="Sound map: a chart of Hindi consonants, each marked clear, needs work or not enough tries" width="160"> | <img src="docs/img/progress.png" alt="Progress screen comparing the first check-in with now" width="160"> |

<p align="center"><sub>Feedback, sound map and progress are shown with simulated or demo data.</sub></p>

## Why

Speech therapy happens in the clinic. Recovery happens at home, in between, where practice is lonely, dull and hard to judge on your own. Few tools help in the languages people speak at home.

SpeechHab makes home practice **short** (3 to 10 minutes), **specific** (this letter, this fix) and **kind** (points are for effort, and there are no streaks to lose).

> SpeechHab is a practice aid, not a clinical tool. It does not diagnose or treat anything, and it has not been clinically validated.

## Try it in two minutes

1. Choose a language and do the **check-in**: say 10 to 20 everyday words. You can stop to rest and carry on later.
2. Open **My sounds** and tap a letter to practise it.
3. Open **Progress** and choose **Try with sample data** to see ten days of practice at once.

No API key? It still runs, in demo mode.

## Features

| | |
|---|---|
| **Check-in** | A few words find which sounds to work on. A sound that was off gets two more words, to be sure. |
| **Your path** | A ladder of short lessons for each sound pattern, weakest first. A lesson opens when the last one is finished, not passed, and you can skip ahead. |
| **Say It** | Every letter is lined up with its sound. The one that was off is pointed out, with one tip. |
| **Sound map** | Your results on the traditional consonant chart, with the number of tries on every letter. |
| **Pick and Say** | Three words, one is played, you say it. If we heard a different word we ask which one you meant, so mishearing is never counted as a speech mistake. |
| **Name It** | Say what is in the picture. Another name for the picture is not counted as a mistake. |
| **On Air** | Read a tiny radio show. Your pace is compared only with your own usual pace. |
| **Say to Build** | Say each word to put a line together, then say the whole line. |
| **Which Word?** | A listening game with words that sound alike, such as फल and पल. |
| **Sentences** | Written for the sounds you are practising, with Roman script and meaning. |
| **Family voice** | Hear practice words in the voice of someone you know, with their consent. |
| **For the family** | A plain-language summary in any of the app's languages, and a one-page report to print or share with a read-only link that expires. |
| **For therapists** | See practice between sessions and set the sounds for the week. They see nothing until the person says yes. Try it with made-up people at `/therapist?demo`. |
| **Account, if you want one** | Practise without signing up. An account keeps your results and opens them on any device, and what you practised before signing up can come with you. |
| **Your data** | Session log, how each session felt, a CSV download, and a calendar reminder. |

**Made to be easy to use:** large buttons, a voice guide, three text sizes, high contrast, icons that always have a label, and help on every app screen. An automated accessibility check (axe-core, WCAG 2.2 AA rules) finds no problems on the screens we tested, in the standard and high-contrast looks. You can skip or rest at any time.

## Languages

| Language | Stage | Words | Correct computer speech scored fully clear |
|---|---|:---:|:---:|
| Hindi | Full | 68 | 87% |
| Marathi | Beta | 43 | 86% |
| Kannada | Beta | 40 | 77% |
| English | Beta | 41 | 69% |
| Telugu | Beta | 28 | 66% |
| Malayalam | Beta | 34 | 65% |
| Tamil | Beta | 44 | 64% |

Every language has the check-in, the sound map, the learning path and the games. A language is data, not code: its letter table, words and
scripts live in [`data/words.json`](data/words.json). No word list has been reviewed by a native-speaking linguist yet.

## Built with Sarvam

| Sarvam product | What it does here |
|---|---|
| **Saaras** speech to text | Hears what was actually said, word for word, and times each word for On Air |
| **Bulbul** text to speech | Says the model words, prompts and summaries |
| **Sarvam chat model** | Writes practice sentences and family summaries |
| **Voice cloning** (beta) | Family voice |
| **Transliteration** | Roman script, for people who speak a language but do not read its script. Shown only when our letter rules agree with it |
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
- **"Not sure" is an answer.** Where our tests show we cannot hear a difference, the app says so and does not judge.
- **No quick judgements.** A sound gets a label only after three tries.
- **Checked model voices.** A practice clip is used only if Saaras hears the right word back.
- **Checked sentences.** The chat model suggests, and our own sound rules decide what is shown.

## How well does it hear mistakes?

We measured it, and we show the weak spots too. This is from 72 **computer-voice** clips of word pairs that differ by one sound, not from patients or real people.

| | Wrong sound caught | Correct sound flagged by mistake |
|---|:---:|:---:|
| **Used in the app** (Saaras transcript, with "not sure") | **76%** | **15%** |
| The same, without "not sure" | 88% | 26% |
| Audio phoneme model alone | 67% | 35% |
| Both must agree | 57% | 10%, and 35% "not sure" |

- **Good at:** puff of air (फ / प), voice on or off (ब / प), र / ल, स / श, and short or long i.
- **Cannot hear:** डाल / दाल, v / w, and Malayalam ല / ള, where it did little or no better than guessing. The app now says "not sure" instead. Leaving those out, it caught 53 of 54 wrong sounds and flagged 9 of 54 correct ones.
- The version where both must agree has fewer false alarms, but misses many real mistakes and needs a 1.26 GB model. It is optional (`SPEECHHAB_SCORING=both`).
- **Newer languages, measured separately:** in Telugu, Kannada, Malayalam and Marathi it caught 90% (86/96) of wrong sounds and flagged 17% (16/96) of correct ones, before Malayalam ല / ള was moved to "not sure".
- **Strongest in Hindi and Marathi.** Every other language is marked beta in the app.
- It compares what a speech recogniser wrote, not the sound itself, so it can miss subtle errors.
- The word lists have not been reviewed by a native-speaking linguist.

Full tables and method: [eval/RESULTS.md](eval/RESULTS.md). What every number in the app means: [docs/metrics.md](docs/metrics.md)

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
- The Blueprint also makes a free Postgres database for accounts and results, because a free Render app loses its own files whenever it sleeps. **Render deletes free databases after 30 days**, so move to a paid plan before then to keep the data.
- On another host, set `DATABASE_URL` to any Postgres database, or mount a disk at `/var/speechhab`.
- A free app sleeps after 15 quiet minutes. The next visit then takes about a minute to load.

</details>

## Privacy

- **Your practice recordings are not saved.** They go to Sarvam to be turned into text, and we keep only which sounds were clear.
- **An account is optional.** Without one, results are stored under a random code for your device, and clearing the browser loses it.
- **With an account,** we keep your email, your name if you gave it, and a salted scrypt hash of your password. The login is an HttpOnly cookie that lasts 30 days, and logging out ends it on the server.
- **Family voices need consent.** Sarvam stores the voice, and you can delete it at any time.
- **Delete everything** in Settings, in one step.
- **You decide who sees your results.** Share links are read-only, stop after 30 days, and can be turned off. Therapists need your yes, and you can end their access.
- **Still a prototype.** Emails are not verified, and a forgotten password cannot be reset yet. Anyone can sign up as a therapist, so say yes only to someone you know.

## Built with

Python and FastAPI, with SQLite on your computer and Postgres when deployed. Plain JavaScript, no front-end framework. Sources we relied on are in [docs/references.md](docs/references.md).

Made for the Sarvam Year-End Hackathon, Open Innovation track.
