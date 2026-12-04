# Acceptance matrix | Phases 0–6 as built on `dev/master-development`

**Date:** 2026-12-04. Baseline: Master Blueprint v1.2, Execution Roadmap v1.3.

"Met" means implemented **and** covered by a passing test or a recorded live run. A skip is
not a pass, and a mock is not a live integration.

| Requirement | State | Evidence / remaining work |
|---|---|---|
| CORE-01 Task orchestration | **Met** | Typed records, bounded steps, durable state. `tests/integration/test_orchestrator.py` |
| CORE-02 Persistent queue and recovery | **Met** | QUEUED survives a restart; in-flight becomes NEEDS_RECONCILIATION and is never re-dispatched. A real SIGKILL mid-effect is proved by `tests/integration/test_crash_recovery.py` |
| SEC-01 Owner-controlled policy | **Met** | R0 allow, R1/R2 exact single-use approval, R3 denied. `tests/unit/test_policy.py`, `tests/security/test_asi_regressions.py` |
| SEC-02 Emergency stop | **Met** | Blocks dispatch, cancels eligible work, releases held input, reports in-flight. Proven from the HUD in `tests/e2e/test_hud_e2e.py` |
| **VOI-01 Live multilingual voice** | **Partial — engine implemented and tested, live blocked** | 200 tests over providers, recorded selection, streaming, wake word, VAD, barge-in, a mute that provably stops capture, device recovery, echo/noise modes, four-language detection, context assembly, voice-to-task planning, resilience and spend limits. **Outstanding:** no credential, no transport, no real microphone; no live provider round trip |
| WIN-01 Windows operator | **Partial** | Real system statistics. Live desktop acceptance outstanding and additionally blocked by `mfc140u.dll` |
| FILE-01 File workspace | **Met** | Fresh file, byte-verified read-back, checksum, exact path; traversal, overwrite and reparse points refused |
| UI-01 M-CORE HUD | **Met** | React 19 + TypeScript + Vite HUD over real backend state, 25 unit tests, **and** a real-server/real-browser end-to-end suite that proves the Computer control action row is visible at 1280×720 without scrolling |
| **CTRL-01 Universal computer control** | **Partial — engine implemented, live acceptance unverified** | Typed tools, scoped sessions, exclusive lease, target/process/window/DPI/focus/freshness verification, owner takeover, emergency release, honest per-app capability matrix. **Outstanding:** an owner-observed mouse-and-keyboard workflow and one authorised real browser submission |
| **MEM-01 Owner memory** | **Partial — engine implemented and tested** | Short/long-term, preference, episodic, task and workflow memory; document knowledge base with deterministic local retrieval; owner review, correction, deletion (index entries removed) and export; quarantine and provenance for untrusted content. **Outstanding:** the planner does not yet read memory, so no conversation uses it |
| BROW-01 Authorized browser task | **Partial** | Playwright DOM adapter and an enforced origin allow-list. A real site workflow still needs owner approval |
| **MCP-01 Tool integration** | **Partial — host implemented and tested** | Allow-list, owner enablement, JSON-RPC over stdio proved against a real subprocess server, schema validation, credential-argument refusal, R3 denial, a decision object per call. **Outstanding:** the registry starts empty, so no server is trusted |
| **PA-01 Personal assistant** | **Partial — engine implemented, integrations disabled** | Durable scheduler with at-most-once delivery across a restart, alarms, reminders, notifications, appointment/deadline/departure kinds and a morning briefing; typed Google, weather and news interfaces, all disabled by default; Gmail drafts only, no send path. **Outstanding:** no account, OAuth grant or feed has ever been contacted; departure reminders report `unavailable` |
| DEV-01 Developer studio | Not started | Phase 5 |
| **DEV-SELF-01 Autonomous self-development** | **Partial — engine implemented, live provider unverified** | Gap detection cross-checked against the filesystem, prompt minimisation, provider adapters, response sanitisation, isolated worktree, bounded retry, review bundle; never activated or merged. A **verified** Linux isolation backend now exists and proves filesystem, network, process, credential and resource isolation at run time. **Outstanding:** one authorised real AI request; Windows cannot be verified, so execution stays blocked there |
| **CRE-01 Creative studio** | **Partial — engine implemented and tested** | Prompt engine, script and storyboard, consistency, camera/lighting/composition settings, image/video/voice/music/SFX adapters, FFmpeg argv building with no shell, subtitles, thumbnails, artifact verification, copyright checks. **Outstanding:** no live generation provider; no test produces a real encoded video |
| **YT-01 YouTube workflow** | **Partial — workflow implemented, upload blocked** | Durable ten-stage workflow to owner approval, quality verification that can send a bundle back, single-use publish token, private-only visibility, read-only analytics. **Outstanding:** no upload transport and no authorised API credential |
| **OFF-01 Offline fallback** | **Partial — engine implemented and tested** | Hardware detection with honest `Unavailable` facts, Lite/Hybrid/Ultra budgets, offline command registry with honest degradation, loopback-only local model adapter. **Outstanding:** no local model runtime present here; the Windows audio enumeration path cannot run on Linux |
| **MOB-01 Phone companion** | **Partial — engine implemented, not exposed** | Three-step pairing, short-lived credentials, durable revocation that blocks every operation, scoped approvals, remote task status. **Outstanding:** no transport is exposed by the API, no device has been paired, no packaging |
| **EXT-01 Business, smart home, market research** | **Partial — implemented, simulated or read-only** | Office assistant, financial research and a clearly labelled paper-trading simulation; multi-agent orchestration behind one permission gateway. **Outstanding:** no live broker path exists at all (by design); smart-home control is deliberately not implemented |

## Supply chain and data protection (new this session)

| Requirement | State | Evidence |
|---|---|---|
| Python dependency lockfile | **Met** | `requirements.lock` and `requirements-dev.lock`, hash-pinned, installed with `--require-hashes` |
| SBOM | **Met** | `docs/SBOM.cdx.json`, deterministic, checked in CI |
| Secret scanning of source and history | **Met** | `scripts/secret_scan.py`; the tree and the whole history are clean |
| Dependency security and licence checks | **Met** | `scripts/dependency_audit.py`; no denied licence, no known vulnerability in the pinned set |
| Immutable CI action pinning | **Prepared, awaiting owner application** | `ci/ci.yml` and `ci/ci-workflow.patch`; the App has no `workflows` scope |
| Database backup, restore and retention | **Met** | `src/jarvis/storage/backup.py`, CLI-wired, 21 tests |
| Emergency stop and crash recovery | **Met** | Real SIGKILL recovery test; stop proven from the HUD |
| Playwright HUD end-to-end | **Met** | `tests/e2e/test_hud_e2e.py`, 6 tests against a real server and browser |
| Verified OS isolation for generated code | **Partial** | Verified on the build machine; hosted Ubuntu runners restrict unprivileged user namespaces, so CI proves the refusal path and the contract. Windows cannot be verified at all |

## Not yet accepted

- Any live provider credential, entitlement or budget.
- An owner-observed live desktop mouse and keyboard workflow (blocked by the owner's
  authorisation **and** by `mfc140u.dll`).
- One authorised real browser submission.
- Any live Google, weather, news, YouTube, creative or broker integration.
- A `LICENSE`.
- Soak and performance evidence on a real profile.
