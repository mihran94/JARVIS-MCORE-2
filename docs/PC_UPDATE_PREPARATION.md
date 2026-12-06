# Windows PC update preparation

**Date:** 2026-12-06
**Status:** prepared, **not applied**. Nothing on the owner's PC has been changed by this work.

This document is the checklist for the owner-authorised synchronisation of the
`main` branch, after the reviewed development PR has merged, onto the owner's Windows PC. It assumes the owner has decided to
apply the update; it does not authorise it.

## 1. Before touching anything

1. Close JARVIS completely. No `jarvis serve` process may be running.
2. Confirm the data root. It is `%LOCALAPPDATA%\JarvisMCore2` unless `--root` was used.
3. Take a backup with the new CLI (this is a read of the live database and a write to the backup
   directory only):

   ```cmd
   run_jarvis.cmd --root "%LOCALAPPDATA%\JarvisMCore2" backup --label pre-update
   run_jarvis.cmd --root "%LOCALAPPDATA%\JarvisMCore2" verify-backup "%LOCALAPPDATA%\JarvisMCore2\backups\<the file it printed>"
   ```

   Keep that file. It is the rollback point for runtime data.

## 2. Safe source synchronisation

The owner's working copy is a Git checkout. Do **not** copy files over it by hand.

```cmd
cd "%USERPROFILE%\Documents\MiniMax\JARVIS M-CORE 2.0\jarvis-mcore-2"
git status
git fetch origin
git switch main
git pull --ff-only origin main
```

* If `git status` shows local edits, **stop**. Do not discard them. Report them.
* `--ff-only` refuses to create a merge, so a divergent local history cannot be silently rewritten.
* This updates the local `main` checkout from the reviewed remote commit. It never pushes to GitHub.

## 3. Dependency and compatibility report

| Item | Requirement | Note |
|---|---|---|
| Python | 3.12 or newer | the doctor checks this and refuses to claim success on 3.11 |
| Backend dependencies | `pip install --require-hashes -r requirements.lock` | hash-pinned; no resolver freedom |
| Developer tooling | `pip install --require-hashes -r requirements-dev.lock` | only if running lint, audit or the browser suite |
| Node | 22 | for the HUD build |
| HUD | `cd apps/hud && npm ci && npm run build` | the built `dist/` is not committed |
| Native runtime | Visual C++ 2015–2022 redistributable **with the MFC component** | only needed for live desktop control; see `docs/CTRL01_MFC140U_DIAGNOSIS.md` |
| Optional | `ffmpeg` on PATH | creative studio editing; absent means an honest refusal, not a failure |

After reviewing the source update, run `setup_jarvis.cmd` to create/refresh `.venv`, install the hash-pinned dependencies and rebuild the HUD. Setup requires Python 3.12+ and Node.js 22, stops on failure, and does not install native desktop/audio dependencies or configure providers. Ordinary launch uses this environment and installs nothing.

Then run the non-destructive preflight:

```cmd
run_jarvis.cmd doctor
```

It writes nothing. A failing check is a reason to stop, not to install something silently.

## 4. Database migration plan

* Schema changes are versioned migrations applied automatically on first start.
* Migration is **additive**. The new modules create their own tables and never touch
  `schema_migrations`.
* A pre-existing Phase 0A database is still refused rather than migrated; archive it manually.
* To see what will change without applying it, start JARVIS against a **copy** of the data root:

  ```cmd
  xcopy /E /I "%LOCALAPPDATA%\JarvisMCore2" "%TEMP%\jarvis-migration-probe"
  run_jarvis.cmd --root "%TEMP%\jarvis-migration-probe" status
  ```

## 5. Launch from CMD

```cmd
cd "%USERPROFILE%\Documents\MiniMax\JARVIS M-CORE 2.0\jarvis-mcore-2"
run_jarvis.cmd serve
```

The server binds loopback only and prints a **single-use** bootstrap URL. Open it in a browser to
start an owner session. The token expires in ten minutes and must never be shared.

Useful commands:

```cmd
run_jarvis.cmd status
run_jarvis.cmd capabilities
run_jarvis.cmd stop
run_jarvis.cmd resume
run_jarvis.cmd audit --limit 100
```

## 6. Rollback procedure

Source rollback:

```cmd
git log --oneline -5
git checkout <the previous commit>
```

Runtime-data rollback:

```cmd
run_jarvis.cmd --root "%LOCALAPPDATA%\JarvisMCore2" restore "%LOCALAPPDATA%\JarvisMCore2\backups\<pre-update backup>" --force
```

The restore refuses an unverified backup, so a corrupted file cannot be installed. It also
removes stale `-wal` and `-shm` sidecars.

If the new dependency set must be undone, reinstall from the previous lockfile with
`pip install --require-hashes -r requirements.lock` after checking out that commit.

## 7. Owner acceptance checklist

| # | Check | Pass condition |
|---|---|---|
| 1 | Doctor | `run_jarvis.cmd doctor` reports `ok: true` |
| 2 | HUD loads | the bootstrap URL opens the HUD and the system panel shows real values |
| 3 | Mock task | "check my PC and create a system report in the approved workspace" plans, is approved, runs, verifies and reports the exact path and checksum |
| 4 | Denial | a second file action is denied and no file is created |
| 5 | Out-of-scope path | a traversal path and an expired approval are both blocked |
| 6 | Restart | a queued task survives a restart; an in-flight task becomes `NEEDS_RECONCILIATION` and is never re-dispatched |
| 7 | Emergency stop | stop blocks new dispatch immediately and the HUD shows it |
| 8 | Backup | `backup` then `verify-backup` reports `ok: true` |
| 9 | Audit | `run_jarvis.cmd audit` reports an intact chain |
| 10 | Control panel | the Computer control action row is visible at 1280x720 without scrolling |

## 8. Live provider authentication checklist

Nothing below has been done, and none of it should be done until the owner authorises it.

1. Choose **exactly one** provider and a spending cap.
2. Obtain the credential from that provider directly.
3. Enter it **locally** in the credential store. Never paste it into chat, source, a URL or a log.
4. Confirm the adapter reports `authorised` and the spend ceiling is the one you set.
5. Run one real request and record the request id, model, usage and cost.
6. Confirm the redaction filter never prints the credential in the audit log or the HUD.
7. Confirm the cost guard refuses a call that would exceed the cap.

## 9. Four-language voice acceptance tests

Requires the live voice provider from section 8 **and** a real microphone. At least ten
representative commands per language; record the recognised text, the detected language, the
planned intent and whether an unauthorised side effect occurred.

| Language | Sample intents to cover |
|---|---|
| English | status, create a report, list tasks, stop, time, weather, reminder, open an approved app, summarise a document, cancel |
| French | statut, créer un rapport, lister les tâches, arrêter, heure, météo, rappel, ouvrir une application approuvée, résumer un document, annuler |
| Tamil | நிலை, அறிக்கை உருவாக்கு, பணிகளைப் பட்டியலிடு, நிறுத்து, நேரம், வானிலை, நினைவூட்டல், ஒரு அங்கீகரிக்கப்பட்ட பயன்பாட்டைத் திற, ஆவணத்தைச் சுருக்கு, ரத்து |
| Tanglish | status sollu, report create pannu, tasks list pannu, stop pannu, time enna, weather eppadi, reminder set pannu, approved app open pannu, document summarize pannu, cancel pannu |

Also verify: the wake word "Hey Jarvis" fires and does not fire on a near miss; mute genuinely
stops capture; barge-in interrupts playback; a lost device is reported rather than silently
continued.

## 10. Real desktop and browser workflow tests

Desktop (requires the MFC runtime from `docs/CTRL01_MFC140U_DIAGNOSIS.md`):

1. Open a safe test application.
2. Start a scoped session naming that application and the `pointer`, `keyboard` and `text`
   categories.
3. Type, select, copy, paste and save into the approved workspace.
4. Record the file, its SHA-256, the focused control and the audit events.
5. Move the mouse during an action and confirm the action aborts (owner takeover).
6. Press emergency stop and confirm the session ends and held input is released.

Browser:

1. Run the Playwright fixture first.
2. Then one real site with an explicit approval, one submission and a verified result.
3. No MFA, no CAPTCHA, no payment and no protected surface.
4. Confirm an unapproved origin is refused at the policy layer.

## 11. What must not be done during the update

* Do not merge `dev/master-development` into `main`.
* Do not force-push or rewrite history.
* Do not touch the old `mihran94/JARVIS-AI` repository or its data.
* Do not build an EXE, APK or installer.
* Do not install software on the PC without the owner's explicit approval for that package.
* Do not enable a live provider, upload, broker or LAN exposure as part of the update.
