"""A harmless end-to-end demonstration of the owner-mediated Dot handoff.

Everything happens in a throwaway temporary directory, against a throwaway Git
repository. The script:

* builds the sanitised draft the owner would paste,
* "opens" the one link through a stub, so no browser is launched,
* reviews a fixture reply as untrusted advice in a throwaway worktree,
* asks the sandbox to run the proposed tests and reports whatever it really answers,
* lists the configured provider alternatives, including a fixture that reports a limit.

It opens no browser, contacts no provider, spends nothing, listens on no port and does
not touch the running installation or the owner's data root.

Usage:
    python scripts/dot_demo.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / 'src'))

from jarvis.dot import DotHandoffService  # noqa: E402

FIXTURES = PROJECT_ROOT / 'tests' / 'fixtures' / 'dot'

#: A fake private chat address. It is never resolved and never fetched.
LINK = 'https://chatgpt.com/c/9f1c2d3e-4b5a-6789-abcd-ef0123456789'

#: A recorded mission status, in the shape the existing handoff report produces.
REPORT = {
    'mission_id': 'msn-demo',
    'plan_version': 1,
    'mission_status': 'active',
    'execution_mode': 'tracking_only',
    'checkpoints': [{'step': 1, 'recorded_status': 'recorded', 'recorded_evidence_count': 0}],
}


def _git(repo: Path, *args: str) -> None:
    subprocess.run(['git', '-C', str(repo), *args], capture_output=True, check=True)


def _throwaway_repo(root: Path) -> Path:
    """A tiny repository with one commit, so a worktree can be created from it."""
    repo = root / 'repo'
    (repo / 'src').mkdir(parents=True)
    (repo / 'src' / 'thing.py').write_text('VALUE = 1\n', encoding='utf-8')
    (repo / 'docs').mkdir()
    _git(repo, 'init', '-b', 'main')
    _git(repo, 'config', 'user.email', 'demo@example.invalid')
    _git(repo, 'config', 'user.name', 'Demo')
    _git(repo, 'add', '-A')
    _git(repo, 'commit', '-m', 'base')
    return repo


def _show(title: str, payload: object) -> None:
    print(f'\n=== {title} ===')
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def main() -> int:
    with tempfile.TemporaryDirectory(prefix='jarvis-dot-demo-') as storage:
        root = Path(storage)
        repo = _throwaway_repo(root)
        dev_root = root / 'selfdev'

        opened: list[str] = []
        service = DotHandoffService(
            # A stub, so the demonstration never launches a browser.
            opener=lambda url: bool(opened.append(url)) or True,
        )

        brief = json.loads((FIXTURES / 'brief.json').read_text(encoding='utf-8'))
        draft = service.preview(
            link=LINK,
            goal=brief['goal'],
            report=REPORT,
            handoff_id=brief['handoff_id'],
        )
        _show('1. the sanitised draft the owner pastes', draft.model_dump(mode='json'))

        outcome = service.open_destination(link=LINK)
        _show('2. the one link, handed to the owner browser', outcome.model_dump(mode='json'))
        print(f'\n(stub opener received: {opened})')
        print('JARVIS never fetched this page and never read the conversation.')

        reply = (FIXTURES / 'reply-patch.md').read_text(encoding='utf-8')
        review = service.review(
            text=reply,
            handoff_id=brief['handoff_id'],
            allowed_paths=['docs/'],
            project_root=repo,
            dev_root=dev_root,
            task_id='dot-demo',
        )
        _show('3. the pasted reply, reviewed as untrusted advice', review.model_dump(mode='json'))
        print('\nThe tests above are proposed. None of them ran.')

        run = service.run_tests(
            review=review,
            owner_approved=True,
            approval_hash=review.approval_hash,
        )
        _show('4. the owner-approved run, in the sandbox', run.model_dump(mode='json'))
        print(f'\nRollback:\n{review.rollback_plan}')

        def status(provider_id: str) -> dict[str, object]:
            if provider_id == 'ollama-local':
                return {'configured': True, 'available': True, 'healthy': True, 'detail': 'model installed'}
            if provider_id == 'gemini_live':
                # A fixture that stands in for a limit reported through a supported
                # connection. No provider is contacted to produce it.
                return {
                    'configured': True,
                    'available': True,
                    'healthy': True,
                    'detail': 'the free tier reported a limit',
                    'quota': 'limit_reported',
                }
            return {}

        plan = service.fallback(
            reason='the clarification was not answered',
            current_provider_id='gemini_live',
            request_text='suggest one improvement to the mission tracker',
            limit_reported=True,
            status_lookup=status,
        )
        _show('5. the configured alternatives, with the exact destination', plan.model_dump(mode='json'))

    print('\nNothing was sent, nothing was run, nothing was merged and nothing was paid for.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
