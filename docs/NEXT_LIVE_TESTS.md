# Next live tests, in roadmap order

**Date:** 2026-12-05. **Branch:** `dev/windows-job-limit-abi` (PR #2).

Every item below is **implemented and fixture-tested** but has never touched a live service,
a live device or the owner's desktop. Nothing here runs until the owner performs the stated
action. **No credential is ever pasted into chat, source, a URL or a log** — credentials are
entered locally, into the credential store, by the owner.

The order matters: each step depends on the one before it.

---

## 0. Prerequisite — CI and the Windows PC

| What | Owner action | Why it is first |
|---|---|---|
| Windows CI green | **One test still fails on both Windows legs.** `test_the_windows_backend_runs_an_allowlisted_command_inside_the_sandbox` asserts a *verified* Windows isolation, and the sandboxed child cannot load the interpreter, so the backend reports itself unverified and nothing runs. Everything else is green: HUD, Ubuntu 3.12 and 3.13, the secret scan, and 1996 passed on each Windows leg | The launcher will not rewrite the host's access-control lists, so the container has no access to the interpreter. That is a decision for the owner, not a defect to patch around |
| The Windows sandbox decision | **Choose one:** a self-contained runtime copy the container can already traverse, an owner-approved install-time access grant, or a launcher with a watchdog that revokes the grant if it is killed | Until one is chosen, generated code stays blocked on Windows and the Windows sandbox stays unverified. This is the one item that blocks the core |
| Windows PC update | Follow `docs/PC_UPDATE_PREPARATION.md` and authorise it | Every live test below runs on the owner's machine |

---

## 1. One authorised AI / voice provider with an owner-set spending cap

**Ready now.** The transports exist (`src/jarvis/voice/transports/`), the credential store
exists, the cost guard exists, and the default wiring opens no socket.

Owner actions, in this order:

1. Choose **exactly one** provider and a monthly spending cap.
2. Create the credential in the provider's own console.
3. Enter it **locally** in the credential store — never in chat, never in source, never in a URL.
4. Start JARVIS and confirm the HUD reports the provider as authorised and the cap as set.
5. Say one sentence and confirm a real round trip. Record the request id, model, usage and cost.

What must be observed, and what must not:

* the capability report says `live_tested` only after a real vendor `setupComplete`;
* the audit log and the HUD never contain the credential;
* the cost guard refuses a call that would exceed the cap.

---

## 2. Tamil, Tanglish, English and French voice acceptance

**Ready once step 1 has passed.** At least ten representative commands per language; record the
recognised text, the detected language, the planned intent, and whether any unauthorised side
effect occurred. The command sets are listed in `docs/PC_UPDATE_PREPARATION.md` section 9.

Also verify: the wake word fires and does not fire on a near miss; mute genuinely stops capture;
barge-in interrupts playback; a lost device is reported rather than silently continued.

**Owner action:** speak the commands. Nothing else is required from the owner.

---

## 3. Scoped Windows mouse and keyboard, and one browser workflow

**Blocked on one owner decision.** Two independent gates:

1. **The MFC runtime.** `import pywinauto` fails because `win32ui.pyd` links against
   `mfc140u.dll`. The exact, reversible fix — official Microsoft permalinks, signature check,
   install, verification and uninstall — is in `docs/CTRL01_MFC140U_DIAGNOSIS.md`.
   **Owner action: approve the install.** Nothing has been installed.
2. **The workflow itself.** Start a scoped control session naming one safe test application and
   the `pointer`, `keyboard` and `text` categories; type, select, copy, paste and save into the
   approved workspace; record the file and its SHA-256; prove manual takeover aborts an action;
   prove emergency stop releases held input.

Then one browser workflow: the Playwright fixture first, then one real site with an explicit
approval, one submission and a verified result. No MFA, CAPTCHA, payment or protected surface.

Until both gates pass, no application may be reported `supported` in the compatibility matrix —
and none is.

---

## 4. Google integrations

**Ready once the owner points the transport at an existing OAuth client. No new Google Cloud
project is needed.** The OAuth flow (PKCE, loopback redirect, single-use state, minimum scopes,
refresh and forget) and the Calendar, Tasks, Drive, Gmail, weather and news transports are
implemented and tested against injected HTTP.

**The existing setup can be reused.** What the transport actually requires of an OAuth client:

| Requirement | Detail |
|---|---|
| Client id | Any OAuth client id from an existing project. A **new project is not required**. |
| Client secret | **Optional.** A *Desktop app* client has none and is now supported: the flow is a PKCE public-client flow, and the secret field is omitted from the token request when there is none. A *Web application* client keeps working, and its secret is sent only in the token request body, never in a URL. |
| Redirect URI | The listener binds `127.0.0.1` on an ephemeral port and serves the path `/oauth2callback`, so the redirect URI is `http://127.0.0.1:<port>/oauth2callback`. Register `http://127.0.0.1/oauth2callback` (Google matches the path and ignores the port for a loopback address). |
| Enabled APIs | In the **existing** project: Google Calendar API, Google Tasks API, Google Drive API and the Gmail API. |
| Scopes | Only the minimum are ever requested: `calendar.readonly`, `tasks.readonly`, `drive.readonly` and `gmail.compose`. A scope outside that catalogue is refused before a request is built. |
| Credentials | Entered **locally** by the owner. Never in chat, never in source, never in a URL, never in a log. |

Owner actions:

1. Open the **existing** Google Cloud project → *APIs & Services* → *Credentials*, and check
   that an OAuth client already exists. If there is none, create one **inside that project**
   (type *Desktop app* or *Web application*) — this is a new *client*, not a new *project*.
2. Add the loopback redirect URI `http://127.0.0.1/oauth2callback` to that client.
3. Enable the four APIs listed above in that project, if they are not enabled already.
4. Enter the client id (and the secret, if the client has one) **locally**, and set the explicit
   authorisation flag.
5. Authorise the scopes the owner wants. Gmail requests `gmail.compose` only — there is no send
   capability anywhere in the tree, and a test reads the source to prove it.
6. Confirm the briefing names a source that is not configured instead of looking like a quiet day.

Note: a testing-mode grant expires after about seven days. The transport reports
`google_grant_ended` and forgets the grant rather than failing silently.

---

## 5. One separately approved private YouTube upload

**Ready only after step 4's Google setup and an explicit YouTube authorisation.** The workflow
runs Research → Script → Storyboard → Voiceover → Video → Editing → Thumbnail → SEO → Quality
verification → Owner approval, and the upload transport can express **private** visibility only.

Owner actions:

1. Authorise the YouTube Data API token locally.
2. Review the prepared bundle.
3. Issue the single-use publish token.

**Publishing is impossible without that token**; the transport itself refuses an upload that
does not carry a consumed, approved owner-approval record. Never publish automatically.

---

## 6. Self-development with a real provider

**Ready once step 1 has passed and isolation is verified on the target platform.**

Owner actions:

1. Authorise a provider for self-development (it may be the same one as step 1).
2. Run one `SelfDevPipeline.run(provider_id='<provider>')` and record the real request id, model,
   usage and cost.
3. Review the produced diff, the test results, the secret scan and the rollback plan.

Constraints that do not change: generated code runs **only** inside a backend whose probe
demonstrated isolation; the Linux backend is verified, the Windows AppContainer backend is
implemented but **not yet verified on a Windows runner**; nothing is ever merged, pushed or
activated by the engine.

---

## What is deliberately not in this list

* Real-money trading or payments — there is no live broker path at all.
* Public or LAN exposure of any service — the bind policy refuses it without a recorded
  owner authorisation, and a tunnel is refused outright.
* Model downloads — never automatic.
* An EXE, APK or installer.
* A merge to `main`.
