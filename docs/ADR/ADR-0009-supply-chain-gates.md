# ADR-0009 — Supply-chain gates and a reviewable CI change

**Date:** 2026-12-04
**Status:** accepted
**Relates to:** `.github/workflows/ci.yml`, `ci/`, `scripts/`, `requirements*.lock`

## Context

The repository had no Python lockfile, no SBOM, no secret scan of its history, no licence or
vulnerability check, and its CI referenced actions by mutable tag (`@v4`, `@v5`) while still
targeting Node 20. A credential deleted from the working tree would also still be present in the
Git history.

## Decision

1. **Hash-pinned lockfiles.** `requirements.lock` resolves the product, test and lint extras
   universally with `--generate-hashes`; `requirements-dev.lock` adds the browser end-to-end and
   audit tooling. CI installs with `--require-hashes`, so the resolver has no freedom.
2. **A deterministic SBOM.** `scripts/generate_sbom.py` derives a CycloneDX 1.5 document from the
   lockfile alone — no timestamp, no environment probing — so `--check` can fail CI when the
   committed `docs/SBOM.cdx.json` is stale.
3. **Secret scanning of the tree *and* the history.** `scripts/secret_scan.py` reads every
   tracked and untracked-but-not-ignored file and every line ever added in any commit. It prints
   a masked preview only, and honours an inline allowlist marker for deliberate fixtures. The
   generic assignment heuristic ignores obvious placeholders and low-entropy values; the
   high-signal shapes are never exempt.
4. **Licence and vulnerability gates that cannot pass silently.** `scripts/dependency_audit.py`
   classifies an unknown licence as `review`, never `allowed`, and a vulnerability scan that did
   not run **fails** the gate instead of reporting clean.
5. **Immutable action pinning.** Every action is pinned to a commit SHA with its version in a
   comment.
6. **A real-browser end-to-end job.** A browser that cannot start fails the job; it does not skip.

## The constraint that shaped the delivery

The connected GitHub App has no `workflows` scope, so `.github/workflows/*` cannot be written:
GitHub answers `403 Resource not accessible by integration`. Rather than drop the change or
weaken it, the complete workflow is shipped as `ci/ci.yml` plus `ci/ci-workflow.patch`, verified
to apply with `patch -p1 --dry-run`, with `ci/README.md` explaining the one command the owner
runs. Every other file in the branch is pushed normally.

## Consequences

* A dependency cannot be added without changing the lockfile, the SBOM and the audit result.
* A credential that was ever committed is reported even after the file is deleted.
* The repository keeps running the previous workflow until the owner applies the patch; that is
  stated in `docs/MINIMAX_NEXT_TASK.md` rather than implied.
