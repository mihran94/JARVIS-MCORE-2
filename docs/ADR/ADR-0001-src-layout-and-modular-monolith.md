# ADR-0001 | src layout and modular monolith

**Date:** 2026-12-04
**Status:** Accepted

## Context

The blueprint proposes `src/jarvis/` with domain packages. The Phase 0A starter shipped a
single top-level `jarvis/core.py`. The blueprint also says to start with a modular
monolith, not a microservice cluster or multi-agent swarm.

## Decision

Move to `src/jarvis/` with domain packages: `core`, `storage`, `policy`, `approvals`,
`audit`, `tasks`, `providers`, `tools`, `verification`, `diagnostics`, `api`. One process,
one `App` object that owns the data root, the database and every service. `pyproject.toml`
sets `pythonpath = ["src", "tests"]`; `run_jarvis.cmd` sets `PYTHONPATH`.

Packages for later phases (`voice`, `memory`, `scheduler`, `adapters/browser`,
`adapters/mcp`) are deliberately **not** created. An empty package that claims a capability
does not exist is misleading.

## Consequences

- One import path, one place where the permitted workspace root is decided.
- No premature service boundaries.
- The starter's `Store` API is gone; its 15 security properties are re-established against
  the new core in `tests/security/test_foundation_regressions.py`.
