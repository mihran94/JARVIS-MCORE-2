# ADR-0003 | Session cookie auth on loopback

**Date:** 2026-12-04
**Status:** Accepted

## Context

The blueprint requires local authenticated endpoints, session authentication, origin
checks, CSRF protection for state changes and WebSocket authentication, with no remote
public endpoint and no API keys in the frontend.

## Decision

1. **Single-use bootstrap token.** `serve` prints a one-time URL. Redeeming it creates a
   session and sets an `HttpOnly; SameSite=Strict` cookie. Only the token's SHA-256
   fingerprint is stored, so the database never contains a usable credential.
2. **CSRF header on every state change.** A cross-origin page cannot set a custom header
   without a CORS preflight, and this server returns no CORS headers, so the preflight
   fails. Combined with `SameSite=Strict` this blocks cross-site state changes.
3. **Origin allow-list.** A request that carries an `Origin` header must carry an allowed
   one. A request without `Origin` is not a cross-site browser navigation.
4. **Host allow-list.** Binding to 127.0.0.1 is not sufficient: DNS rebinding can point a
   hostname at loopback. The `Host` header must name loopback.
5. **No remote binding.** `assert_loopback` refuses any non-loopback host. There is no
   configuration that overrides it.

`Secure` is false because the transport is plain HTTP on loopback; there is no
non-loopback listener to protect.

## Verified

Against a real server, not only a test client: unauthenticated `/api/*` returns 401, a
foreign `Origin` returns 403, a foreign `Host` returns 403, and the WebSocket handshake
succeeds in a real browser (the HUD pill reads `Backend: online (live)`).

## Consequences

- The CLI remains a separate, session-less channel: it runs as the OS user and is not a
  network security boundary.
- A bootstrap URL is single-use with a 10-minute TTL, so a consumed or expired token
  requires restarting `serve`.
