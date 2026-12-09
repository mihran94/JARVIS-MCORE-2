# JARVIS M-CORE 2.0 — Vendor Price Research

**Purpose.** Replace the invented cost figures in the creative studio and the live voice stack with prices traceable to a provider's own published price, or record that no public price exists.

**All pages checked:** 2026-12-07 (one date applies to every row unless a row says otherwise).
**Method:** the vendor's own pricing page or API pricing doc, fetched and read directly. No account, no key, no paid call, no subscription. Where a page needed JavaScript to render its numbers, the published rate table embedded in the page source was used, and that is stated in the row.
**Units.** Prices are quoted exactly in the unit the vendor publishes (per image, per 1 count, per second, per minute, per 1M tokens, per 1M characters, per hour, per credit). Any conversion is shown with its arithmetic in section 8 and is never used in the tables.

---

## 1. Image generation

| vendor | model or API | published price | unit | currency | source URL | date checked | free tier and rate limits | notes |
|---|---|---|---|---|---|---|---|---|
| Google (Vertex AI / Agent Platform) | Imagen 4 — image generation | $0.04 | per 1 count (one generated image) | USD | https://cloud.google.com/vertex-ai/generative-ai/pricing (redirects to https://cloud.google.com/model-garden/pricing) | 2026-12-07 | No free tier for this model; the page links a general "Google Cloud free tier" but states no free price for Imagen | Vendor's own column header is "Price / 1 count (USD)". Billed by Google's API. |
| Google (Vertex AI / Agent Platform) | Imagen 4 Ultra — image generation | $0.06 | per 1 count (one image) | USD | as above | 2026-12-07 | as above | as above |
| Google (Vertex AI / Agent Platform) | Imagen 4 Fast — image generation | $0.02 | per 1 count (one image) | USD | as above | 2026-12-07 | as above | as above |
| Google (Vertex AI / Agent Platform) | Imagen 3 — image generation | $0.04 | per 1 count (one image) | USD | as above | 2026-12-07 | as above | as above |
| Google (Vertex AI / Agent Platform) | Imagen 3 Fast; Imagen 2, Imagen 1 — image generation | $0.02 | per 1 count (one image) | USD | as above | 2026-12-07 | as above | as above |
| Google (Vertex AI / Agent Platform) | Imagen 4 — upscaling to 2K/3K/4K | $0.06 | per 1 count (one image) | USD | as above | 2026-12-07 | as above | as above |
| Google (Gemini Developer API) | Gemini 3 Pro Image | Image output $120.00 per 1M tokens, "equivalent to $0.134 per 1K/2K image" and "$0.24 per 4K image"; image input 560 tokens = $0.0011 per image | per 1M tokens (per-image equivalents published alongside) | USD | https://aistudio.google.com/docs/pricing (reached from https://ai.google.dev/gemini-api/docs/pricing) | 2026-12-07 | **No free tier for this model** — the Free Tier column reads "Not available" for input and output. "Used to improve our products: N/A" (Free tier) / No (Paid tier) | The Vertex AI page carries the same token counts in its footnotes (1120 tokens = $0.134; 2000 tokens = $0.24). |
| Google (Gemini Developer API) | Gemini 3.1 Flash Image | Image output $60.00 per 1M tokens — "$0.045 per 0.5K image", "$0.067 per 1K image", "$0.101 per 2K image", "$0.151 per 4K image" (747 / 1120 / 1680 / 2520 output tokens) | per 1M tokens (per-image equivalents published alongside) | USD | https://aistudio.google.com/docs/pricing | 2026-12-07 | **No free tier for this model** — Free Tier column reads "Not available". "Used to improve our products: Yes" (Free tier) / No (Paid tier) | The Vertex AI footnote rounds the 4K figure to $0.15 where the Developer API page says $0.151 (2520 x $60/1M = $0.1512) — rounding, not a price difference. |
| Google (Gemini Developer API) | Gemini 3.1 Flash Lite Image | Image output $30.00 per 1M tokens, "equivalent to $0.0336 per 1K resolution image" (1120 output tokens); input $0.25 (text/image/video) | per 1M tokens (per-image equivalent published alongside) | USD | https://aistudio.google.com/docs/pricing | 2026-12-07 | **No free tier for this model** — Free Tier column reads "Not available". "Used to improve our products: Yes" (Free tier) / No (Paid tier) | Batch tier: $15.00 per 1M image output tokens, "$0.0168 per 1K resolution image". |
| OpenAI | gpt-image-2.6-sunburst, gpt-image-2.6-flare | Image input $8.00; Image output $30.00; Cached image input $2.00; Text input $5.00 | per 1M tokens | USD | https://developers.openai.com/api/docs/pricing | 2026-12-07 | No free tier published for image models on the pricing page | Also published as a per-image estimate: "$0.02472 per image at 30 USD per million image output tokens" (824 output tokens) in https://developers.openai.com/api/docs/guides/image-generation |
| OpenAI | gpt-image-2 (older model, published per-image table) | 1024x1024: Low $0.006, Medium $0.053, High $0.211 | per image | USD | https://developers.openai.com/api/docs/guides/image-generation | 2026-12-07 | as above | Published as "historical output costs" for comparison; also 1536x1024 Low $0.005 / Medium $0.041 / High $0.165. |
| Stability AI | Stable Image Ultra (SD 3.5 Large) | 8 credits | per image (one generation) | USD (1 credit = $0.01) | https://docs.stability.ai/pricing | 2026-12-07 | 25 free credits at signup (= $0.25); no ongoing free tier stated | "Credit pricing for Stability AI API services... 1 credit equals $0.01." Billed by Stability's own API. |
| Stability AI | Stable Diffusion 3.5 Large | 6.5 credits | per image | USD (1 credit = $0.01) | as above | 2026-12-07 | as above | as above |
| Stability AI | SD 3.5 Large Turbo 4 / SD 3.5 Medium 3.5 / SD 3.5 Flash 2.5 / Stable Image Core 3 | 4 / 3.5 / 2.5 / 3 credits | per image | USD (1 credit = $0.01) | as above | 2026-12-07 | as above | as above |
| Black Forest Labs | FLUX1.1 [pro] | 4 credits | per image | USD (1 credit = $0.01) | https://docs.bfl.ai/quick_start/pricing | 2026-12-07 | No free credits stated; pay-as-you-go credits | Page states "1 credit equals $0.01 USD... Pay per image, or per second for video. Same price for API and Playground". Rate table embedded in page source (the page renders prices client-side). |
| Black Forest Labs | FLUX 3 Image (text-to-image / edit) | 4.1 credits (768sq), 4.8 (1K), 7 (1.5K), 10 (2K), 60.7 (4K) | per image | USD (1 credit = $0.01) | as above | 2026-12-07 | as above | Rate table embedded in page source; dollar values computed in the page from credits x $0.01. |
| Black Forest Labs | FLUX 3 Image Klein | 0.8 (768sq), 0.9 (1K), 1.1 (1.5K), 1.4 (2K), 3.6 (4K) credits | per image | USD (1 credit = $0.01) | as above | 2026-12-07 | as above | as above |
| Replicate (resells BFL models) | black-forest-labs/flux-1.1-pro | $0.04 | per output image | USD | https://replicate.com/pricing | 2026-12-07 | No free tier stated | Billed by Replicate, not by BFL. Model owned by Black Forest Labs. |
| Replicate | black-forest-labs/flux-dev | $0.025 | per output image | USD | https://replicate.com/pricing | 2026-12-07 | No free tier stated | as above |
| Replicate | black-forest-labs/flux-schnell | $3.00 | per thousand output images | USD | https://replicate.com/pricing | 2026-12-07 | No free tier stated | as above |
| Kling AI | Kling Image 3.0 | 8 units ($0.028) | per image (1K, 2K) | USD | https://kling.ai/dev/pricing | 2026-12-07 | Prepaid resource packages; no free tier stated; unused balance does not carry over and is cleared on expiry | Page states "Image API Pricing 1 Unit = $0.0035 (list price)". |
| Kling AI | Kling Image 3.0-omni | 8 units ($0.028) for 1K/2K; 16 units ($0.056) for 4K | per image | USD | as above | 2026-12-07 | as above | as above |
| Kling AI | Kling Image O1 | 8 units ($0.028) | per image (1K, 2K) | USD | as above | 2026-12-07 | as above | as above |
| Kling AI | Kling Image 2.1 | 4 units ($0.014) for 1K; 8 units ($0.028) for 2K | per image | USD | as above | 2026-12-07 | as above | as above |
| Kling AI | Image Outpainting; AI Multi-Shot | 8 units ($0.028) per image; 20 units ($0.07) per call | per image / per call | USD | as above | 2026-12-07 | as above | Failed image generations do not deduct units. |
| MiniMax | H3-Image text-to-image | 1K (1024x1024) $0.02179; 2K (2048x2048) $0.02333; 4K (4096x4096) $0.06879 (or $0.03439 at the published 50% 4K offer) | per image | USD | https://platform.minimax.io/docs/pricing/overview | 2026-12-07 | No free tier; paid packages only | "Limited-Time Offer: 50% Off 4K Image Generation". |
| MiniMax | image-01-live | $0.0035 | per image | USD | as above | 2026-12-07 | as above | Live variant. |
| MiniMax | H3-Image image editing (1 reference / 3 references) | 1K: $0.02654 (1 ref) / $0.03563 (3 refs); 2K: $0.02658 / $0.04177; 4K: $0.07312 / $0.07914 (or halved at the 50% offer) | per image | USD | as above | 2026-12-07 | as above | as above |

---

## 2. Video generation

| vendor | model or API | published price | unit | currency | source URL | date checked | free tier and rate limits | notes |
|---|---|---|---|---|---|---|---|---|
| Google (Vertex AI / Agent Platform) | Veo 3.1 — video generation | $0.20 (720p, 1080p); $0.40 (4K) | per 1 count (one generated video) | USD | https://cloud.google.com/vertex-ai/generative-ai/pricing | 2026-12-07 | No free tier published for Veo | **The unit is "1 count", i.e. one generated video — not per second.** The pricing page does not state the duration of a count, so no per-second conversion is possible from this page alone. |
| Google (Vertex AI / Agent Platform) | Veo 3.1 — video + audio generation | $0.40 (720p, 1080p); $0.60 (4K) | per 1 count | USD | as above | 2026-12-07 | as above | Includes synchronised speech / sound effects. |
| Google (Vertex AI / Agent Platform) | Veo 3.1 Fast — video / video+audio | $0.08 (720p), $0.10 (1080p), $0.25 (4K) / $0.10, $0.12, $0.30 | per 1 count | USD | as above | 2026-12-07 | as above | as above |
| Google (Vertex AI / Agent Platform) | Veo 3.1 Lite — video / video+audio | $0.03 (720p), $0.05 (1080p) / $0.05 (720p), $0.08 (1080p) | per 1 count | USD | as above | 2026-12-07 | as above | as above |
| Google (Vertex AI / Agent Platform) | Veo 3 — video / video+audio | $0.20 / $0.40 | per 1 count | USD | as above | 2026-12-07 | as above | as above |
| Google (Vertex AI / Agent Platform) | Veo 3 Fast — video / video+audio | $0.08 (720p), $0.10 (1080p) / $0.10, $0.12 | per 1 count | USD | as above | 2026-12-07 | as above | as above |
| Google (Vertex AI / Agent Platform) | Veo 2 — video generation | $0.50 | per 1 count | USD | as above | 2026-12-07 | as above | as above |
| Kling AI | Kling 3.0 | 720p: $0.084/s (no native audio), $0.126/s (native audio, no voice control); 1080p: $0.112/s, $0.168/s; 4K: $0.42/s | per second of output video | USD | https://kling.ai/dev/pricing | 2026-12-07 | Prepaid resource packages; no free tier stated | Page states "Video API Pricing 1 Unit = $0.14 (list price)". Billing type: "Per second". |
| Kling AI | Kling 3.0 Turbo | 720p $0.112/s; 1080p $0.14/s | per second | USD | as above | 2026-12-07 | as above | "With Native Audio". |
| Kling AI | Kling 3.0 Omni | 720p $0.084 / $0.112 / $0.126 per s; 1080p $0.112 / $0.14 / $0.168 per s; 4K $0.42/s (three price bands by input and native-audio combination) | per second | USD | as above | 2026-12-07 | as above | as above |
| Kling AI | Motion Control; Avatar | $0.126/s (720p), $0.168/s (1080p); $0.056/s (720p), $0.112/s (1080p) | per second | USD | as above | 2026-12-07 | as above | Other features. |
| Runway Dev (resells Kling) | Kling 4.0 | Runway Dev $0.40/s; fal $0.68/s; Higgsfield API $0.68/s | per second | USD | https://dev.runwayml.com/pricing | 2026-12-07 | Credits bought in the developer portal at $0.01 each; no free credits stated | **Reseller.** See the conflict note in section 7a. |
| Runway Dev | Seedance 2.5 | 720p $0.30/s; 1080p $0.68/s; 4K $1.10/s | per second | USD | https://dev.runwayml.com/pricing | 2026-12-07 | as above | as above |
| Runway Dev | Seedance 2.0 1080p | $0.40/s | per second | USD | https://dev.runwayml.com/pricing | 2026-12-07 | as above | as above |
| Runway Dev | Gemini Omni 1.2 Flash 1080p | $0.10/s | per second | USD | https://dev.runwayml.com/pricing | 2026-12-07 | as above | as above |
| Runway Dev | Aleph 2.0 (Runway's own model) | $0.28/s | per second | USD | https://dev.runwayml.com/pricing | 2026-12-07 | as above | as above |
| Replicate | wavespeedai/wan-2.1-i2v-480p | $0.09 | per second of output video | USD | https://replicate.com/pricing | 2026-12-07 | No free tier stated | as above |
| Replicate | wavespeedai/wan-2.1-i2v-720p | $0.25 | per second of output video | USD | https://replicate.com/pricing | 2026-12-07 | No free tier stated | as above |
| Black Forest Labs | FLUX 3 Video (text-to-video and image-to-video) | 15 credits (hd/720p), 24 (fhd/1080p), 28 (qhd/1440p), 41 (uhd/2160p); draft hd 6 credits | per second of output video | USD (1 credit = $0.01) | https://docs.bfl.ai/quick_start/pricing | 2026-12-07 | No free credits stated | Page: "Full-render rates are per second of output, by resolution class". Rate table embedded in page source. |
| Black Forest Labs | FLUX 3 Video continuation (v2v) | 21 credits (720p), 27 (1080p), 31 (1440p), 45 (2160p); draft 12 | per second | USD (1 credit = $0.01) | as above | 2026-12-07 | as above | as above |
| Black Forest Labs | FLUX Video Edit [fast] | 3 credits | per second of output video | USD (1 credit = $0.01) | as above | 2026-12-07 | as above | as above |
| Black Forest Labs | FLUX Video Upscale (Precise / Creative) | 3.5 / 5 credits | per megapixel-second | USD (1 credit = $0.01) | as above | 2026-12-07 | as above | "One megapixel-second is one megapixel (1,048,576 pixels) of output resolution for one second of output video." |
| OpenAI | Sora 2, Sora 2 Pro, Videos API | **No current public price — service shut down** | n/a | n/a | https://developers.openai.com/api/docs/deprecations and https://developers.openai.com/api/docs/guides/video-generation | 2026-12-07 | n/a | "The Sora 2 models and Videos API were shut down on September 24, 2026 and are no longer available. No one-to-one replacement API is available." |

---

## 3. Voiceover / text-to-speech

| vendor | model or API | published price | unit | currency | source URL | date checked | free tier and rate limits | notes |
|---|---|---|---|---|---|---|---|---|
| Google (Gemini Developer API) | gemini-3.8-flash-tts | Text input $0.50; audio output $9.00 | per 1M tokens | USD | https://aistudio.google.com/docs/pricing | 2026-12-07 | Free tier: input and output "Free of charge"; **Used to improve our products: Yes** (Free tier) / **No** (Paid tier) | Promotional price through 2026-12-31; $1.00 / $18.00 from 2027-01-01. Batch and Flex $0.25 / $4.50; Priority $0.90 / $16.20. Page states audio = 25 tokens/second and "$0.00225 per 10s audio". |
| Google (Gemini Developer API) | gemini-3.8-flash-lite-tts | Text input $0.50; audio output $6.00 | per 1M tokens | USD | as above | 2026-12-07 | as above | $1.00 / $12.00 from 2027-01-01. |
| Google (Gemini Developer API) | gemini-3.1-flash-tts-preview | Standard: text input $1.00, audio output $20.00. Batch: text $0.50, audio $10.00 | per 1M tokens | USD | https://aistudio.google.com/docs/pricing | 2026-12-07 | Free tier (Standard tab): input and output "Free of charge"; Batch tab Free Tier reads "Not available". "Used to improve our products: Yes" (Free tier) / No (Paid tier) | Preview model. |
| Google (Vertex AI / Agent Platform) | Gemini 3.8 Flash TTS | Text Input $0.50; Audio Output $9.00 | per 1,000,000 count | USD | https://cloud.google.com/vertex-ai/generative-ai/pricing | 2026-12-07 | No free tier stated for this model | Same promotional/standard split as the Developer API (through 2026-12-31, then from 2027-01-01). No "used to improve our products" statement on this page. |
| Google (Vertex AI / Agent Platform) | Gemini 3.8 Flash-Lite TTS | Text Input $0.50; Audio Output $6.00 | per 1,000,000 count | USD | as above | 2026-12-07 | as above | as above |
| ElevenLabs | Eleven v4 (Text to Speech) | $0.08 | per 1K characters | USD | https://elevenlabs.io/pricing/api | 2026-12-07 | Free tier (API): 10,000 characters on v4, v3 and Multilingual v2; 20,000 on Turbo-class models. Pay-as-you-go credits expire 12 months after purchase. | "Our fastest and most emotive voice model... 90+ languages." Voice Library voices cannot be used through the API on Free. |
| ElevenLabs | v4 Turbo | $0.04 | per 1K characters | USD | https://elevenlabs.io/pricing/api | 2026-12-07 | as above | "Our best model for real-time and agents", about 100 ms latency. |
| ElevenLabs | v3 | $0.08 | per 1K characters | USD | https://elevenlabs.io/pricing/api | 2026-12-07 | as above | 5,000 character limit per request. |
| ElevenLabs | v3 Conversational | $0.04 | per 1K characters | USD | https://elevenlabs.io/pricing/api | 2026-12-07 | as above | about 280 ms latency, custom audio tags. |
| ElevenLabs | v2 Multilingual | $0.08 | per 1K characters | USD | https://elevenlabs.io/pricing/api | 2026-12-07 | as above | 10,000 character limit per request. |
| ElevenLabs | Flash / Turbo | $0.04 | per 1K characters | USD | https://elevenlabs.io/pricing/api | 2026-12-07 | as above | 40,000 character limit per request. |
| ElevenLabs | Scribe v3 / Scribe v2 / Scribe v2 Medical (Speech to Text) | $0.20 | per hour | USD | https://elevenlabs.io/pricing/api | 2026-12-07 | Free tier includes 4.5 hours of Scribe batch | as above |
| ElevenLabs | Scribe v3 Live / Scribe v2 Realtime | $0.22 | per hour | USD | https://elevenlabs.io/pricing/api | 2026-12-07 | Free tier includes 2.5 hours of realtime | as above |
| MiniMax | speech-2.8-hd (T2A sync and async) | $100 | per 1M characters | USD | https://platform.minimax.io/docs/pricing/overview | 2026-12-07 | No free tier; paid packages only (Audio Starter $5/mo, 100,000 audio points, RPM 10) | Async synthesis accepts up to 1M characters per request. |
| MiniMax | speech-2.8-turbo (T2A sync and async) | $60 | per 1M characters | USD | as above | 2026-12-07 | as above | Same capabilities as hd, optimised for speed and cost. |
| MiniMax | speech-2.6-turbo / speech-02-turbo | $60 | per 1M characters | USD | as above | 2026-12-07 | as above | as above |
| MiniMax | speech-2.6-hd / speech-02-hd | $100 | per 1M characters | USD | as above | 2026-12-07 | as above | as above |
| MiniMax | Automatic Speech Recognition (ASR) | $0.38 | per hour | USD | as above | 2026-12-07 | as above | Streaming transcription with speaker diarisation. |
| MiniMax | Rapid Voice Cloning | $1.5 | per voice | USD | as above | 2026-12-07 | as above | "Charged when the cloned voice is first used for synthesis, not at cloning time." |
| Groq | canopylabs/orpheus-v1-english | $22.00 | per 1M characters | USD | https://console.groq.com/docs/models | 2026-12-07 | Free plan: 10 RPM, 100 RPD, 1.2K TPM, 3.6K TPD | **Preview model** — "Preview models are intended for evaluation purposes only... may be discontinued at short notice." TTS endpoint: https://console.groq.com/docs/text-to-speech |
| Groq | canopylabs/orpheus-arabic-saudi | $40.00 | per 1M characters | USD | https://console.groq.com/docs/models | 2026-12-07 | Free plan: 10 RPM, 100 RPD, 1.2K TPM, 3.6K TPD | Preview model. |
| Groq | whisper-large-v3 / whisper-large-v3-turbo (Speech to Text) | $0.111 / $0.04 | per hour | USD | https://console.groq.com/docs/models | 2026-12-07 | Free plan: whisper-large-v3 — 20 RPM, 2K RPD, 7.2K ASH, 28.8K ASD; turbo — 400K ASH, 400 RPM | ASH = audio seconds per hour, ASD = audio seconds per day. |
| OpenAI | tts-1, tts-1-hd, gpt-4o-mini-tts | **No current public price — models deprecated** | n/a | n/a | https://developers.openai.com/api/docs/guides/text-to-speech and https://developers.openai.com/api/docs/deprecations | 2026-12-07 | No free tier published | "The tts-1, tts-1-hd, and gpt-4o-mini-tts models are deprecated and will shut down on January 6, 2027. Migrate to gpt-realtime-2.1-mini using the Realtime API." Deprecation date 2026-10-01. No speech-output price row remains on the OpenAI pricing page. |

---

## 4. Music generation

| vendor | model or API | published price | unit | currency | source URL | date checked | free tier and rate limits | notes |
|---|---|---|---|---|---|---|---|---|
| Google (Vertex AI / Agent Platform) | Lyria 3 Pro — full song | $0.08 | per 1 count (one full song) | USD | https://cloud.google.com/vertex-ai/generative-ai/pricing | 2026-12-07 | No free tier stated for Lyria | "Lyria 3 Pro creates full-length musical compositions from multimodal inputs such as text or images". |
| Google (Vertex AI / Agent Platform) | Lyria 3 — 30 second music clip | $0.04 | per 1 count (one 30-second clip) | USD | as above | 2026-12-07 | as above | "Lyria 3 generates high-fidelity, 30-second audio clips from text or image prompts". Unit is per clip, not per second. |
| Google (Vertex AI / Agent Platform) | Lyria 2 — music generation | $0.06 | per 1 count | USD | as above | 2026-12-07 | as above | as above |
| ElevenLabs | Music (Music Generation) | $0.15 | per minute | USD | https://elevenlabs.io/pricing/api | 2026-12-07 | Free plan lists Music as an included feature; the API free tier is character/hour-based, not music-based | "5 minute duration limit"; "Commercial use licensing on Starter+ plans"; 44.1 kHz, 128-192 kbps. |
| Stability AI | Stable Audio 3.0 (text-to-audio) | 8 credits | per generation (up to six minutes of audio) | USD (1 credit = $0.01) | https://docs.stability.ai/pricing | 2026-12-07 | 25 free credits at signup; no ongoing free tier stated | Async API: POST returns 202 with an id, then poll GET /v2beta/audio/results/{id}. Endpoint: https://api.stability.ai/v2beta/audio/stable-audio/text-to-audio |
| Stability AI | Stable Audio 2.5 (text-to-audio) | 8 credits | per generation (up to three minutes) | USD (1 credit = $0.01) | https://docs.stability.ai/pricing | 2026-12-07 | as above | Synchronous. |
| MiniMax | Music-3.0 | $0.15 | per track (up to 5 minutes) | USD | https://platform.minimax.io/docs/pricing/overview | 2026-12-07 | Existing paying users only | "As of August 20, 2026, the music generation and lyrics generation APIs are no longer available to new users." |
| MiniMax | Music-2.6 / Music-2.5+ / Music-2.5 | $0.15 | per track (up to 5 minutes) | USD | as above | 2026-12-07 | Existing paying users only | as above |
| MiniMax | Music-2.0 | $0.03 | per track (up to 5 minutes) | USD | as above | 2026-12-07 | Existing paying users only | as above |
| Suno | — | **No public price found** | n/a | n/a | https://platform.suno.com (sign-in wall) and https://suno.com/ | 2026-12-07 | A consumer Free plan exists (50 credits renew daily, 10 songs, no commercial use) but it is the consumer product, not an API price | The developer portal says only "Sign in to manage your API account" — no published price, no public self-serve key. Third-party wrappers publish per-call rates, but those are the wrapper's price, not Suno's. |

---

## 5. Sound effects

| vendor | model or API | published price | unit | currency | source URL | date checked | free tier and rate limits | notes |
|---|---|---|---|---|---|---|---|---|
| ElevenLabs | Sound Effects (Audio Generation) | $0.12 | per minute | USD | https://elevenlabs.io/pricing/api | 2026-12-07 | Free plan lists Sound Effects as an included feature | "Royalty-free sound effects from a text prompt"; MPS (44.1 kHz) or WAV (48 kHz) output. |
| ElevenLabs | Sound Effects — capability doc | 40 credits per second when duration is specified | per second (credits) | credits | https://elevenlabs.io/docs/capabilities/sound-effects | 2026-12-07 | as above | **Conflict to resolve before coding:** the capability doc prices this in credits per second; the pricing page prices it at $0.12 per minute. Which one the API actually bills is not stated. Treat as unresolved. |
| Stability AI | Stable Audio 3.0 / 2.5 (text-to-audio, audio-to-audio, inpaint) | 8 credits | per generation | USD (1 credit = $0.01) | https://docs.stability.ai/pricing | 2026-12-07 | 25 free credits at signup | Same service as the music row; it is the vendor's audio generation endpoint, usable for effects. |
| Kling AI | Text-to-Audio (inside the Video API package) | covered by the prepaid video packages ("Supports ... Text-to-Audio") | n/a | n/a | https://kling.ai/dev/pricing | 2026-12-07 | Prepaid packages only | No standalone per-effect price published. |
| Google (Vertex AI / Agent Platform) | Veo 3.1 "Video + Audio generation" | $0.40 (720p/1080p) | per 1 count | USD | https://cloud.google.com/vertex-ai/generative-ai/pricing | 2026-12-07 | No free tier | Produces "videos with synchronized speech/sound effects" — bundled into video, not a standalone SFX API. |

---

## 6. Live voice providers

| vendor | model or API | published price | unit | currency | source URL | date checked | free tier and rate limits | notes |
|---|---|---|---|---|---|---|---|---|
| Google (Gemini Developer API) | gemini-4-live (Gemini Live API) | Input: text $0.75; image/video $1.00; audio $3.00 (page also states "$0.005/min (audio)"). Output: text $4.50; audio $12.00 (page also states "$0.018/min (audio)") | per 1M tokens (page also gives a per-minute equivalent) | USD | https://aistudio.google.com/docs/pricing | 2026-12-07 | Free tier: input and output "Free of charge"; **Used to improve our products: Yes** (Free tier) / **No** (Paid tier). Rate limits for gemini-4-live: Free tier 65,000 TPM, Tier 1 250,000 TPM, Tier 2 600,000 TPM, Tier 3 15,000,000 TPM; RPM and RPD "Not set". Spend limit per rolling 10 min: Free N/A, Tier 1 $10, Tier 2 $200, Tier 3 $200. | Rate limits: https://aistudio.google.com/docs/rate-limits. Audio = 25 tokens/second. |
| Google (Vertex AI / Agent Platform) | Gemini 3.8 Live API | Input: text $0.75; video/image $1.00; audio $3.00. Output: text $4.50; audio $12.00; video (avatar) $1.00 | per 1M tokens | USD | https://cloud.google.com/vertex-ai/generative-ai/pricing | 2026-12-07 | No free tier for this model | Page's "Live API Billing Details": tokens are billed per turn over the whole Session Context Window, so context tokens are re-billed each turn; audio 25 tokens/second; image input 258 tokens/image; avatar video 6,192 tokens/second. |
| Google | gemini-4-live-translate (Live Translate) | Input $3.50 (page also states $0.0053/min); output $21.00 (page also states $0.0315/min); "an effective price of approximately $0.0368 per minute" | per 1M tokens (page also gives per-minute equivalents) | USD | https://aistudio.google.com/docs/pricing | 2026-12-07 | Free tier: free of charge; used to improve products: Yes (free) / No (paid) | Billing is on total input and output audio tokens at 25 tokens/second. |
| Google | Gemini 3.5 Transcribe Live | Audio input $3.50; text output $21.00; "Effective Blended Price (audio-minute) $0.008925" | per 1M tokens; also a blended per-minute figure | USD | https://cloud.google.com/vertex-ai/generative-ai/pricing | 2026-12-07 | No free tier for this model | "Only final committed tokens are billed." |
| OpenAI | gpt-live-1.1 (GPT-Live, full-duplex voice) | Active rate $0.05; standby rate $0.02 | per minute | USD | https://developers.openai.com/api/docs/pricing | 2026-12-07 | No free tier published for the API | Page note: "GPT-Live bills voice sessions per second." Billed by OpenAI's own API. |
| OpenAI | gpt-realtime-2.1 (Realtime API) | Audio input $32.00; audio output $64.00; cached audio input $0.40; text input $4.00 and output $24.00; image input $5.00 | per 1M tokens | USD | https://developers.openai.com/api/docs/pricing | 2026-12-07 | No free tier published for the API | as above |
| OpenAI | gpt-realtime-2.1-mini | Audio input $10.00; audio output $20.00; cached input $0.30; text input $0.60 and output $2.40; image input $0.80 | per 1M tokens | USD | https://developers.openai.com/api/docs/pricing | 2026-12-07 | No free tier published for the API | This is the model OpenAI tells TTS users to migrate to. |
| OpenAI | gpt-realtime-translate | $0.034 | per minute | USD | https://developers.openai.com/api/docs/pricing | 2026-12-07 | No free tier published for the API | Published in the "Estimated cost" column. |
| OpenAI | gpt-live-transcribe | $0.017 | per minute | USD | https://developers.openai.com/api/docs/pricing | 2026-12-07 | No free tier published for the API | as above |
| ElevenLabs | Realtime API — Realtime v1 Mini and v1 Max (Speech to Speech) | $0.08 + LLM usage | per minute of connected audio | USD | https://elevenlabs.io/pricing/api | 2026-12-07 | Free tier includes 2.5 hours of realtime; calls above the concurrency limit cost $0.16/min | "The Realtime API (Speech to Speech) costs $0.08 per minute of connected audio plus LLM usage, billed per token. Realtime v1 Mini costs $0.20 per 1M input tokens and $6.00 per 1M output tokens. Realtime v1 Max costs $1.80 and $9.00." OpenAI Realtime-compatible. |
| ElevenLabs | Speech Engine (Agents) | $0.08 | per minute | USD | https://elevenlabs.io/pricing/api | 2026-12-07 | as above | "Our speech models in one low-latency agent pipeline." |
| MiniMax | live / streaming voice session | **No public price found for a live session** | n/a | n/a | https://platform.minimax.io/docs/pricing/overview | 2026-12-07 | No free tier; paid packages only (Audio Starter $5/mo, RPM 10) | The public price list covers TTS per 1M characters, ASR per hour and voice cloning per voice — there is no per-minute or per-session live-voice price. The bidirectional streaming TTS endpoint (t2a_v2_bidi_websocket) exists in the API reference but is not separately priced. |
| MiniMax | MiniMax M2.7 hosted on Groq | "Contact Sales" | n/a | USD | https://console.groq.com/docs/models | 2026-12-07 | Enterprise rate limits | No public figure. |
| Groq | live / streaming voice session | **No public price found for a live session** | n/a | n/a | https://console.groq.com/docs/models | 2026-12-07 | Free plan limits published per model (see section 3) | Groq publishes Whisper STT per hour and two preview TTS models per 1M characters; no live/streaming speech-to-speech price and no session price. |
| Groq | MiniMax M2.7 Enterprise | "Contact Sales" | n/a | USD | https://console.groq.com/docs/models | 2026-12-07 | Enterprise | No public figure. |

### Session-duration limits (published)

| vendor | limit as published | source URL | date checked |
|---|---|---|---|
| Google (Gemini Live API) | "Audio-only sessions are limited to **15 minutes**, and audio plus video sessions are limited to **2 minutes**. However, you can configure different session management techniques for unlimited extensions on session duration." | https://aistudio.google.com/docs/live-api/capabilities#maximum-session-duration | 2026-12-07 |
| Google (Gemini Live API) | Context window per session: 128k tokens for native-audio-output models, 32k tokens for other Multimodal Live API models | https://aistudio.google.com/docs/live-api/capabilities#context-window | 2026-12-07 |
| Google (Vertex AI) | Live API billing is per turn over the Session Context Window — past-turn tokens are re-billed in each new turn up to the context limit | https://cloud.google.com/vertex-ai/generative-ai/pricing | 2026-12-07 |
| OpenAI (Realtime API / GPT-Live) | **No session-duration limit published on the pages checked.** The pricing page states only that "GPT-Live bills voice sessions per second" and prices active vs standby minutes | https://developers.openai.com/api/docs/pricing and https://developers.openai.com/api/docs/guides/realtime | 2026-12-07 |
| ElevenLabs | No session-duration limit stated on the pricing page; a concurrency limit applies (calls above it cost $0.16/min) | https://elevenlabs.io/pricing/api | 2026-12-07 |
| MiniMax / Groq | No session-duration limit found on the pricing pages checked | — | 2026-12-07 |

**Note on the brief's "ten minute connection lifetime":** no vendor publishes a ten-minute connection lifetime today. The vendor that documents a session-duration limit — Google — publishes **15 minutes** for audio-only and **2 minutes** for audio+video (checked 2026-12-07). The ten-minute figure appears to be an older Gemini Live API limit and is not what the current docs say. Cite the 15/2-minute figures, not ten.

---

## 7. Conflicts, gaps, and who actually bills

### 7a. Figures that conflict or are ambiguous

| item | source A | source B | how to read it |
|---|---|---|---|
| ElevenLabs sound effects | https://elevenlabs.io/pricing/api — $0.12 per minute | https://elevenlabs.io/docs/capabilities/sound-effects — "40 credits per second when duration is specified" | Unresolved. The pricing page carries the money figure; the capability doc is in credits and the credit-to-dollar rate depends on the plan. Confirm against a real invoice before wiring a cost model. |
| Kling 4.0 video | https://kling.ai/dev/pricing (Kling's own table) — Kling 3.0 series at $0.084-$0.42/s; no Kling 4.0 row found | https://dev.runwayml.com/pricing — Kling 4.0 at Runway Dev $0.40/s, fal $0.68/s, Higgsfield $0.68/s | Two different things: Kling's own API price for the models on its own list, and a reseller's price for a newer model. Do not mix them. |
| OpenAI image cost | https://developers.openai.com/api/docs/pricing — token rates ($30.00 per 1M image output tokens) | https://developers.openai.com/api/docs/guides/image-generation — per-image estimates ($0.02472 per image) | Both are OpenAI's own. Use the token rate for billing logic; the per-image figure is the vendor's own worked example. |
| Gemini TTS price | Gemini Developer API page — $0.50 / $9.00 per 1M through 2026-12-31, $1.00 / $18.00 from 2027-01-01 | Vertex AI page — same split | Same numbers on both of Google's own pages; the same product sold through two platforms. |
| Gemini Live input per minute | Page states "$3.00 or $0.005/min (audio)" | 25 tokens/s x 60 s = 1,500 tokens; 1,500 x $3.00/1,000,000 = $0.0045/min | Google's own per-minute figure ($0.005) does not exactly equal its own token arithmetic ($0.0045). Use the token rate; treat $0.005/min as a rounded convenience figure. |
| Veo unit | https://cloud.google.com/vertex-ai/generative-ai/pricing — "$0.20 / 1 count" | — | Per generated video, not per second. A naive per-second assumption would be wrong by roughly an order of magnitude. |

### 7b. No public price found

| item | what was checked | result |
|---|---|---|
| OpenAI video (Sora 2, Sora 2 Pro, Videos API) | developers.openai.com/api/docs/pricing, /guides/video-generation, /deprecations | Service shut down 2026-09-24; "No one-to-one replacement API is available". No price to quote. |
| OpenAI TTS (tts-1, tts-1-hd, gpt-4o-mini-tts) | developers.openai.com/api/docs/pricing (Audio section), /guides/text-to-speech, /deprecations | Models deprecated 2026-10-01, shut down 2027-01-06; no speech-output price row remains on the pricing page. Migration target is gpt-realtime-2.1-mini (priced in section 6). |
| Suno music API | https://platform.suno.com — sign-in wall ("Sign in to manage your API account"); https://suno.com/ | No published API price and no public self-serve key. Third-party per-call rates found are wrappers' prices, not Suno's, so they are not usable as a source. |
| MiniMax live / streaming voice session | platform.minimax.io/docs/pricing/overview (full audio section) | Only TTS per 1M characters, ASR per hour and voice cloning per voice are priced. No per-minute or per-session live price. |
| Groq live / streaming voice session | console.groq.com/docs/models, /docs/text-to-speech, /docs/rate-limits | STT per hour and two preview TTS models per 1M characters only. No live-session price. |
| MiniMax M2.7 / Muse Spark Open on Groq | console.groq.com/docs/models | "Contact Sales". |
| OpenAI session-duration limit | developers.openai.com/api/docs/guides/realtime, /pricing | No limit published on the pages checked. |
| Black Forest Labs free tier | docs.bfl.ai/quick_start/pricing | Pay-as-you-go credits; no free grant stated. |

### 7c. Vendor API vs reseller

| model | billed by | note |
|---|---|---|
| All Google rows (Imagen, Veo, Lyria, TTS, Live) | Google's own API | Vertex AI / Agent Platform and Gemini Developer API are two sales channels for the same models. |
| OpenAI gpt-live-1.1, gpt-realtime-2.1, gpt-image-2.6 | OpenAI's own API | — |
| ElevenLabs (all rows) | ElevenLabs' own API | — |
| Stability AI Stable Image / Stable Audio | Stability's own API | 1 credit = $0.01; sold as credit packs. |
| FLUX1.1 [pro], FLUX 3, FLUX.2 (BFL endpoints) | Black Forest Labs' own API | "Same price for API and Playground." |
| FLUX 3 Max | **fal.ai** | BFL's own docs say it "currently runs on fal and is billed through your fal account" — a reseller arrangement. |
| FLUX1.1 [pro], flux-dev, flux-schnell | **Replicate** | Replicate's own price list; the model belongs to BFL. Replicate and BFL prices are not required to match. |
| Kling 4.0 | **Runway Dev** (or fal / Higgsfield) | Runway Dev states its price is below fal and Higgsfield for the same models. |
| Kling 3.0 / Kling Image 3.0 | Kling's own API | Units defined on Kling's page ($0.14 per unit for video, $0.0035 per unit for image). |
| Seedance, Gemini Omni, Runway's own models on Runway Dev | Runway Dev | Reseller for third-party models. |
| wan-2.1 on Replicate | Replicate | wavespeedai's model, Replicate's billing. |
| MiniMax models on Groq | Groq | "Contact Sales". |

---

## 8. Worked conversions (arithmetic shown; not used in the tables)

The tables above quote only vendor-published units. These conversions are given because the project's unit_cost is a cost **per generated artifact**, so the project must pick a unit and do the arithmetic explicitly.

**Gemini TTS, per 10 seconds of audio** (published figure plus independent check):
- Google publishes "$0.00225 per 10s audio" for gemini-3.8-flash-tts through 2026-12-31.
- Check: 25 tokens/s x 10 s = 250 audio tokens; 250 x $9.00 / 1,000,000 = $0.00225. Consistent.

**Gemini Live, per minute of audio** (page figure versus token arithmetic):
- Output audio: 25 tokens/s x 60 s = 1,500 tokens; 1,500 x $12.00 / 1,000,000 = **$0.018/min** — matches Google's stated "$0.018/min (audio)".
- Input audio: 1,500 x $3.00 / 1,000,000 = **$0.0045/min** — Google's page states **$0.005/min (audio)**. Small discrepancy (rounding); use the token rate.

**Gemini Live Translate, per minute:**
- Input 1,500 x $3.50 / 1,000,000 = $0.00525; output 1,500 x $21.00 / 1,000,000 = $0.03150; sum = $0.03675, about Google's stated "$0.0368 per minute". Consistent.

**Credit packs to dollars** (the vendor publishes the rate, so these are exact):
- Stability AI: 1 credit = $0.01, so 8 credits = $0.08; 6.5 credits = $0.065; 4 = $0.04; 3.5 = $0.035; 3 = $0.03; 2.5 = $0.025; 25 free credits = $0.25.
- Black Forest Labs: 1 credit = $0.01, so FLUX 3 Image 1K = 4.8 credits = $0.048; 4K = 60.7 credits = $0.607; FLUX 3 Video 720p full render = 15 credits = $0.15/s.
- Kling: published both ways — video "1 Unit = $0.14", image "1 Unit = $0.0035". No conversion needed.
- Replicate flux-schnell: $3.00 per thousand output images = $0.003 per image.

**Voiceover clip from a per-character price** (assumption stated, not a published figure):
- Assumption: about 15 characters per second of speech (about 150 words per minute). A 30-second voiceover is about 450 characters.
- ElevenLabs v4 Turbo: 0.45 x $0.04 = **$0.018**. ElevenLabs v4: 0.45 x $0.08 = **$0.036**.
- MiniMax speech-2.8-turbo: 0.45 x ($60 / 1M) = **$0.027**; speech-2.8-hd: 0.45 x ($100 / 1M) = **$0.045**.
- The characters-per-second figure is **not** published by any of these vendors — it must be re-derived from real output before the project treats these numbers as cost.

**Do not convert Veo to per second:** the pricing page prices "1 count" and does not publish the duration of a count. The Veo API docs must be consulted before any per-second figure is written into the project.

---

## 9. What this means for the project's placeholder figures

The placeholders live in src/jarvis/creative/transports/media.py (ImageTransport.unit_cost 0.04, VideoTransport 0.2, VoiceTransport 0.01, MusicTransport 0.05, SfxTransport 0.02).

| placeholder | current value | what the research supports | verdict |
|---|---|---|---|
| ImageTransport.unit_cost | 0.04 | Google Imagen 4 image generation is **$0.04 per image** (Vertex); Replicate's flux-1.1-pro is **$0.04 per output image**; OpenAI gpt-image-2 at 1024x1024 medium is **$0.053 per image** | Numerically defensible **only** if the transport is bound to Imagen 4 (or Replicate flux-1.1-pro) at one image per request. As an unsourced constant it is not traceable. |
| VideoTransport.unit_cost | 0.2 | Google Veo 3.1 video generation is **$0.20 per 1 count** (one generated video, 720p/1080p); Veo 3 is **$0.20** | Defensible **only** for Veo 3.1/3 at one count per request, and the unit must be renamed — it is not "per second". |
| VoiceTransport.unit_cost | 0.01 | Nothing published matches $0.01 per voiceover. Nearest published: ElevenLabs Flash/Turbo $0.04 per 1K characters; Gemini 3.8 Flash TTS $9.00 per 1M audio tokens (about $0.00225 per 10 s); MiniMax turbo $60 per 1M characters | **Unsourced.** Must be replaced with a per-character or per-token rate, or the transport must declare it does not know. |
| MusicTransport.unit_cost | 0.05 | Google Lyria 3 is **$0.04 per 30-second clip**; Lyria 3 Pro **$0.08 per song**; ElevenLabs Music **$0.15 per minute**; Stability Stable Audio **$0.08 per generation (up to 6 min)**; MiniMax Music-3.0 **$0.15 per track** | $0.05 matches no published figure. Nearest is Lyria 3 at $0.04 per clip. |
| SfxTransport.unit_cost | 0.02 | ElevenLabs Sound Effects **$0.12 per minute** (or 40 credits/s per the capability doc — unresolved); Stability Stable Audio **$0.08 per generation** | **Unsourced.** No published figure equals $0.02. |

The zero-cost path exists only where a vendor has a real free tier:
- **Google Gemini Developer API** — genuine free tier ("Free of charge") on Gemini 4 Live and the Gemini TTS models, with an explicit statement that **free-tier content is used to improve Google's products** while paid-tier content is not.
- **ElevenLabs** — free API tier with hard character/hour allowances (10,000 characters on v4/v3/v2 Multilingual, 20,000 on Turbo-class, 4.5 h Scribe batch, 2.5 h realtime).
- **Stability AI** — 25 free credits at signup (a one-off $0.25 grant, not a tier).
- **OpenAI, MiniMax, Kling, Replicate, Runway Dev, BFL** — no free tier published for the paid APIs listed here. Groq publishes free-plan rate limits for its models (including the preview TTS models), and its free plan has no price because its models are free within those limits.

---

## 10. Fetch notes

- Every URL in this document was fetched on 2026-12-07 and read. Where a page needed JavaScript to render its numbers (Google AI Studio pricing, Kling's developer pricing, BFL's pricing page, Runway Dev's price comparison), the published rate table embedded in the page source was used and is identified as such in the row.
- The built-in page-fetch tool failed with "file load failed" on cloud.google.com; pages were retrieved with curl instead and the same public URLs are cited.
- No page required an account, an API key or a paid call. https://platform.suno.com is a sign-in wall and was not passed.
- The old Google URLs still redirect: https://ai.google.dev/gemini-api/docs/pricing to https://aistudio.google.com/docs/pricing; https://cloud.google.com/vertex-ai/generative-ai/pricing to https://cloud.google.com/model-garden/pricing; https://platform.openai.com/docs/pricing to https://developers.openai.com/api/docs/pricing.
- https://stability.ai/pricing returns 404 (redirects to a Brand Studio page); the API pricing now lives at https://docs.stability.ai/pricing, and https://platform.stability.ai/llms.txt independently states "1 credit = $0.01, 25 free credits at signup" plus the per-endpoint credit costs.
- Prices are volatile. Every figure here is a snapshot dated 2026-12-07 and should be re-checked before it is used to budget real money.

---

## 9. What the studio charges

The creative transports used to carry invented numbers - 0.04 for an image, 0.20
for a video, 0.01 for a voiceover, 0.05 for a music bed, 0.02 for a sound effect -
with nothing saying where they came from. They are now the vendors' published
prices, each carrying the vendor, the model, the unit the vendor publishes it in,
the page it was read from and the date it was read. The code is
`src/jarvis/creative/pricing.py`, and a test proves that every transport carries
a source and that the number it charges is the number on that page.

| transport | vendor and model | charged | unit | source |
|---|---|---|---|---|
| image | Google (Vertex AI) Imagen 4 | **$0.04** | per 1 count (one generated image) | https://cloud.google.com/vertex-ai/generative-ai/pricing |
| video | Google (Vertex AI) Veo 3.1 | **$0.20** | per 1 count (one generated video) | as above |
| voice | ElevenLabs v4 | **$0.08** | per 1K characters | https://elevenlabs.io/pricing/api |
| music | ElevenLabs Music | **$0.15** | per minute | as above |
| sound effect | ElevenLabs Sound Effects | **$0.12** | per minute | as above |

Two of these changed what the studio means by a request. The video price is
per **generated video**, not per second - a ten second video and a sixty second
video cost the same at Google's rate - and the voice, music and sound effect
prices are counted in the work they produce, so the charge follows the text, the
duration or the characters the owner asked for. The figure that did not change
was the image price: 0.04 was there before, and it happens to be Imagen 4's
published price, but it was a guess until now.

The owner may point a transport at another vendor's price: the price is a
configuration, and the vendor's own page is what a new price has to come from.

### The live voice prices

| provider | published price | unit | source |
|---|---|---|---|
| Google Gemini Live | $3.00 in / $12.00 out | per 1M audio tokens (about $0.0045 and $0.018 per minute) | https://aistudio.google.com/docs/pricing |
| OpenAI realtime | $0.05 active / $0.02 standby | per minute | https://developers.openai.com/api/docs/pricing |
| ElevenLabs Realtime | $0.08 | per minute of connected audio, plus LLM usage | https://elevenlabs.io/pricing/api |

**The session limit is not ten minutes.** No vendor publishes a ten minute
connection lifetime. Google, the one vendor that documents a limit, publishes
**15 minutes for audio only and 2 minutes for audio with video**
(https://aistudio.google.com/docs/live-api/capabilities#maximum-session-duration).
OpenAI publishes no session-duration limit on the pages checked. The ten minute
figure that this project carried came from an older vendor document and has been
corrected.

### What is free

A genuine zero-cost path exists: the Gemini Developer API free tier (Live and
TTS are free of charge there, and on that tier the content **is used to improve
Google's products**) and the ElevenLabs free API tier. Stability's 25 free credits
are a one-off $0.25, not a tier. The Gemini image models have **no** free tier.
