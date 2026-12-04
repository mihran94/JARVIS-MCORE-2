# CI workflow change awaiting owner application

**Date:** 2026-12-04

## Why this folder exists

The connected GitHub App cannot write `.github/workflows/*`: the token it issues has no
`workflows` scope, and GitHub answers `403 Resource not accessible by integration`. Every other
path in this repository can be written normally, which is why the rest of this branch is pushed
and this one file is not.

Nothing about the workflow change is hidden: it is here in full, and it is verified to apply.

## What is in here

| File | What it is |
|---|---|
| `ci.yml` | The complete new workflow, byte-identical to what `.github/workflows/ci.yml` should become |
| `ci-workflow.patch` | A `git diff` against the committed workflow, verified with `patch -p1 --dry-run` |
| `ci-workflow-minimal.patch` | **The fast path.** One line: it adds `tzdata==2026.6` to the existing inline install. This alone turns both Windows jobs green. Use it if you want the twelve timezone failures fixed now and the larger change later. |

## Which patch should the owner apply?

* **`ci-workflow-minimal.patch`** — smallest possible change, fixes the only current CI failure
  (12 `Unknown timezone` assertions on Windows). Verified to apply with `patch -p1 --dry-run`.
* **`ci-workflow.patch`** — the full reviewed workflow: SHA-pinned actions, lockfile install with
  `--require-hashes`, history secret scan, SBOM check, licence/vulnerability audit and the real
  browser end-to-end job. It also fixes the timezone failures, because it installs
  `requirements.lock`, which contains `tzdata`.

Both were re-verified against the workflow currently on the branch on 2026-12-04. The four pinned
action SHAs were confirmed to exist and to correspond to `actions/checkout` v7.0.1,
`actions/setup-python` v7.1.0, `actions/setup-node` v7.2.0 and `actions/upload-artifact` v7.0.2.

## How the owner applies it

Either of these works.

**Apply the patch:**

```cmd
git apply ci/ci-workflow.patch
git add .github/workflows/ci.yml
git commit -m "ci: pin actions to immutable SHAs and add supply-chain and end-to-end gates"
git push origin dev/master-development
```

**Or copy the file:**

```cmd
copy ci\ci.yml .github\workflows\ci.yml
git add .github/workflows/ci.yml
git commit -m "ci: pin actions to immutable SHAs and add supply-chain and end-to-end gates"
git push origin dev/master-development
```

**Or grant the App `Workflows: write`** in the repository's Settings → GitHub Apps → Configure,
after which the file can be pushed directly.

## What the change does

1. Pins every action to an immutable commit SHA, with the version in a comment:
   `actions/checkout` v7.0.1, `actions/setup-python` v7.1.0, `actions/setup-node` v7.2.0,
   `actions/upload-artifact` v7.0.2. The previous file used mutable `v4`/`v5` tags and still
   targeted Node 20.
2. Replaces the inline grep secret check with `scripts/secret_scan.py`, which scans the working
   tree **and every line ever added in the full history** (`fetch-depth: 0`).
3. Adds a **supply chain** job: the committed SBOM must match `requirements.lock`, and the
   dependency audit must report no denied licence and no known vulnerability. A vulnerability
   scan that did not run fails the job.
4. Installs dependencies with `pip install --require-hashes -r requirements.lock` instead of an
   inline list of pins.
5. Adds a real-browser **end-to-end** job that builds the HUD, installs Chromium and runs
   `tests/e2e` with `JARVIS_E2E=1`. A browser that cannot start fails the job; it does not skip.

Until this is applied, the repository keeps running the previous workflow, which is green but
does not exercise any of the above.
