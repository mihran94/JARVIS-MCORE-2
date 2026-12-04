# ADR-0008 — A verified OS isolation backend for generated code

**Date:** 2026-12-04
**Status:** accepted
**Relates to:** DEV-SELF-01, `src/jarvis/selfdev/isolation.py`, `src/jarvis/selfdev/sandbox.py`

## Context

The self-development engine can ask an AI provider for a patch and apply it inside an isolated
Git worktree. A linked worktree is **not** a security boundary: a generated test runs with the
owner's full filesystem, network and credential access. An earlier revision therefore made the
executor fail closed — it refused to launch anything until a reviewed isolation backend existed.
That was correct, but it left the engine unable to produce an accepted test result at all.

## Decision

Keep the fail-closed default, and add a backend that **proves** its isolation instead of
asserting it.

1. **The default is still refusal.** `NullIsolation` is the default backend, reports itself
   unavailable, and the executor launches nothing.
2. **Linux backend.** `unshare --user --map-root-user --net --mount --pid --fork`, then a trusted
   bootstrap that applies `RLIMIT_AS/CPU/FSIZE/NPROC`, `pivot_root`s into a minimal tmpfs
   (read-only binds of the system directories the interpreter needs, a private `/tmp`, a minimal
   `/dev` of individual device nodes, one read-write bind of the worktree at its original path)
   and `exec`s the allowlisted command.
3. **A fresh `proc` is attempted; a bind of the host `/proc` is never used.** A host `/proc`
   exposes `/proc/<pid>/root`, which would re-open the host filesystem and defeat the sandbox.
   When the kernel refuses a fresh procfs — common inside containers with masked `/proc` paths —
   the sandbox runs without `/proc` rather than with an unsafe one.
4. **Verification is a probe, not a claim.** The backend reports itself verified only when a real
   process inside the sandbox failed to reach a real loopback listener, failed to write outside
   the worktree, failed to see the host repository, ran as PID 1, showed applied resource limits
   and showed an environment containing nothing but the launcher's own keys.
5. **Windows stays blocked.** A job object bounds processes and resources but does not isolate
   the filesystem or the network, so `WindowsJobIsolation` never reports itself verified and the
   executor keeps refusing there.

## Consequences

* The engine can now produce an accepted, isolated test result on Linux when the owner selects
  the backend explicitly.
* The probe costs roughly a second per run. That is deliberate: an unverified sandbox is worse
  than no run at all.
* Hosted CI runners that forbid unprivileged user namespaces cannot verify the backend. The tests
  then prove the refusal path and the contract, and the positive path is proven on a machine that
  permits namespaces. This is stated in `docs/TEST_EVIDENCE.md` rather than hidden.
* A Windows backend remains outstanding; until one passes the same probe, execution stays blocked
  on Windows.
