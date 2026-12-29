<div align="center">

<img src="frontend/icon-192.png" alt="SpeechHab logo" width="88">

# SpeechHab

**Short, calm speech practice on your phone, in हिन्दी, தமிழ், తెలుగు, ಕನ್ನಡ, മലയാളം, मराठी and English.**

Say a word. See which letter was off, and how to fix it.

[![tests](https://github.com/Nahul-Alaguraj/SpeechHab/actions/workflows/tests.yml/badge.svg)](https://github.com/Nahul-Alaguraj/SpeechHab/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0B7A72)
![Powered by Sarvam AI](https://img.shields.io/badge/powered%20by-Sarvam%20AI-0B7A72)

### [▶ Watch the demo (8 minutes)](https://youtu.be/SvsUrNHXsqE)

<a href="https://youtu.be/SvsUrNHXsqE"><img src="https://img.youtube.com/vi/SvsUrNHXsqE/maxresdefault.jpg" alt="Watch the SpeechHab demo video on YouTube" width="560"></a>

</div>

| Follow your path | Say a word | See what was off | Know your sounds | Watch it change |
|:---:|:---:|:---:|:---:|:---:|
| <img src="docs/img/today.png" alt="Today screen: start a session, points for effort, and a path of short lessons for each sound" width="160"> | <img src="docs/img/practice.png" alt="Practice screen with the Hindi word for flower, split into letters, and a round record button" width="160"> | <img src="docs/img/feedback.png" alt="Feedback sheet: the letter फू is marked different, with a tip to add a puff of air" width="160"> | <img src="docs/img/sound-map.png" alt="Sound map: a chart of Hindi consonants, each marked clear, needs work or not enough tries" width="160"> | <img src="docs/img/progress.png" alt="Progress screen comparing the first check-in with now" width="160"> |

<p align="center"><sub>Feedback, sound map and progress are shown with simulated or demo data.</sub></p>

**Contents:** [Features](#features) · [Languages](#languages) · [Architecture](#architecture) · [Why it is built this way](#why-it-is-built-this-way) · [Accuracy](#how-well-does-it-hear-mistakes) · [Requirements](#requirements) · [Set up](#set-up-on-your-computer) · [Docker](#run-it-with-docker) · [Settings](#settings) · [Deploy](#put-it-online) · [Privacy](#privacy)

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
| **Setup** | Choose one or more languages, a daily goal and a reminder. With an account, your languages and goal are the same on every device. |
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

| Language | Words | Correct computer speech scored fully clear |
|---|:---:|:---:|
| Hindi | 68 | 87% |
| Marathi | 43 | 86% |
| Kannada | 40 | 77% |
| English | 41 | 69% |
| Telugu | 28 | 66% |
| Malayalam | 34 | 65% |
| Tamil | 44 | 64% |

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

Every call is in [`backend/sarvam_client.py`](backend/sarvam_client.py). It tries again when Sarvam is busy, and logs only timing and status, never what was said.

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

## Architecture

One FastAPI server does everything: it serves the web app, applies the scoring rules, stores results and calls Sarvam. The browser never sees the API key.

```mermaid
flowchart TB
    subgraph Phone["Phone browser"]
        UI["Web app<br>plain JS modules"]
        SW["Service worker<br>keeps the app and word clips"]
    end
    subgraph Server["FastAPI server"]
        API["main.py, auth.py, care.py<br>API routes"]
        Guard["guard.py<br>daily limits"]
        Rules["phonemes, scoring, profile, path<br>pure rules, no network"]
        Client["sarvam_client.py<br>retries, demo mode"]
    end
    Data["words.json<br>7 languages"]
    DB[("SQLite or Postgres")]
    Files["Checked clips<br>and voice cache"]
    Sarvam["Sarvam APIs"]

    UI --> SW --> API
    API --> Guard --> Client --> Sarvam
    API --> Rules
    Data --> Rules
    API --> DB
    API --> Files
```

### What happens when you say a word

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Server
    participant V as Saaras
    participant D as Database
    B->>S: Recording and word id
    S->>S: Check the size and today's limit
    S->>V: Audio and language, not the word
    V-->>S: Transcript, word for word
    S->>S: Split both words into sounds and align them
    alt Silence, noise or an unknown word
        S-->>B: "Try again", nothing saved
    else Usable
        S->>D: Save the sound results, never the audio
        S-->>B: Result for each letter, with one tip
    end
```

**An example.** The word is फल (fruit) and the person says पल.

| Step | Result | Code |
|---|---|---|
| Saaras writes what it heard | `पल` | [`sarvam_client.py`](backend/sarvam_client.py) |
| Both words become sounds | `pʰ a l` and `p a l` | [`phonemes.py`](backend/phonemes.py) |
| The sounds are lined up (Levenshtein alignment) | `pʰ→p`, `a→a`, `l→l` | [`scoring.py`](backend/scoring.py) |
| Each sound is marked `ok`, `swapped`, `missing`, `extra` or `unsure` | `pʰ` was swapped | [`scoring.py`](backend/scoring.py) |
| The result is tied back to the letter on screen | फ, "Lips, voice off, with a puff of air." | [`scoring.py`](backend/scoring.py), [`main.py`](backend/main.py) |

### From results to the next session

[`profile.py`](backend/profile.py) turns saved results into a sound map, and the sound map into practice.

| Rule | Value |
|---|---|
| Tries needed before a sound gets a label | 3 |
| Tries that count | the latest 12 for each sound |
| "Needs work" | below 70% clear |
| "Clear" | 80% or more in each of the last two sessions |
| Step back to easier words and slower audio | below 40% in the latest session |
| "Not sure" | 30% or more of the tries could not be judged |
| Mix of words in a session | about 70% sounds to work on, 20% improving sounds, 10% easy words |

Sounds are also grouped into **patterns**, such as "puff of air" or "voice on or off", because sounds that share a feature often go wrong together. The learning path has one unit for each pattern.

### Project map

```text
backend/
  main.py              API routes; connects everything below
  phonemes.py          letters to sounds, for every script
  scoring.py           lines up expected and heard sounds
  scoring_backends.py  transcript, audio or both, behind one interface
  profile.py           sound map, check-in and session planning
  path.py              lessons, points and session log
  games.py             rules for the picture and picking games
  sentences.py         checks what the chat model writes
  sarvam_client.py     every Sarvam call, retries and demo mode
  guard.py             daily limits on paid calls
  storage.py           SQLite or Postgres
  auth.py, care.py     accounts, share links and therapist access
  content.py           loads the languages from words.json
  sample.py            made-up data for "Try with sample data"
  tests/               automated tests, no key needed
frontend/              HTML, CSS and JavaScript, no build step
data/words.json        words, letter tables, patterns and prompts
data/audio/            word recordings that passed our check
eval/                  how we measured accuracy, and the results
scripts/               live API check, clip maker and measurements
```

## Why it is built this way

| Choice | Why | What it costs |
|---|---|---|
| **Score sounds with our own rules**, not a language model | The same recording text always gives the same result, each result can be explained, and it can be tested without a network | Someone has to write a letter table for each language |
| **Saaras in verbatim mode, never told the target word** | A recogniser that knows the answer leans towards it, and would hide the mistake we are looking for | It hears a few correct words wrongly |
| **Letter-to-sound rules for Indian scripts, a word list for English** | Indian scripts are mostly written as they sound, so rules work. English spelling is not | English can only score words we have listed. Some details of Indian languages, such as dropped vowels inside Hindi words, are not modelled |
| **A "not sure" result** | Some contrasts did little better than guessing in our tests. Marking them wrong would be a coin toss | Some real mistakes are not pointed out |
| **Transcript scoring by default, audio model optional** | In our tests the audio model caught fewer mistakes, raised more false alarms and needs a 1.26 GB file | We compare text, so very subtle errors can be missed |
| **The chat model suggests, our rules check** | A sentence is shown only if it is short, in the right script and has the sound being practised | Sometimes no sentence passes, and the person has to try again |
| **Word clips are made ahead and checked** | A wrong model voice would teach the wrong sound. Stored clips also load fast and cost nothing to replay | About 9 MB of audio in the repo |
| **Languages are data** | Seven languages share the same scoring code, so a fix helps all of them | `words.json` is large, so tests check its structure |
| **FastAPI, and one server** | It checks inputs for us and documents the API by itself. One address means one deploy and no cross-site setup | The app and the API cannot be scaled separately |
| **Plain JavaScript, no framework** | Nothing to build, a small download, and it starts quickly on a basic phone | We wrote small helpers ourselves |
| **SQLite at home, Postgres online** | SQLite needs no setup. Many free hosts wipe their disk, so online data needs a real database | Two databases to support, so the tests run on both |
| **Daily limits, then demo mode** | A public link could spend all the credits. Demo mode keeps the app usable | Results in demo mode are simulated. They are labelled, and kept apart from real ones |
| **An account is optional** | People can start practising straight away | Without one, clearing the browser loses the results |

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
- **Strongest in Hindi and Marathi.** The other languages mark more correct words as off.
- It compares what a speech recogniser wrote, not the sound itself, so it can miss subtle errors.
- The word lists have not been reviewed by a native-speaking linguist.

Full tables and method: [eval/RESULTS.md](eval/RESULTS.md). What every number in the app means: [docs/metrics.md](docs/metrics.md)

## Requirements

| | Needed? | Notes |
|---|---|---|
| **Python 3.10 or newer** | Yes, unless you use Docker | Tested on 3.12. Check with `python --version` |
| **Git** | Yes | Check with `git --version` |
| **A recent browser** | Yes | Chrome, Edge, Safari or Firefox, with a microphone |
| **About 100 MB of disk space** | Yes | The project and its Python packages |
| **[Sarvam API key](https://dashboard.sarvam.ai)** | For real speech | Without one, the app runs in demo mode: listed words still play, but attempts are simulated |
| **Docker** | Optional | Replaces Python. The image is about 280 MB |
| **Postgres** | Optional | SQLite is used if you do nothing |

You do not need Node.js, a build step or a graphics card. The Python packages are in [`requirements.txt`](requirements.txt).

## Set up on your computer

**1. Get the code**

```bash
git clone https://github.com/Nahul-Alaguraj/SpeechHab.git
cd SpeechHab
```

**2. Install the packages** in their own environment

macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

**3. Add your key.** Open `.env` and paste your key after `SARVAM_API_KEY=`. Leave it empty for demo mode. Git ignores this file, so your key stays on your computer.

**4. Start the app**

```bash
uvicorn backend.main:app --reload
```

**5. Check that it works**

| Open | You should see |
|---|---|
| http://localhost:8000 | The home page. The app itself is at `/app` |
| http://localhost:8000/health | `{"ok":true}` |
| http://localhost:8000/api/config | `"mock":false` with a key, `"mock":true` in demo mode |
| http://localhost:8000/docs | Every API route, which you can try from the page |

Press `Ctrl+C` to stop. Next time, activate the environment again and repeat step 4.

### Use it on your phone

Phone browsers allow the microphone only on `https` pages, so your computer's local address is not enough. With the app running, install [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) and run this in a second terminal:

```bash
cloudflared tunnel --url http://localhost:8000
```

Open the `https` link it prints. Anyone with the link can use your app and your credits, so stop the tunnel when you are done.

### Run it with Docker

Do step 1, copy `.env.example` to `.env`, add your key, then:

```bash
docker build -t speechhab .
docker run --rm -p 8000:8000 --env-file .env -v speechhab-data:/var/speechhab speechhab
```

Open http://localhost:8000. The `speechhab-data` volume keeps accounts and results when the container is replaced.

### Settings

All settings go in `.env`. Restart the app after a change.

| Setting | Default | What it does |
|---|---|---|
| `SARVAM_API_KEY` | empty | Your key. Empty means demo mode |
| `SARVAM_TTS_MODEL`, `SARVAM_TTS_SPEAKER` | `bulbul:v3`, `shubh` | The voice. Change both together, because each model has its own speakers |
| `SARVAM_CHAT_MODEL` | `sarvam-105b-conversations` | Writes sentences and family summaries |
| `DATABASE_URL` | empty | A Postgres address. Empty means SQLite |
| `SPEECHHAB_DB` | `data/speechhab.db` | Where the SQLite file goes |
| `SPEECHHAB_CACHE` | `data/cache` | Where generated voices are kept |
| `SPEECHHAB_CAP_...` | see [`.env.example`](.env.example) | Daily limits, as `per visitor,everyone together` |
| `SPEECHHAB_IP_HEADER` | empty | The header that holds the visitor's address behind a proxy. Use only one that your host sets itself |
| `SPEECHHAB_SCORING` | `transcript` | `audio` and `both` are experimental. They need `requirements-audio.txt`, plus an ONNX copy of the [audio model](https://huggingface.co/facebook/wav2vec2-xlsr-53-espeak-cv-ft) as `model.onnx`, with its `vocab.json`, in `models/phoneme/`. The model is not included |

### Tests and scripts

```bash
python -m pytest backend/tests -q          # no key needed, takes under a minute
python scripts/smoke.py                    # live check of the Sarvam APIs
python scripts/eval_pairs.py --synth       # measures accuracy with computer voices
```

The last two use your key and spend a few credits. GitHub runs the tests on every push, on both SQLite and Postgres.

### Add a language

1. Add an entry to [`data/words.json`](data/words.json). Copy a similar language: Telugu for one with its own script, Marathi for one written in Devanagari.
2. Run the tests. They check that the entry is complete.
3. Run `python scripts/validate_pair_audio.py` to make the word clips. It keeps only those Saaras hears correctly, and it spends credits.
4. Run `python scripts/eval_pairs.py --synth`, and mark any pattern it cannot hear as `uncertain`.
5. Ask a native speaker to check the words.

### Something not working?

| Problem | Fix |
|---|---|
| "Demo mode: no Sarvam key is set" | Add the key to `.env`, then stop and start the server |
| `uvicorn` is not recognised | Activate the environment again (step 2), or use `python -m uvicorn backend.main:app --reload` |
| `No module named backend` | Run the command from the `SpeechHab` folder |
| PowerShell blocks `Activate.ps1` | Run `Set-ExecutionPolicy -Scope Process RemoteSigned`, then try again |
| Port 8000 is in use | Add `--port 8001` and open http://localhost:8001 |
| The microphone does not work on a phone | Use an `https` link, as in [Use it on your phone](#use-it-on-your-phone) |
| You want to start with no saved results | Stop the app and delete `data/speechhab.db`. This removes all local accounts and results |

## Put it online

**On Render,** using [`render.yaml`](render.yaml):

1. Fork this repo.
2. In Render, choose **New > Blueprint** and pick your fork.
3. Paste your Sarvam key when asked. Render then creates the app and a Postgres database.

Things to know about the free plan:

- **Render deletes free databases after 30 days.** Move to a paid plan before then to keep the data.
- The app sleeps after 15 quiet minutes. The next visit can take about a minute, and may show a **502** page until the app is up. Phones that have opened it before show the app straight away, with a "waking up" message.
- To keep it awake, ask a free uptime monitor to open `/health` every 5 to 10 minutes.

**On any other host that runs containers,** use the [`Dockerfile`](Dockerfile). Set `SARVAM_API_KEY`, then either set `DATABASE_URL` or mount a disk at `/var/speechhab`. Serve it over `https`, or the microphone will not work.

## Privacy

- **Your practice recordings are not saved.** They go to Sarvam to be turned into text, and we keep only which sounds were clear.
- **An account is optional.** Without one, results are stored under a random code for your device, and clearing the browser loses it.
- **With an account,** we keep your email, your name if you gave it, the languages and daily goal you chose, and a salted scrypt hash of your password. The login is an HttpOnly cookie that lasts 30 days, and logging out ends it on the server.
- **Family voices need consent.** Sarvam stores the voice, and you can delete it at any time.
- **Delete everything** in Settings, in one step.
- **You decide who sees your results.** Share links are read-only, stop after 30 days, and can be turned off. Therapists need your yes, and you can end their access.
- **Still a prototype.** Emails are not verified, and a forgotten password cannot be reset yet. Anyone can sign up as a therapist, so say yes only to someone you know.

## Built with

Python and FastAPI, with SQLite on your computer and Postgres when deployed. Plain JavaScript, no front-end framework. Sources we relied on are in [docs/references.md](docs/references.md).

Made for the Sarvam Year-End Hackathon, Open Innovation track.
