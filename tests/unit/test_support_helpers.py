"""The test-support helpers must work, and must explain themselves when they cannot."""

from __future__ import annotations

import subprocess

import pytest

from support import run_python


def test_a_snippet_runs_in_a_fresh_interpreter() -> None:
    completed = run_python('print(6 * 7)')

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == '42'


def test_a_failing_snippet_reports_its_own_output() -> None:
    completed = run_python('raise SystemExit(3)')

    assert completed.returncode == 3


def test_every_attempt_is_reported_when_no_interpreter_can_be_started(monkeypatch) -> None:
    attempts: list[list[str]] = []

    def refuse(command, **kwargs):
        attempts.append(list(command))
        raise PermissionError(5, 'Access is denied')

    monkeypatch.setattr(subprocess, 'run', refuse)

    with pytest.raises(AssertionError) as caught:
        run_python('print(1)')

    message = str(caught.value)
    assert 'PermissionError' in message
    assert 'Access is denied' in message
    assert message.count('Access is denied') == len(attempts)
    assert len(attempts) >= 2
