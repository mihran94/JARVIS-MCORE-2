#!/usr/bin/env python3
"""The owner's live test for the verified Notepad save.

Run it from a checkout of the exact revision, in a normal (non-elevated) Windows CMD:

    notepad_save_live_test.cmd

It installs nothing, downloads nothing, changes no PC setting and touches no file
outside its own data root. It never sends a keystroke to an application that was not
reviewed, and it never types into a window it has not verified.

The run asks the owner to approve every step by typing 'approve'. There is no flag
that skips the approval: it is the point of the test.

The run has five parts:

1. the preflight: the Windows input runtime, the adapter and the approved workspace;
2. the approval-bound launch of the system Notepad, and the observation of the new
   window that belongs to the launched process;
3. the approval-bound typing of a UTF-8 test string and the save to a fresh file in
   the approved test workspace;
4. the independent comparison of the saved bytes with the expected content;
5. the emergency-stop check: after the stop, no new action may even be created.

Every part that could not run is reported as NOT RUN with its reason. A live row is
never claimed without evidence.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any

#: The string that is typed. It is deliberately not ASCII: a keyboard cannot type a
#: Tamil letter, an em dash or an emoji, so this proves the exact UTF-8 bytes travel.
DEFAULT_TEXT = 'JARVIS M-CORE 2.0 — தமிழ் ✓ \U0001f680'

#: The categories the control session must cover for this test.
SESSION_CATEGORIES = ('window', 'keyboard', 'text')


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _default_root() -> Path:
    base = os.getenv('LOCALAPPDATA') if os.name == 'nt' else None
    return Path(base or Path.home() / '.local' / 'share') / 'JarvisMCore2-NotepadLiveTest'


def _heading(title: str) -> None:
    print()
    print(f'== {title} ==')


def _ask_owner(question: str) -> bool:
    """The owner's own approval, asked for every step.

    There is no flag that skips this. The approval is the point of the test, so it
    cannot be handed to a script, a pipeline or a default.
    """
    try:
        answer = input(f'{question} [type approve]: ').strip().casefold()
    except EOFError:
        answer = ''
    return answer == 'approve'


def _action_line(action: dict[str, Any]) -> str:
    return f"{action['tool_id']} (risk {action['risk']}, action {action['action_id']})"


def main() -> int:
    parser = argparse.ArgumentParser(description='Run the verified Notepad save live test.')
    parser.add_argument(
        '--root',
        default=None,
        help='the data root for this live test (default: a dedicated NotepadLiveTest root)',
    )
    parser.add_argument('--text', default=DEFAULT_TEXT, help='the UTF-8 test string to type')
    args = parser.parse_args()

    repo = _repo_root()
    sys.path.insert(0, str(repo / 'src'))

    from jarvis.app import App
    from jarvis.core.errors import Refused

    root = Path(args.root) if args.root else _default_root()
    failures = 0

    with App.open(root) as app:
        # ------------------------------------------------------------- preflight
        _heading('Preflight')
        print(f'revision       : {_revision(repo)}')
        print(f'python         : {sys.executable}')
        print(f'platform       : {sys.platform}')
        print(f'data root      : {app.root}')
        print(f'workspace      : {app.workspace}')
        print(f'test workspace : {app.workspace / "notepad-live"}')

        adapter = app.control.adapters().get('windows')
        if adapter is None:
            print('NOT RUN: no windows adapter is registered on this platform.')
            return 2
        status = adapter.capability_status()
        print(f'input runtime  : available={status.available}')
        print(f'input detail   : {status.detail}')
        print(f'input features : {status.features}')
        if not status.available:
            print()
            print('NOT RUN: the Windows input runtime is unavailable, so no keystroke can be sent.')
            print('Nothing was installed. The exact, reversible fix is in')
            print('docs/CTRL01_MFC140U_DIAGNOSIS.md, and it is the owner decision to apply it.')
            return 2

        # --------------------------------------------------------------- session
        _heading('Control session')
        app.control.sessions.start(
            allowed_apps=('notepad',),
            allowed_categories=SESSION_CATEGORIES,
        )
        print(f'session        : {app.control.sessions.current().session_id}')
        print(f'categories     : {", ".join(SESSION_CATEGORIES)}')

        # ------------------------------------------------------- open and observe
        _heading('Step 1 - open Notepad (approval required)')
        opened = app.orchestrator.submit_typed_action(
            tool_id='control.app_open', typed_args={'app_id': 'notepad'}
        )
        action = opened['actions'][0]
        print(f'pending        : {_action_line(action)}')
        if not _ask_owner('Approve opening the system Notepad'):
            print('NOT RUN: the launch was not approved, so nothing was opened.')
            return 3
        app.orchestrator.approve_action(action['action_id'], action['action_hash'])
        result = app.orchestrator.run(opened['task']['task_id'])
        status_line = result['actions'][0]['status']
        print(f'result         : {status_line}')
        if status_line != 'succeeded':
            print(f"error          : {result['actions'][0]['result']['error_code']}")
            print('NOT RUN: no verified Notepad window, so nothing was typed.')
            print('Do not retry blindly: inspect the window first.')
            return 4
        target = result['actions'][0]['result']['output']['target']
        print(f'verified window: pid={target["pid"]} hwnd={target["hwnd"]}')
        print(f'window title   : {target["window_title"]}')

        # ------------------------------------------------------ type, save, verify
        _heading('Step 2 - type the UTF-8 string and save it (approval required)')
        name = f'notepad-live-{time.strftime("%Y%m%d-%H%M%S")}'
        destination = app.workspace / 'notepad-live' / f'{name}.txt'
        print(f'destination    : {destination}')
        print(f'text           : {args.text!r}')
        pending = app.orchestrator.submit_typed_action(
            tool_id='control.notepad_save',
            typed_args={
                'target': target,
                'text': args.text,
                'destination': str(destination),
                'adapter_id': 'windows',
            },
        )
        action = pending['actions'][0]
        print(f'pending        : {_action_line(action)}')
        if not _ask_owner('Approve typing the string and saving it'):
            print('NOT RUN: the save was not approved, so nothing was typed.')
            return 5
        app.orchestrator.approve_action(action['action_id'], action['action_hash'])
        result = app.orchestrator.run(pending['task']['task_id'])
        record = result['actions'][0]
        print(f'result         : {record["status"]}')
        print(f'error          : {record["result"]["error_code"]}')
        output = record['result'].get('output') or {}
        if output:
            print(f'adapter        : {output.get("adapter_id")}')
            print(f'evidence kind  : {output.get("evidence_kind")}')
            print(f'saved path     : {output.get("path")}')
            comparison = output.get('comparison') or {}
            print(f'exact bytes    : {comparison.get("exact")}')
            print(f'content match  : {comparison.get("content")}')
            print(f'byte-order mark: {comparison.get("had_bom")}')
            print(f'CRLF endings   : {comparison.get("used_crlf")}')
            print(f'saved bytes    : {comparison.get("saved_bytes")}')
            print(f'saved sha256   : {comparison.get("saved_sha256")}')
            print(f'expected sha256: {comparison.get("expected_sha256")}')
            print(f'detail         : {comparison.get("detail")}')
        if record['status'] != 'succeeded':
            failures += 1
            print('The save did not verify. The file, if any, was left in place for inspection.')
        elif destination.exists():
            print(f'on disk        : {destination.stat().st_size} bytes')
        else:
            failures += 1
            print('FAIL: the action succeeded but the file is not on disk.')

        # ---------------------------------------------------------- the stop check
        _heading('Step 3 - the emergency stop')
        app.orchestrator.emergency_stop(actor='owner-live-test')
        print('stop           : engaged')
        try:
            blocked = app.orchestrator.submit_typed_action(
                tool_id='control.notepad_save',
                typed_args={
                    'target': target,
                    'text': args.text,
                    'destination': str(app.workspace / 'notepad-live' / 'after-stop.txt'),
                    'adapter_id': 'windows',
                },
            )
        except Refused as exc:
            blocked = None
            print(f'PASS           : no new action was created after the stop ({exc}).')
        if blocked is not None:
            if blocked['task']['status'] in ('BLOCKED', 'CANCELLED'):
                print('PASS           : no new action was created after the stop.')
            else:
                failures += 1
                print(
                    f"FAIL           : a new action was created after the stop "
                    f"({blocked['task']['status']})."
                )

    _heading('Summary')
    if failures:
        print(f'{failures} check(s) did not pass. Read the NOT RUN and FAIL lines above.')
        return 1
    print('Every check passed on this machine, with this revision.')
    return 0


def _revision(repo: Path) -> str:
    import subprocess

    try:
        out = subprocess.run(
            ['git', 'rev-parse', 'HEAD'],
            cwd=str(repo),
            capture_output=True,
            text=True,
            check=False,
        )
        return out.stdout.strip() or 'unknown'
    except Exception:
        return 'unknown'


if __name__ == '__main__':
    raise SystemExit(main())
