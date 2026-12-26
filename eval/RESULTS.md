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

## Next: real recordings

Say each word of a pair, and save it as `eval/audio/human/<pair id>__<0 or 1>__<speaker>.webm`, where 0 or 1 is the word
that was really said (see `pairs.json`). Audio is git-ignored. Then run `python scripts/eval_pairs.py --source human`.
