# The language policy

**Date:** 2026-12-05
**Status:** in force for the voice path. The decision logic lives in
`src/jarvis/voice/policy.py` and is covered by
`tests/unit/test_voice_language_policy.py`.

## The primary provider

**Gemini Live (`gemini_live`) is the primary voice provider.** It is the only remote
provider that declares Tamil, English and French with live audio and streaming in both
directions, so it is the one that can carry the four-language acceptance. The provider
selector prefers it whenever it is eligible; an explicit owner choice still wins over it,
and every decision is recorded with the full score table.

The other providers stay available: `openai` (English and French), `minimax` (Tamil,
English and French, cheaper), `groq` (speech and transcription, no live audio) and
`local` (fixtures only, no model, no network).

## The rules

| The owner speaks | The reply is |
|---|---|
| Tamil | **Tamil**, primarily natural conversational Tamil. English technical terms and familiar English phrases may be mixed in where that is clearer. A text reply uses the Tamil script by default. |
| Tanglish (Tamil in Latin letters) | **Tamil**, the same way |
| Tamil mixed with English | **Tamil**, with the English terms the owner used |
| English | **English** |
| Another supported language (French) | **That language** |
| Nothing that carries a language of its own | **The language of the conversation so far**, and English when there is no conversation yet |

Language and code-switching are decided **per turn**. The conversation context is used
for short utterances, for names, for product names and for technical vocabulary - it
never overrides a clear language change. "Jarvis" or "report" on their own do not turn a
Tamil conversation into an English one.

When the recognition is uncertain **and** the requested action would materially change
(the risk is R1, R2 or R3), the assistant asks the owner to confirm instead of guessing.
An uncertain read-only request is carried out.

Replies stay natural and concise.

## How it is decided

1. The utterance is normalised (NFC, case-folded) so that a Tamil word matches however
   it was typed or recognised.
2. Tamil script decides it: the reply is Tamil, and the utterance is marked as
   code-switched when it also carries English words.
3. Romanised Tamil is recognised by its markers and by the imperative suffix **-unga**,
   which is not an English ending. The reply is Tamil.
4. French and English are recognised by their own vocabulary. A borrowed technical term
   never changes the language on its own.
5. Nothing recognised: the conversation language, then English.

The HUD labels stay in English. The policy applies to the reply, not to the interface.

## What has been measured

See `docs/evidence/voice-language-report.md` for the measured numbers and the list of
what is **NOT RUN**. The short version: the reply-language decision and the
voice-to-task intent are measured on a 120-utterance text corpus, and the real owner
speech - mixing, mid-conversation changes, barge-in and the live round trip - is
**NOT RUN** because it needs a microphone, an authorised provider and a spending cap.
