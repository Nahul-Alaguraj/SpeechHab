# Can the scoring hear a wrong sound?

Measured on Dec 26 and 27 with `scripts/eval_pairs.py`. **These clips are computer voices (Bulbul, 3 speakers), not
patients or real people.** Each number rests on 6 to 18 clips, so treat it as a first signal, not a claim.
A clip can also be a bad rendering of the word, which counts against us here.

- **Errors detected:** the clip said the other word of the pair, and we flagged the sound that differs.
- **False alarm:** the clip said the right word, and we flagged it anyway.
- **Correct, but not sure:** the clip said the right word, and the app said it could not tell. This is never counted as a mistake.
- Equal detection and false-alarm rates mean the scoring is guessing.

### Backend: transcript, clips: tts

| Contrast | Clips | Not scored | Errors detected | False alarm on that sound | Correct, but not sure | Any false alarm in word |
|---|---|---|---|---|---|---|
| en short vs long i | 6 | 0 | 100% (6/6) | 0% (0/6) | 0% (0/6) | 0% (0/6) |
| en v vs w | 6 | 0 | 33% (2/6) | 33% (2/6) | 33% (2/6) | 33% (2/6) |
| hi voicing | 6 | 0 | 100% (6/6) | 0% (0/6) | 0% (0/6) | 33% (2/6) |
| hi retroflex vs dental | 12 | 0 | 0% (0/12) | 0% (0/12) | 50% (6/12) | 8% (1/12) |
| hi aspiration | 18 | 0 | 94% (17/18) | 22% (4/18) | 0% (0/18) | 44% (8/18) |
| hi r vs l | 6 | 0 | 100% (6/6) | 17% (1/6) | 0% (0/6) | 33% (2/6) |
| hi sibilants | 6 | 0 | 100% (6/6) | 17% (1/6) | 0% (0/6) | 17% (1/6) |
| ta ழ vs ல | 12 | 0 | 100% (12/12) | 25% (3/12) | 0% (0/12) | 25% (3/12) |
| ALL | 72 | 0 | 76% (55/72) | 15% (11/72) | 11% (8/72) | 26% (19/72) |

### Backend: audio, clips: tts

| Contrast | Clips | Not scored | Errors detected | False alarm on that sound | Correct, but not sure | Any false alarm in word |
|---|---|---|---|---|---|---|
| en short vs long i | 6 | 0 | 100% (6/6) | 33% (2/6) | 0% (0/6) | 83% (5/6) |
| en v vs w | 6 | 0 | 50% (3/6) | 67% (4/6) | 0% (0/6) | 67% (4/6) |
| hi voicing | 6 | 0 | 83% (5/6) | 33% (2/6) | 0% (0/6) | 67% (4/6) |
| hi retroflex vs dental | 12 | 0 | 42% (5/12) | 42% (5/12) | 0% (0/12) | 58% (7/12) |
| hi aspiration | 18 | 0 | 33% (6/18) | 22% (4/18) | 0% (0/18) | 56% (10/18) |
| hi r vs l | 6 | 0 | 83% (5/6) | 50% (3/6) | 0% (0/6) | 83% (5/6) |
| hi sibilants | 6 | 0 | 100% (6/6) | 17% (1/6) | 0% (0/6) | 17% (1/6) |
| ta ழ vs ல | 12 | 0 | 100% (12/12) | 33% (4/12) | 0% (0/12) | 67% (8/12) |
| ALL | 72 | 0 | 67% (48/72) | 35% (25/72) | 0% (0/72) | 61% (44/72) |

### Backend: both, clips: tts

| Contrast | Clips | Not scored | Errors detected | False alarm on that sound | Correct, but not sure | Any false alarm in word |
|---|---|---|---|---|---|---|
| en short vs long i | 6 | 0 | 100% (6/6) | 0% (0/6) | 33% (2/6) | 0% (0/6) |
| en v vs w | 6 | 0 | 17% (1/6) | 33% (2/6) | 33% (2/6) | 33% (2/6) |
| hi voicing | 6 | 0 | 83% (5/6) | 0% (0/6) | 33% (2/6) | 17% (1/6) |
| hi retroflex vs dental | 12 | 0 | 0% (0/12) | 0% (0/12) | 67% (8/12) | 0% (0/12) |
| hi aspiration | 18 | 0 | 33% (6/18) | 11% (2/18) | 22% (4/18) | 17% (3/18) |
| hi r vs l | 6 | 0 | 83% (5/6) | 17% (1/6) | 33% (2/6) | 33% (2/6) |
| hi sibilants | 6 | 0 | 100% (6/6) | 17% (1/6) | 0% (0/6) | 17% (1/6) |
| ta ழ vs ல | 12 | 0 | 100% (12/12) | 8% (1/12) | 42% (5/12) | 8% (1/12) |
| ALL | 72 | 0 | 57% (41/72) | 10% (7/72) | 35% (25/72) | 14% (10/72) |

## "Not sure" instead of a coin toss

Retroflex vs dental (डाल / दाल) and v vs w were at chance level: 10 of our 19 false alarms came from them. The app now
answers "not sure" when only such a difference was heard, and does not count the try for or against the person.

| 72 word-pair clips | Wrong sound caught | Correct sound flagged by mistake |
|---|---|---|
| Before | 88% (63/72) | 26% (19/72) |
| **With "not sure" (used in the app)** | 76% (55/72) | 15% (11/72) |
| Only the contrasts we can hear | 98% (53/54) | 17% (9/54) |

The detections we lost were lucky guesses. These clips are also where we found the problem, so we checked the rule on
other clips: the whole word bank, every word said correctly. Words flagged by mistake went from 20 to 15 of 150 in Hindi and from
13 to 5 of the 98 English clips we could score. Tamil did not change (47 of 132).

## Would two backends be better?

We also tried counting a sound only when Saaras and the audio model agree, and swept how strict the audio model should be
(its likelihood for the target word, per sound).

| Setup, before the "not sure" rule | Caught | False alarm | Not sure, correct word |
|---|---|---|---|
| Transcript | 88% | 26% | 0% |
| Both must agree | 62% | 17% | 28% |
| Transcript and audio likelihood, loosest limit (0.5) | 58% | 18% | 31% |
| Same, limit 1.0 | 47% | 15% | 26% |
| Same, limit 1.5 | 35% | 10% | 29% |
| Same, limit 2.0 | 10% | 3% | 26% |

No limit gave a better trade. The audio model cannot hear a puff of air, so it disagrees with most real mistakes there. It
stays optional: `SPEECHHAB_SCORING=both`.

## What we decided

- The Saaras transcript backend stays the default: it catches more errors with fewer false alarms.
- **Retroflex vs dental (डाल / दाल) and v vs w are not judged.** They are still practised, and the app says "not sure".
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

## Telugu, Kannada, Malayalam and Marathi

Measured on Dec 28 in the same way, with the same 3 computer voices. The pairs are in `data/words.json`.

| Language | Correct speech fully clear, all words tested | Words kept | Words that got a checked clip |
|---|---|---|---|
| Telugu | 66% (63/96) | 28 | 32 of 34 |
| Kannada | 77% (95/123) | 40 | 41 of 42 |
| Malayalam | 65% (70/108) | 34 | 36 of 38 |
| Marathi | 86% (111/129) | 43 | 43 of 45 |

Words without a checked clip were removed before the first column was measured. Words that were flagged every time were
removed after it, unless a word pair needs them.

| Contrast | Clips | Errors detected | False alarm on that sound |
|---|---|---|---|
| te voicing | 6 | 100% (6/6) | 17% (1/6) |
| te ల vs ళ | 6 | 83% (5/6) | 33% (2/6) |
| te ర vs ల | 6 | 83% (5/6) | 17% (1/6) |
| kn ಲ vs ಳ | 18 | 89% (16/18) | 17% (3/18) |
| kn ರ vs ಲ | 6 | 100% (6/6) | 0% (0/6) |
| kn voicing | 6 | 100% (6/6) | 0% (0/6) |
| ml ഴ vs ല | 6 | 83% (5/6) | 33% (2/6) |
| ml ല vs ള | 12 | 58% (7/12) | 42% (5/12) |
| ml ര vs ല | 6 | 100% (6/6) | 0% (0/6) |
| mr aspiration | 6 | 100% (6/6) | 0% (0/6) |
| mr voicing | 12 | 100% (12/12) | 0% (0/12) |
| mr ल vs ळ | 6 | 100% (6/6) | 33% (2/6) |
| ALL | 96 | 90% (86/96) | 17% (16/96) |

Malayalam ല vs ള is close to guessing, so after this test the app says "not sure" for it. Only pairs whose words both got
a checked clip are in the table, which makes it an easier test than the one at the top. Curled-back against dental sounds were
not tested here. They are treated as "not sure", as in Hindi.

## Measure your own recordings

Say each word of a pair, and save it as `eval/audio/human/<pair id>__<0 or 1>__<speaker>.webm`, where 0 or 1 is the word
that was really said (see `pairs.json`). Audio is git-ignored. Then run `python scripts/eval_pairs.py --source human`.
