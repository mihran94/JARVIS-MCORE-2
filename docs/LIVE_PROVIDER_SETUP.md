# Live provider setup: the options, the cost cap and the credential entry

**Date:** 2026-12-05
**Status:** the transports exist and are fixture-tested; **no live request has ever been
made**. Nothing here runs until you authorise exactly one provider and a monthly cap.

## 1. What is supported

The adapters and their transports are in src/jarvis/voice/. Every remote one refuses to
open a session unless a credential **and** the explicit authorisation flag are both
present, so the default wiring opens no socket.

| Provider id | What it is | Live audio | Streaming | Declared languages | Cost class | Latency class |
|---|---|---|---|---|---|---|
| gemini_live | Gemini Live (Google), model models/gemini-2.0-flash-live-001 | yes | in and out | en, fr, ta | medium | realtime |
| openai | OpenAI realtime voice, model gpt-realtime | yes | in and out | en, fr | medium | realtime |
| minimax | MiniMax realtime voice, model speech-2.8-turbo | yes | in and out | en, fr, ta | low | realtime |
| groq | Groq speech and transcription, model whisper-large-v3-turbo | **no** | in and out | en, fr | low | fast |
| local | Offline fixtures only, no model, no network | yes | in and out | en, fr, ta, tanglish | free | standard |

**Read the table against the acceptance languages.** The four-language voice acceptance
is Tamil, Tanglish, English and French. Only **gemini_live** and **minimax** declare
Tamil at all, and **no live provider declares Tanglish** - the local fixture is the only
one that does. Choose accordingly, and expect the Tanglish part of the acceptance to need
a language-detection decision rather than a provider capability.

**Groq cannot carry the voice acceptance**: it has no live audio, so it is a speech and
transcription backend, not a conversational one.

## 2. What each option needs from you

| Provider | Credential | Where you create it | Entitlement to check |
|---|---|---|---|
| gemini_live | an API key | Google AI Studio or Google Cloud, your own project | the Live API must be available to the account and the region, and the model must be enabled for the project |
| openai | an API key | the OpenAI platform, your own organisation | the realtime model must be available to the account; a ChatGPT subscription is not API access |
| minimax | an API key | the MiniMax console, your own account | the realtime speech model must be enabled, and the account must have credit |
| groq | an API key | the Groq console | the transcription model must be available |

A subscription is not an API key. Never assume one implies the other.

## 3. The monthly spending cap

The cap is yours to set and yours to enforce first: set it **in the provider's own
console** before any key is used, so a mistake here cannot become a bill. The project's
own cost guard refuses a call that would exceed its configured limit, but it is the
second line, not the first.

Decide and write down:

1. the provider and the model,
2. the monthly cap in the provider's currency,
3. what happens at the cap: the project must fail closed and say so, never silently
   switch provider.

## 4. Entering the credential locally

The credential never goes into chat, source, a URL, a log or a command line. The CLI
reads it with echo disabled and writes it to an owner-private file, mode 600, inside the
data root:

    jarvis credential set gemini_live

It asks for the value with the input hidden, stores it, and prints a confirmation that
does **not** contain the value. To see what is configured, without any value:

    jarvis credential status

To forget one:

    jarvis credential clear gemini_live

An environment variable also works for a single run (GEMINI_API_KEY, OPENAI_API_KEY,
MINIMAX_API_KEY, GROQ_API_KEY) and the status command reports both sources. The file is
the better choice because it survives a restart and does not land in a shell history.

## 5. What happens after the credential is present

Nothing, until you authorise the provider. The authorisation flag is a separate,
explicit switch: a live session needs the credential **and** the flag. When you give
both, the work that follows is:

1. one real round trip, with the request id, the model, the usage and the cost recorded;
2. the four-language evaluation: 10 intents x 3 paraphrases x 4 languages, with some
   examples held out, and speech recognition, language detection, intent correctness,
   plan validity and task success measured separately;
3. budget exhaustion, cancellation and reconnection tests;
4. the first-audible-response and barge-in latencies on your hardware.

The capability report says live_tested only after a real vendor handshake, and the
audit log and the HUD must never contain the credential.

## 6. The one thing to decide now

Reply with: **the provider id**, **the model**, and **the monthly cap**. Everything else
in this document is already prepared.
