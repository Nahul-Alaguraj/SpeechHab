# Can the scoring hear a wrong sound?

Measured on Dec 26 with `scripts/eval_pairs.py`. **These clips are computer voices (Bulbul, 3 speakers), not
patients or real people.** Each number rests on 6 to 18 clips, so treat it as a first signal, not a claim.
A clip can also be a bad rendering of the word, which counts against us here.

- **Errors detected:** the clip said the other word of the pair, and we flagged the sound that differs.
- **False alarm:** the clip said the right word, and we flagged it anyway.
- Equal detection and false-alarm rates mean the scoring is guessing.

### Backend: transcript, clips: tts

| Contrast | Clips | Not scored | Errors detected | False alarm on that sound | Any false alarm in word |
|---|---|---|---|---|---|
| en short vs long i | 6 | 0 | 100% (6/6) | 0% (0/6) | 0% (0/6) |
| en v vs w | 6 | 0 | 67% (4/6) | 67% (4/6) | 67% (4/6) |
| hi voicing | 6 | 0 | 100% (6/6) | 0% (0/6) | 33% (2/6) |
| hi retroflex vs dental | 12 | 0 | 50% (6/12) | 50% (6/12) | 50% (6/12) |
| hi aspiration | 18 | 0 | 94% (17/18) | 22% (4/18) | 44% (8/18) |
| hi r vs l | 6 | 0 | 100% (6/6) | 17% (1/6) | 33% (2/6) |
| hi sibilants | 6 | 0 | 100% (6/6) | 17% (1/6) | 17% (1/6) |
| ta ழ vs ல | 12 | 0 | 100% (12/12) | 25% (3/12) | 25% (3/12) |
| ALL | 72 | 0 | 88% (63/72) | 26% (19/72) | 36% (26/72) |


### Backend: audio, clips: tts

| Contrast | Clips | Not scored | Errors detected | False alarm on that sound | Any false alarm in word |
|---|---|---|---|---|---|
| en short vs long i | 6 | 0 | 100% (6/6) | 33% (2/6) | 83% (5/6) |
| en v vs w | 6 | 0 | 50% (3/6) | 67% (4/6) | 67% (4/6) |
| hi voicing | 6 | 0 | 83% (5/6) | 33% (2/6) | 67% (4/6) |
| hi retroflex vs dental | 12 | 0 | 42% (5/12) | 42% (5/12) | 58% (7/12) |
| hi aspiration | 18 | 0 | 33% (6/18) | 22% (4/18) | 56% (10/18) |
| hi r vs l | 6 | 0 | 83% (5/6) | 50% (3/6) | 83% (5/6) |
| hi sibilants | 6 | 0 | 100% (6/6) | 17% (1/6) | 17% (1/6) |
| ta ழ vs ல | 12 | 0 | 100% (12/12) | 33% (4/12) | 67% (8/12) |
| ALL | 72 | 0 | 67% (48/72) | 35% (25/72) | 61% (44/72) |

## What we decided

- The Saaras transcript backend stays the default: it catches more errors with fewer false alarms.
- **Retroflex vs dental (डाल / दाल) and v vs w are at chance level.** The app says so next to that pattern and
  ranks it below the patterns it can hear.
- The audio model (`facebook/wav2vec2-xlsr-53-espeak-cv-ft`, Apache-2.0) never output an aspirated or retroflex sound
  on these clips, and needs a 1.26 GB model file. It stays optional.

## Does listening twice help?

We also tried the same 72 clips with silence added around the word, with the `transcribe` mode of Saaras, and with a
sound flagged only when two hearings agree (Dec 26).

| Setup | Wrong sound caught | Correct sound flagged by mistake |
|---|---|---|
| **One hearing, verbatim (used in the app)** | 88% | 26% |
| Verbatim with added silence | 88% | 25% |
| Transcribe | 88% | 24% |
| Transcribe with added silence | 86% | 25% |
| Verbatim and transcribe must agree | 88% | 24% |

The differences are one or two clips out of 72, so none of them is a real improvement. The same clips are misheard each
time. We kept one hearing, because a second one doubles the cost of every attempt.

## Correct speech, whole word bank

Every word said correctly by 3 computer voices, one try each (`scripts/check_words.py`, Dec 26). "Clear" means no sound at
all was flagged. After this check we dropped the words that were flagged every time, and picked check-in words that did well.

| Language | Clips scored fully clear |
|---|---|
| Hindi | 87% (130/150) |
| Tamil | 64% (85/132) |
| English | 69% (85/123) |

This is why the Tamil and English check-ins are labelled as early versions in the app.

## Is the model voice right?

`scripts/validate_pair_audio.py` keeps a word clip only if Saaras hears the right word back, within six tries.

| Language | Right on the first try | Words with a checked clip | Usable pairs for Which Word? |
|---|---|---|---|
| Hindi | 90% (61/68) | 66 of 68 | 10 of 12 |
| Tamil | 68% (30/44) | 42 of 44 | 3 of 5 |
| English | 78% (31/40) | 38 of 41 | 6 of 9 |

Rejected: टीन, डाल, வழி, மணம், vest, vet, wary. They mostly came back as the other word of their pair.
First-try numbers are from the first run; two words were replaced and one was added after it.

## Measure your own recordings

Say each word of a pair, and save it as `eval/audio/human/<pair id>__<0 or 1>__<speaker>.webm`, where 0 or 1 is the word
that was really said (see `pairs.json`). Audio is git-ignored. Then run `python scripts/eval_pairs.py --source human`.
