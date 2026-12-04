# ADR-0005 | Automatic profile selection returned lite on this PC

**Date:** 2026-12-04
**Status:** Accepted

## Context

The blueprint defines Lite / Hybrid / Ultra profiles and says to start with the current
PC, select conservatively, and allow a manual override within safe limits. It also states
that CPU/GPU model and drivers were unknown when drafted.

## Measured

| Criterion | Hybrid needs | This PC |
|---|---|---|
| Physical cores | 8 | **4** (8 logical) |
| RAM | 32 GiB | **31.9 GiB** |
| Free storage | 100 GiB | 261.3 GiB |
| OS | Windows 11 Pro (recommended workstation) | **Windows 10 Pro 22H2** |
| VRAM | 16 GB recommended for local acceleration | **2 GiB** |

## Decision

`select_profile()` returns `lite` with the reason
`below Hybrid: physical cores 4 < 8; RAM 31.9 GiB < 32 GiB`.

Two independent criteria fail. Physical core count is the substantive one; usable RAM sits
0.1 GiB under the threshold because of address-space overhead. The 2 GiB VRAM also rules
out meaningful local inference.

`--profile auto|lite|hybrid|ultra` is a manual override. In Phase 1 the profile is recorded
and reported but does not yet vary concurrency limits; that is outstanding work.

## Consequences

- This machine is a cloud-first Lite target, below the blueprint's recommended development
  workstation. No purchase is authorised or implied.
- Lite does not imply full offline AI or local video generation.
- The thresholds should be refined from measured evidence as later phases add load.
