# Live provider setup: the options, the cost, and the credential entry

**Date:** 2026-12-05
**Status:** the transports exist and are fixture-tested; **no live request has ever been
made**. The spending cap is **zero**, and the pricing below says why that matters.

## 1. What is supported

| Provider id | What it is | Live audio | Streaming | Declared languages | Cost class |
|---|---|---|---|---|---|
| **gemini_live** | Gemini Live (Google), the **primary** provider | yes | in and out | en, fr, ta | medium |
| openai | OpenAI realtime voice | yes | in and out | en, fr | medium |
| minimax | MiniMax realtime voice | yes | in and out | en, fr, ta | low |
| groq | Groq speech and transcription | **no** | in and out | en, fr | low |
| local | Offline fixtures only, no model, no network | yes | in and out | en, fr, ta, tanglish | free |

Gemini Live is the owner's primary cloud voice choice. Its transport default is
`models/gemini-4-live`, the successor listed in [Google's model lifecycle](https://aistudio.google.com/docs/deprecations#live-api-deprecated-models).
The model selection and wire messages are fixture-tested, not verified against a
vendor account. MiniMax and OpenAI remain separately authorised alternatives.

## 2. The cost question, answered from the vendors' own pages

**A key or a subscription does not make a request free. A request is billed.**

| Provider | What a live request costs | Can it be zero-cost? |
|---|---|---|
| **gemini_live** | Paid tier: $3.00 per 1M audio input tokens (about $0.0045 per minute) and $12.00 per 1M audio output tokens (about $0.018 per minute). A ten-minute conversation is about $0.23. The vendor publishes a **fifteen minute** connection lifetime for audio only and **two minutes** for audio with video, not ten minutes | **Possibly.** The pricing page lists every Live model as *free of charge* on the Free Tier. Two conditions: the free-tier rate limits for the Live models are **not published**, and on the free tier the content **is used to improve Google's products** (on the paid tier it is not). The paid tier needs a billing account with at least $5 in credits |
| **openai** | gpt-realtime-2.1: $32.00 per 1M audio input tokens and $64.00 per 1M audio output tokens. gpt-live-1.1: $0.05 per minute active, $0.02 per minute standby. Container sessions are billed by the minute with a five-minute minimum | **No.** The free tier is listed as *not supported* for the realtime models |
| **minimax** | Text to speech: $60 per 1M characters (speech-2.8-turbo) or $100 (speech-2.8-hd). Speech recognition: $0.38 per hour | **No.** No free quota is listed; usage is deducted from the account balance after funds are added |
| **groq** | Speech and transcription, priced per hour | **Not established**, so it is treated as billable |
| **local** | Nothing leaves the machine | **Yes.** This is the only zero-cost route today |

Sources: Google, *Gemini Developer API pricing* and *Billing*; OpenAI, *API pricing*;
MiniMax, *Pricing Overview*.

**The consequence, and it is the designed one:** with the spending cap at zero, the
live voice path stays **blocked**. The code refuses a request that would exceed the
cap before anything is sent, so a key on its own never becomes a bill. The one path
that costs nothing is the **local** provider, so local chat and local planning are
where the zero-cost work happens.

A free-tier listing is not proof that this account can only use the free tier.
Do not raise a cap to try a supposedly free call. The service refuses remote
sessions with a missing, zero, non-finite or over-cap estimate before connection.
The startup **does** wire the live transports now - see section 5 - and none of
these fixture checks establish a usable live session or account eligibility.

## 3. The configuration, and where it is shown

The HUD has **Settings -> Providers, credentials and spending**. For every provider it
shows, and never a secret:

- whether a credential is **present** or **missing**;
- whether the **owner has enabled** it;
- whether a **transport is wired**, so that nothing can be sent;
- the **spending cap** and what has been **spent**;
- whether a request on that path **can incur charges**;
- **why it is blocked**, in words.

Three things stand between a credential and a paid request, and all three are
visible there: the credential, the owner's switch, and the spending cap. **A
credential alone cannot send anything**, because the transport is not wired and the
cap is zero.

## 4. Entering the credential locally

Never in chat, never in a command argument, never in source, never in a URL, never
in a log.

From the HUD: open **Settings -> Providers**, type the credential into the masked
field and press **Save the credential**. The value is posted to the loopback API,
stored locally and never answered back; the response only says *present*. Verify
effective owner-only access to the data folder before storing a real key on Windows.

From the command line, with the input hidden:

    jarvis credential set gemini_live
    jarvis credential status
    jarvis credential clear gemini_live

The doctor command reports the same thing: which providers hold a credential, without
revealing one.

## 5. What is wired, and what is proved

The startup wires **two** live transports: the Gemini Live transport and the
OpenAI realtime transport. Both are built with the shared credential store, and
both recheck the three gates **at dispatch**, including a direct adapter call
that never went through `VoiceService.open_session`: the credential must be
present, the owner must have enabled the provider, and the spending cap must be
above zero.

The websocket client is told **never to use a proxy**. A proxy inherited from the
owner's environment would see the credential and the whole session, so the
client is called with the proxy switched off.

**The live path is now exercised end to end over a real socket.** The fixture is
a real websocket server on the loopback interface that speaks the vendors'
documented wire shapes, and the client is the real client, so the whole path
runs: the setup message goes out with the documented shape, an audio frame goes
in, the transcription comes back, and the budget is checked before the socket is
opened. `tests/integration/test_voice_live_wiring.py` proves it for both
providers, and proves that a missing credential, a missing authorisation flag
and an insecure endpoint each refuse before a socket is opened.

**A loopback session is never reported as a live vendor session.** The transport
counts a live session only when the endpoint is the provider's own, so a local
protocol fixture proves the wire and never the provider: the state stays
`transport_ready` and `live_tested` stays false. That is the honest state, and
only a real vendor handshake can change it.

What is still missing is the owner's side of it: the credential, the switch, a
non-zero cap, and one real vendor session on the owner's machine.

## 6. What happens after the credential is present

Nothing, until three more things are true: the **owner has enabled** the provider, a
**transport is wired** for it, and the **spending cap** allows the request. When all
three hold, the work that follows is:

1. one real round trip, with the request id, the model, the usage and the cost;
2. the four-language evaluation: 10 intents x 3 paraphrases x 4 languages, with
   recognition, language detection, intent correctness, plan validity and task
   success measured separately;
3. budget exhaustion, cancellation and reconnection tests;
4. the first-audible-response and barge-in latencies on the owner's hardware.

The capability report says live_tested only after a real vendor handshake, and the
audit log and the HUD must never contain the credential.

### Windows audio device selection

The optional SoundDevice backend passes the explicitly selected PortAudio index to
both capture and playback. It refuses selections of the wrong direction or marked
unavailable instead of opening the Windows default. PortAudio indices are inventory
positions, not stable hardware IDs; do not assume an old index identifies the same
headset after unplugging/reordering. Verify the input and output selection again before
restarting physical capture. Fixture tests do not prove headset or microphone behavior.

Design reference: the owner-supplied ADA v2 archive (MIT; Nazir Louis), specifically
the explicit device arguments in its audio loop. M-CORE's implementation and tests
are independent; no ADA code, tool access, credential handling, or default-device
fallback was imported. The supplied Mark LVII archive was not imported.

### Speaker echo and interruption: local duplex fixture

The voice service can attach a local duplex guard to an explicitly opened capture
gate. This does not start capture, launch an audio loop, or enable any provider.
With playback active, wake detection is inhibited. A playback submission must also
notify the guard, which clears prior wake samples and keeps wake inhibited for a
short tail. For automatic interruption, the loop must supply a qualified
time-aligned mono playback reference in the capture format and a sink-abort
callback; synthetic tests exercise a scaled copy of output and independent
overlapping speech. No aligned reference means no automatic interruption;
separate manual stop controls must remain available. This is not hardware acoustic
echo cancellation, speech identity verification, or proof of a real room result.

Normal CMD/HUD startup does not wire the duplex loop. Before enabling it, qualify
audio alignment and abort timing on Windows at least on headset and open speakers:
own reply containing the wake phrase, quiet and loud user speech over a reply,
headset disconnect/reselection, mute and manual stop. Record self-wakes, missed
interruptions, and stop latency; do not infer them from the synthetic tests.
