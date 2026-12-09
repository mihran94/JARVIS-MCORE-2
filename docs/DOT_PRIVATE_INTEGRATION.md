# A supported private authenticated integration with the Dot chat: an investigation

**Date:** 2026-12-07
**Status:** investigated separately from the handoff, as the owner asked
**Conclusion:** **no supported private authenticated direct integration exists for this
project. None is claimed, and none is activated.**

This note records what was checked and what was rejected, so the answer is a finding
rather than an assumption. It is deliberately separate from the handoff itself: the
handoff works with the owner's own browser and needs no integration at all.

## What the owner asked for

> Investigate supported private authenticated direct integration separately, do not claim
> or activate one.

So the question is narrow: **is there a documented, supported, authenticated way for
JARVIS to read or write one private ChatGPT conversation directly?** Not a way that
scrapes a page, and not a way that bypasses a vendor's terms.

## What was checked

### 1. The official OpenAI Conversations API

Source: <https://developers.openai.com/api/reference/resources/conversations> (read on
2026-12-07).

The documented surface is:

| Method | Path | What it does |
|---|---|---|
| `POST` | `/v1/conversations` | create a conversation, returns an id of the form `conv_*` |
| `GET` | `/v1/conversations/{conversation_id}` | retrieve one conversation |
| `POST` | `/v1/conversations/{conversation_id}` | update one conversation |
| `DELETE` | `/v1/conversations/{conversation_id}` | delete one conversation |
| `POST` | `/v1/conversations/{conversation_id}/items` | create an item (a message, a tool call) |
| `GET` | `/v1/conversations/{conversation_id}/items` | list the items of one conversation |
| `GET` | `/v1/conversations/{conversation_id}/items/{item_id}` | retrieve one item |
| `DELETE` | `/v1/conversations/{conversation_id}/items/{item_id}` | delete one item |

**What it does not have.** There is no list-conversations endpoint, and every path takes
a conversation id that the API itself issued. The resource is a container for the
Responses API: a conversation created through it holds items that the API wrote. The
conversation id in a ChatGPT web link (`/c/<id>`) is a **consumer** identifier, not a
`conv_*` identifier, and the reference gives no way to read or import one.

**Conclusion:** the Conversations API is a supported, authenticated way to talk to
*conversations that the API created*. It cannot see a consumer ChatGPT conversation, so
it cannot serve as the transport for this handoff. Using it would be a different
product - JARVIS calling a model it pays for - and not a private chat with the Dot.

### 2. The consumer ChatGPT internal endpoints

Third-party guides describe an undocumented endpoint of the form
`https://chat.openai.com/backend-api/conversations`, called with the session JWT that
the browser holds after the owner signs in to chatgpt.com.

**This was rejected, not implemented.** Reading or writing a consumer chat through it
would be:

* **scraping** - it is a private, undocumented internal API, used out of the published
  contract of the product;
* **credential handling the owner forbade** - it would need the owner's session token,
  which is exactly the "no key is shared, no credential is read" boundary of this
  handoff;
* **fragile and unauthorised** - it can change or disappear without notice, and it is not
  a supported integration.

The owner's instruction for this work says it directly: *no chat scraping or parsing*,
and *never scrape or auto-submit in consumer chats*. So this route is out of bounds by
policy, not only by preference.

### 3. Other vendor surfaces

No other vendor was found to publish an authenticated API that exposes a **consumer**
chat conversation. A vendor API key talks to the vendor's API, and the vendor's API
does not hold the consumer chat. That is the structural reason this boundary exists.

## What this means for the handoff

The handoff does not need an integration, and it is better without one:

* the owner supplies **one** private link;
* JARVIS validates the link and **hands it to the owner's own browser**;
* the owner pastes the sanitised draft and presses **Send** in the chat;
* the owner copies the reply back and pastes it into JARVIS.

In that flow JARVIS is a local assistant that helps the owner write and review. It never
holds a chat credential, never reads a conversation and never posts on the owner's
behalf. The record keeps that honest: `fetched=False`, `parsed=False`, `page_read=False`
and `sent=False` are permanent properties of the destination and the outcome, not
states that a later step could change.

The consequence for the design: the chat is a **human channel**, and every exchange
through it is an owner action. That is the design in `docs/DOT_HANDOFF.md`, not a
workaround for a missing integration.

## What would change this answer

A supported, authenticated endpoint that reads or writes a named consumer conversation
would have to be published by the vendor, name the conversation resource, and state
that it may be used by a third-party client. Until such an endpoint exists in writing,
the honest position is the one above: **not available, not claimed, not activated.**

## What was NOT done

* No credential was read, stored, requested or sent.
* No session token or API key was used, and no request was made to any chat service.
* No consumer chat was opened, read, parsed or posted to.
* No integration was configured, enabled or shipped. The handoff code contains no
  client for any chat API: `src/jarvis/dot/` has no HTTP client for the chat service at
  all, and `tests/security/test_dot_collaboration.py` proves that the flow makes no
  non-loopback connection.
