"""The honest capability report of the developer studio.

A capability that was never exercised must never be reported as working. These tests
pin the wording of the report: what is implemented, what needs an authorised provider
and what is deliberately disabled.
"""

from __future__ import annotations

from jarvis.devstudio import capability_report
from jarvis.devstudio.capability import build_capability_report
from jarvis.selfdev.isolation import LinuxNamespaceIsolation


def test_the_report_names_the_requirement():
    report = capability_report()
    assert report['package'] == 'devstudio'
    assert report['requirement'] == 'DEV-01'


def test_the_report_lists_every_capability():
    report = capability_report()
    capabilities = report['capabilities']
    for name in (
        'owner_approval_gate',
        'isolated_workspace',
        'branch_policy',
        'forbidden_path_policy',
        'apply_change',
        'sandboxed_tests',
        'evidence_bundle',
        'dependency_licence_delta',
        'rollback_plan',
        'independent_review',
        'merge',
        'deployment',
    ):
        assert name in capabilities, name
        assert capabilities[name]['status']
        assert capabilities[name]['detail']


def test_the_report_says_the_studio_never_merges_pushes_or_activates():
    report = capability_report()
    assert report['merges'] is False
    assert report['pushes'] is False
    assert report['activates'] is False
    assert report['capabilities']['merge']['status'] == 'disabled'
    assert report['capabilities']['deployment']['status'] == 'disabled'


def test_the_default_wiring_reports_no_ai_reviewer():
    report = capability_report()
    review = report['capabilities']['independent_review']
    assert review['status'] == 'not_authorised'
    assert 'AI reviewer' in review['detail']
    assert report['reviewers']


def test_the_default_wiring_reports_an_unverified_sandbox():
    report = capability_report()
    sandbox = report['capabilities']['sandboxed_tests']
    assert sandbox['status'] == 'not_verified'
    assert sandbox['backend'] == 'null'
    assert 'fail-closed' in sandbox['detail']


def test_a_configured_backend_is_reported_without_claiming_a_verified_run():
    report = build_capability_report(isolation=LinuxNamespaceIsolation())
    sandbox = report['capabilities']['sandboxed_tests']
    assert sandbox['backend'] == 'linux-namespace'
    assert sandbox['status'] == 'implemented'
    assert 'probed before every run' in sandbox['detail']


def test_the_providers_are_reported():
    report = capability_report()
    provider_ids = {item['provider_id'] for item in report['providers']}
    assert 'mock' in provider_ids
    assert 'minimax' in provider_ids
    for item in report['providers']:
        if item['provider_id'] in ('minimax', 'openai', 'gemini'):
            assert item['available'] is False
            assert item['status'] == 'not_authorised'


def test_the_report_never_contains_a_credential():
    import re

    report = capability_report()
    text = repr(report)
    for pattern in (r'sk-[A-Za-z0-9]{20,}', r'AIza[0-9A-Za-z_-]{20,}', r'(?i)bearer\s+[A-Za-z0-9._-]{12,}'):
        assert re.search(pattern, text) is None, pattern
