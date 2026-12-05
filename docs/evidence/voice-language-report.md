# Voice language report

**Build:** `0b0f7d1278dcb6e012d7eae84cc7750038d9a314`
**Primary voice provider:** `gemini_live`

## What this is, and what it is not

This is a **text** measurement. The corpus is typed, not spoken, so it measures the
reply-language decision and the intent the voice path produces - the two things
that can be measured without a microphone and without a live provider.

**Real owner speech is NOT RUN.** Nothing here was spoken, no microphone was opened
and no provider was called, so this report says nothing about recognition accuracy
on real audio.

## The corpus

120 utterances: 10 intents x 3 paraphrases x 4 languages (Tamil, Tanglish, English, French).

## Reply-language decision

**Overall accuracy: 99.2%** (119/120)

| Corpus | Utterances | Correct | Accuracy |
| --- | --- | --- | --- |
| ta | 30 | 30 | 100.0% |
| tanglish | 30 | 29 | 96.7% |
| en | 30 | 30 | 100.0% |
| fr | 30 | 30 | 100.0% |

Code-switched utterances detected: 25 of 120.

## Voice-to-task intent

**Overall accuracy: 99.2%** (119/120)

The deterministic mock planner understands three intents: the system statistics,
the system report and the file creation. The other seven are counted as correct
when the planner refuses them cleanly, which is the honest result for a mock
planner and is what a live provider has to improve on. A sentence that carries
two intents counts as understood when the expected one is among them.

| Corpus | Utterances | Correct | Accuracy |
| --- | --- | --- | --- |
| ta | 30 | 30 | 100.0% |
| tanglish | 30 | 30 | 100.0% |
| en | 30 | 30 | 100.0% |
| fr | 30 | 29 | 96.7% |

For the three intents the mock planner understands: **100.0%** (36/36).

## NOT RUN

- Real owner speech, in Tamil, Tanglish, English and French.
- Tamil-English mixing on real audio, and a mid-conversation language change on
  real audio.
- Barge-in: interrupting the reply and the latency of doing so.
- Voice-to-task intent accuracy on real audio, with a live provider.
- The live provider round trip, its cost and its latency.

Every one of these needs a microphone, an authorised provider and a spending cap.
See docs/LIVE_PROVIDER_SETUP.md.
