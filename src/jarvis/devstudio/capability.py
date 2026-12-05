"""The honest capability report of the developer studio.

A capability that was never exercised is never reported as working. The report says
what the studio can do with its default wiring, what it can do only when the owner
authorises a provider, and what it deliberately never does.
"""

from __future__ import annotations

from typing import Any

from ..selfdev.isolation import IsolationBackend
from ..selfdev.providers import SelfDevProvider, provider_report
from ..selfdev.reviewer import ReviewProvider, reviewer_report


def build_capability_report(
    *,
    providers: dict[str, SelfDevProvider] | None = None,
    reviewers: dict[str, ReviewProvider] | None = None,
    isolation: IsolationBackend | None = None,
) -> dict[str, Any]:
    """The per-capability status of the studio."""
    providers = providers or {}
    reviewers = reviewers or {}
    backend_id = isolation.backend_id if isolation is not None else 'null'

    available_reviewers = [
        provider_id
        for provider_id, provider in reviewers.items()
        if provider.capability_status().available
    ]
    remote_reviewers = [
        provider_id
        for provider_id in available_reviewers
        if reviewers[provider_id].capability_status().transport != 'local'
    ]
    if remote_reviewers:
        review_status = 'ready'
        review_detail = (
            f'an authorised non-local reviewer is available: {", ".join(sorted(remote_reviewers))}'
        )
    elif available_reviewers:
        review_status = 'not_authorised'
        review_detail = (
            'only the deterministic local stand-in is available; no authorised AI reviewer '
            'has ever reviewed a change, so an AI review is not verified'
        )
    else:
        review_status = 'not_authorised'
        review_detail = 'no reviewer provider is available, so a review cannot be performed'

    if backend_id == 'null':
        sandbox_status = 'not_verified'
        sandbox_detail = (
            'no isolation backend is configured, so the fail-closed default refuses to run '
            'the test command and no test evidence can be produced'
        )
    else:
        sandbox_status = 'implemented'
        sandbox_detail = (
            f'the {backend_id} backend is configured; it is probed before every run and a '
            'run is refused unless the probe verifies the isolation'
        )

    return {
        'package': 'devstudio',
        'requirement': 'DEV-01',
        'phase': 5,
        'status': 'implemented',
        'capabilities': {
            'owner_approval_gate': {
                'status': 'implemented',
                'detail': (
                    'a task without a live, task-bound owner approval is refused before '
                    'anything is written'
                ),
            },
            'isolated_workspace': {
                'status': 'implemented',
                'detail': 'a linked git worktree outside the running source tree',
            },
            'branch_policy': {
                'status': 'implemented',
                'detail': 'the work happens on a new branch; main and the runtime branch are refused',
            },
            'forbidden_path_policy': {
                'status': 'implemented',
                'detail': (
                    'policy, approvals, audit, sandbox, credentials, the emergency stop and '
                    'deployment code are refused'
                ),
            },
            'apply_change': {
                'status': 'implemented',
                'detail': 'the existing sanitiser and patch applier are reused, not replaced',
            },
            'sandboxed_tests': {
                'status': sandbox_status,
                'detail': sandbox_detail,
                'backend': backend_id,
            },
            'evidence_bundle': {
                'status': 'implemented',
                'detail': 'diff, test results, secret scan, dependency and licence delta, rollback plan',
            },
            'dependency_licence_delta': {
                'status': 'implemented',
                'detail': 'the dependency declarations are compared offline; licences are never guessed',
            },
            'rollback_plan': {
                'status': 'implemented',
                'detail': 'the worktree is disposable, so removing it is the rollback',
            },
            'independent_review': {
                'status': review_status,
                'detail': review_detail,
                'available_reviewers': sorted(available_reviewers),
            },
            'merge': {
                'status': 'disabled',
                'detail': 'the studio never merges, pushes or activates anything',
            },
            'deployment': {
                'status': 'disabled',
                'detail': 'the studio never deploys and never touches the deployment pipeline',
            },
        },
        'providers': provider_report(providers),
        'reviewers': reviewer_report(reviewers),
        'merges': False,
        'pushes': False,
        'activates': False,
        'notes': [
            'The studio prepares a change for the owner; the owner decides what happens to it.',
            'A test run is only evidence when a backend has demonstrated its isolation.',
            'No authorised AI reviewer has ever been exercised against a real change.',
        ],
    }
