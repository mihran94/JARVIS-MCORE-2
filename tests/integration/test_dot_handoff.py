"""Verify the owner-mediated Dot handoff through the real CLI."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from jarvis.app import App
from jarvis.missions import CheckpointStatus

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures' / 'dot'
LINK = 'https://chatgpt.com/c/9f1c2d3e-4b5a-6789-abcd-ef0123456789'


def cli(root: Path, *args: str, data: bytes = b'') -> subprocess.CompletedProcess:
    # The child interpreter needs the source root on its own path. The pytest process
    # gets it from the pytest ini option, which a subprocess does not inherit, so
    # without this the CLI cannot even be started outside CI.
    env = dict(os.environ)
    source_root = str(Path(__file__).resolve().parents[2] / 'src')
    env['PYTHONPATH'] = os.pathsep.join(
        [source_root, *([env['PYTHONPATH']] if env.get('PYTHONPATH') else [])]
    )
    return subprocess.run(
        [sys.executable, '-m', 'jarvis', '--root', str(root), *args],
        input=data, capture_output=True, timeout=15, check=False, env=env,
    )


def tiny_repo(tmp_path: Path) -> Path:
    """A throwaway repository, so a reviewed change never touches the real one."""
    repo = tmp_path / 'repo'
    (repo / 'src').mkdir(parents=True)
    (repo / 'src' / 'thing.py').write_text('VALUE = 1\n', encoding='utf-8')
    (repo / 'docs').mkdir()

    def git(*args: str) -> None:
        subprocess.run(['git', '-C', str(repo), *args], capture_output=True, check=True)

    git('init', '-b', 'main')
    git('config', 'user.email', 'owner@example.invalid')
    git('config', 'user.name', 'Owner')
    git('add', '-A')
    git('commit', '-m', 'base')
    return repo


def test_review_does_not_create_application_state_or_grant_approval(tmp_path: Path) -> None:
    root = tmp_path / 'unused'
    goal = 'கோப்பைச் சரிபார்'
    raw = json.dumps({'schema_version': 1, 'handoff_id': 'job-1', 'goal': goal}, ensure_ascii=False).encode()
    for _ in range(2):
        result = cli(root, 'handoff-preview', data=raw)
        assert result.returncode == 0, result.stderr
        preview = json.loads(result.stdout)
        assert preview['brief']['goal'] == goal
        assert preview['outcome'] == 'review_required'
        assert preview['received_sha256'] == hashlib.sha256(raw).hexdigest()
        # The brief is untrusted input that is only displayed.
        assert preview['trust'] == 'untrusted'
        assert preview['dispatched'] is preview['approval_granted'] is False
    assert not root.exists()


@pytest.mark.parametrize('raw', [
    b'',
    b'x' * 16385,
    b'\xff',
    b'{"schema_version":1,"handoff_id":"job","goal":"a","goal":"b"}',
    b'{"schema_version":true,"handoff_id":"job","goal":"a"}',
    b'{"schema_version":1,"handoff_id":"job","goal":"a","approved":true}',
    b'{"schema_version":1,"handoff_id":"../job","goal":"a"}',
    b'{"schema_version":1,"handoff_id":"job","goal":"\\ud800"}',
    b'{"schema_version":1,"handoff_id":"job","goal":" "}',
])
def test_bad_brief_refuses_without_touching_state(tmp_path: Path, raw: bytes) -> None:
    root = tmp_path / 'unused'
    result = cli(root, 'handoff-preview', data=raw)
    assert result.returncode == 1
    assert b'handoff_invalid' in result.stderr
    assert not result.stdout
    assert not root.exists()


def test_report_keeps_the_recorded_state_but_omits_private_text(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    with App.open(root) as app:
        mission = app.missions.create(goal='private goal', checkpoints=['private title'])
        app.missions.set_checkpoint(
            mission.mission_id,
            mission.checkpoints[0].checkpoint_id,
            status=CheckpointStatus.VERIFIED,
            evidence_count=3,
            detail='private detail',
        )
    result = cli(root, 'handoff-report', mission.mission_id)
    assert result.returncode == 0, result.stderr
    assert b'private' not in result.stdout
    assert json.loads(result.stdout) == {
        'schema_version': 1,
        'kind': 'recorded_mission_status',
        # The report claims a recorded state and nothing more.
        'verification': 'recorded_only',
        'mission_id': mission.mission_id,
        'plan_version': mission.plan_version,
        'mission_status': 'active',
        'execution_mode': 'tracking_only',
        'checkpoints': [{
            'step': mission.checkpoints[0].ordinal,
            'recorded_status': 'verified',
            'recorded_evidence_count': 3,
        }],
        'sent': False,
    }


def test_report_distinguishes_managed_verified_result(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    with App.open(root) as app:
        mission = app.missions.create(goal='Review machine state', checkpoints=['check my pc status'])
        result = app.mission_runner.advance(
            mission.mission_id, expected_version=1, checkpoint_id=mission.checkpoints[0].checkpoint_id,
        )
        assert result['outcome'] == 'completed'
    result = cli(root, 'handoff-report', mission.mission_id)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report['execution_mode'] == 'managed'
    assert report['mission_status'] == 'completed'
    assert report['checkpoints'][0]['recorded_status'] == 'verified'
    assert report['checkpoints'][0]['recorded_evidence_count'] > 0
    assert report['verification'] == 'recorded_only'
    assert b'Review machine state' not in result.stdout

def test_a_manually_recorded_verified_checkpoint_is_still_only_recorded(tmp_path: Path) -> None:
    """A tracking-only checkpoint typed by the owner is never reported as verified."""
    root = tmp_path / 'data'
    with App.open(root) as app:
        mission = app.missions.create(goal='private goal', checkpoints=['private title'])
        app.missions.set_checkpoint(
            mission.mission_id,
            mission.checkpoints[0].checkpoint_id,
            status=CheckpointStatus.VERIFIED,
            evidence_count=9,
            detail='typed in by the owner',
        )
    result = cli(root, 'handoff-report', mission.mission_id)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    # The recorded state may say verified, but nothing claims it was verified.
    assert report['checkpoints'][0]['recorded_status'] == 'verified'
    assert report['verification'] == 'recorded_only'
    assert report['execution_mode'] == 'tracking_only'
    assert b'typed in by the owner' not in result.stdout
    assert b'private' not in result.stdout


def test_the_preview_creates_no_state_in_an_existing_installation(tmp_path: Path) -> None:
    """A preview against a live data root writes no mission, task, action or approval."""
    root = tmp_path / 'data'
    with App.open(root) as app:
        before = {
            table: app.db.scalar(f'SELECT COUNT(*) FROM {table}') or 0
            for table in (
                'missions', 'mission_checkpoints', 'mission_execution', 'tasks',
                'actions', 'approvals', 'execution_results', 'evidence',
            )
        }
    raw = json.dumps({'schema_version': 1, 'handoff_id': 'no-state', 'goal': 'anything'}).encode()
    for _ in range(2):
        result = cli(root, 'handoff-preview', data=raw)
        assert result.returncode == 0, result.stderr
    with App.open(root) as app:
        after = {
            table: app.db.scalar(f'SELECT COUNT(*) FROM {table}') or 0
            for table in before
        }
    assert after == before


# --------------------------------------------------------------- the Dot handoff
def test_the_open_step_validates_the_link_and_opens_nothing(tmp_path: Path) -> None:
    root = tmp_path / 'unused'
    result = cli(root, 'dot-open', '--link', LINK, '--dry-run')
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload['destination']['url'] == LINK
    assert payload['destination']['conversation_id'] == '9f1c2d3e-4b5a-6789-abcd-ef0123456789'
    assert payload['opened'] is False
    assert payload['attempts'] == 0
    assert payload['sent'] is False
    assert payload['page_read'] is False
    # Nothing was created in the owner's installation.
    assert not root.exists()


def test_an_unusable_link_is_refused_without_creating_state(tmp_path: Path) -> None:
    root = tmp_path / 'unused'
    result = cli(root, 'dot-open', '--link', 'https://evil.example/c/abcdefgh', '--dry-run')
    assert result.returncode == 1
    assert b'dot_destination_host' in result.stderr
    assert not result.stdout
    assert not root.exists()


def test_a_pasted_reply_is_reviewed_shown_and_never_run(tmp_path: Path) -> None:
    repo = tiny_repo(tmp_path)
    dev = tmp_path / 'dev'
    reply = (FIXTURES / 'reply-patch.md').read_bytes()
    result = cli(
        tmp_path / 'data',
        'dot-reply', '--task', 'dot-demo',
        '--allowed', 'docs/',
        '--project-root', str(repo), '--dev-root', str(dev),
        data=reply,
    )
    assert result.returncode == 0, result.stderr
    review = json.loads(result.stdout)
    assert review['kind'] == 'patch_ready'
    assert 'docs/added.md' in review['changed_files']
    assert 'harmless' in review['diff']
    assert review['proposed_tests']
    assert all(proposed['auto_run'] is False for proposed in review['proposed_tests'])
    assert review['auto_run'] is False
    assert review['activated'] is False
    assert review['merged'] is False
    assert review['approval_hash']
    # The reviewed change lives in the throwaway worktree, not in the repository.
    assert not (repo / 'docs' / 'added.md').exists()
    assert (dev / 'dot-demo' / 'reports' / 'review.json').is_file()


def test_plain_advice_is_reviewed_and_nothing_is_prepared(tmp_path: Path) -> None:
    reply = (FIXTURES / 'reply-advice.txt').read_bytes()
    result = cli(tmp_path / 'data', 'dot-reply', '--task', 'dot-advice', data=reply)
    assert result.returncode == 0, result.stderr
    review = json.loads(result.stdout)
    assert review['kind'] == 'advice'
    assert 'extracting the counter' in review['text']
    assert review['diff'] == ''
    assert review['worktree'] == ''
    assert review['proposed_tests'] == []


def test_the_run_step_needs_the_approval_of_the_exact_diff(tmp_path: Path) -> None:
    repo = tiny_repo(tmp_path)
    dev = tmp_path / 'dev'
    reply = (FIXTURES / 'reply-patch.md').read_bytes()
    prepared = cli(
        tmp_path / 'data',
        'dot-reply', '--task', 'dot-demo',
        '--allowed', 'docs/',
        '--project-root', str(repo), '--dev-root', str(dev),
        data=reply,
    )
    assert prepared.returncode == 0, prepared.stderr
    approval = json.loads(prepared.stdout)['approval_hash']

    refused = cli(tmp_path / 'data', 'dot-run', '--task', 'dot-demo', '--dev-root', str(dev),
                 '--approval', '0' * 64)
    assert refused.returncode == 1
    assert b'dot_run_hash_mismatch' in refused.stderr

    # The right hash reaches the sandbox, which refuses because it has not proved
    # its isolation. The refusal is reported as a refusal.
    outcome = cli(tmp_path / 'data', 'dot-run', '--task', 'dot-demo', '--dev-root', str(dev),
                  '--approval', approval)
    assert outcome.returncode == 1
    payload = json.loads(outcome.stdout)
    assert payload['executed'] is False
    assert payload['isolation_ok'] is False
    assert payload['retried'] is False
    assert payload['replayed'] is False
    assert payload['activated'] is False
    assert payload['merged'] is False


def test_the_fallback_lists_the_configured_alternatives(tmp_path: Path) -> None:
    result = cli(
        tmp_path / 'unused', 'dot-fallback',
        '--current', 'gemini_live',
        '--reason', 'the clarification was not answered',
        '--request', 'summarise the plan',
    )
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    by_id = {item['provider_id']: item for item in plan['alternatives']}
    assert 'ollama-local' in by_id
    assert 'gemini_live' in by_id
    assert 'openai' in by_id
    # A quota this client cannot see stays unknown.
    assert by_id['openai']['quota'] == 'unknown'
    assert plan['quota_unknown'] is True
    # A paid provider needs its own permission.
    assert by_id['openai']['paid'] is True
    assert by_id['openai']['paid_permission_required'] is True
    assert by_id['ollama-local']['paid'] is False
    # Every alternative shows its exact destination and the sanitised request.
    assert by_id['ollama-local']['destination'] == 'http://127.0.0.1:11434'
    assert by_id['openai']['request_preview'] == 'summarise the plan'
    assert all(item['requires_owner_approval'] for item in plan['alternatives'])


def test_a_reported_limit_stops_the_run(tmp_path: Path) -> None:
    result = cli(
        tmp_path / 'unused', 'dot-fallback',
        '--current', 'gemini_live',
        '--reason', 'the provider reported a limit',
        '--limit-reported',
    )
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    assert plan['limit_reported'] is True
    assert plan['stopped'] is True


def test_switching_needs_the_approval_of_the_exact_preview(tmp_path: Path) -> None:
    plan_path = tmp_path / 'plan.json'
    planned = cli(tmp_path / 'unused', 'dot-fallback', '--out', str(plan_path))
    assert planned.returncode == 0, planned.stderr
    plan = json.loads(planned.stdout)

    wrong = cli(
        tmp_path / 'unused', 'dot-approve', '--plan', str(plan_path),
        '--provider', 'openai', '--approval', '0' * 64,
    )
    assert wrong.returncode == 1
    assert b'fallback_hash_mismatch' in wrong.stderr

    # The right hash still needs a separate permission for a paid provider.
    paid = cli(
        tmp_path / 'unused', 'dot-approve', '--plan', str(plan_path),
        '--provider', 'openai', '--approval', plan['preview_sha256'],
    )
    assert paid.returncode == 1
    assert b'fallback_paid_permission_required' in paid.stderr
