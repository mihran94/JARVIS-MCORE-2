"""The independent reviewer refuses what it must refuse.

Three refusals are proved here:

* a provider may not review a change it wrote;
* a review may not happen without an authorised provider;
* a review may not happen without a socket, so the default wiring stays offline.
"""

from __future__ import annotations

import socket

import pytest

from jarvis.selfdev.models import ChangeBundle, ProviderCapability, ProviderResponse
from jarvis.selfdev.reviewer import (
    MockReviewProvider,
    ReviewStatus,
    ReviewVerdict,
    build_review_providers,
    review_bundle,
    same_provider,
)

DIFF = """diff --git a/src/jarvis/demo/module.py b/src/jarvis/demo/module.py
new file mode 100644
--- /dev/null
+++ b/src/jarvis/demo/module.py
@@ -0,0 +1,2 @@
+\"\"\"A demo module.\"\"\"
+VALUE = 1
"""


def _bundle(provider_id: str = 'author-provider') -> ChangeBundle:
    return ChangeBundle(
        bundle_id='bdl_review',
        gap_id='gap_1',
        provider_id=provider_id,
        status='prepared',
        summary='demo',
        diff=DIFF,
        test_command='python -m pytest -q',
    )


def _refusing_provider(provider_id: str = 'author-provider') -> None:
    pytest.fail(f'{provider_id} wrote this change and may not review it')


# ------------------------------------------------------------- the same provider
def test_a_provider_may_not_review_its_own_change():
    result = review_bundle(
        _bundle(provider_id='mock'),
        reviewers={'mock': MockReviewProvider()},
        reviewer_provider_id='mock',
    )
    assert result.status is ReviewStatus.REFUSED
    assert result.verdict is None
    assert any('independent' in reason for reason in result.reasons)


def test_a_provider_id_that_differs_only_in_case_is_the_same_provider():
    result = review_bundle(
        _bundle(provider_id='mock'),
        reviewers={'MOCK': MockReviewProvider()},
        reviewer_provider_id='MOCK',
    )
    assert result.status is ReviewStatus.REFUSED


def test_the_same_provider_check_ignores_punctuation():
    assert same_provider('openai', 'OpenAI') is True
    assert same_provider('openai', ' open-ai ') is True
    assert same_provider('openai', 'minimax') is False


def test_the_author_provider_is_never_called():
    class _Author:
        provider_id = 'author-provider'

        def capability_status(self) -> ProviderCapability:
            return ProviderCapability(
                provider_id=self.provider_id,
                configured=True,
                available=True,
                status='ready',
                detail='the author',
            )

        def review(self, request, *, budget) -> ProviderResponse:
            _refusing_provider(self.provider_id)
            raise AssertionError('unreachable')

    result = review_bundle(
        _bundle(provider_id='author-provider'),
        reviewers={'author-provider': _Author()},
        reviewer_provider_id='author-provider',
    )
    assert result.status is ReviewStatus.REFUSED


# ---------------------------------------------------------------- no provider
def test_a_review_without_a_provider_is_not_authorised():
    result = review_bundle(_bundle())
    assert result.status is ReviewStatus.NOT_AUTHORISED
    assert result.verdict is None
    assert result.reasons


def test_an_unregistered_provider_is_not_authorised():
    result = review_bundle(
        _bundle(),
        reviewers=build_review_providers(),
        reviewer_provider_id='not-registered',
    )
    assert result.status is ReviewStatus.NOT_AUTHORISED
    assert result.verdict is None


def test_an_unauthorised_provider_is_not_used():
    result = review_bundle(
        _bundle(),
        reviewers=build_review_providers(),
        reviewer_provider_id='minimax',
    )
    assert result.status is ReviewStatus.NOT_AUTHORISED
    assert result.verdict is None
    assert any('not authorised' in reason or 'not available' in reason for reason in result.reasons)


def test_the_default_wiring_opens_no_socket(monkeypatch):
    """With the default wiring no socket may be opened at all."""

    def forbidden_socket(*args, **kwargs):
        raise AssertionError('the reviewer must not open a socket without an authorised provider')

    monkeypatch.setattr(socket, 'socket', forbidden_socket)
    result = review_bundle(
        _bundle(),
        reviewers=build_review_providers(),
        reviewer_provider_id='minimax',
    )
    assert result.status is ReviewStatus.NOT_AUTHORISED


def test_a_review_without_a_provider_opens_no_socket(monkeypatch):
    def forbidden_socket(*args, **kwargs):
        raise AssertionError('the reviewer must not open a socket without an authorised provider')

    monkeypatch.setattr(socket, 'socket', forbidden_socket)
    result = review_bundle(_bundle())
    assert result.status is ReviewStatus.NOT_AUTHORISED


# ------------------------------------------------------------------- the effects
def test_a_review_never_merges_pushes_or_activates():
    result = review_bundle(
        _bundle(provider_id='author-provider'),
        reviewers=build_review_providers(),
        reviewer_provider_id='mock-reviewer',
    )
    assert result.status is ReviewStatus.REVIEWED
    assert result.merged is False
    assert result.pushed is False
    assert result.activated is False


def test_the_verdict_is_typed():
    result = review_bundle(
        _bundle(provider_id='author-provider'),
        reviewers=build_review_providers(),
        reviewer_provider_id='mock-reviewer',
    )
    assert result.verdict in (ReviewVerdict.APPROVE, ReviewVerdict.REQUEST_CHANGES, ReviewVerdict.BLOCK)
    assert result.local_verdict in (ReviewVerdict.APPROVE, ReviewVerdict.REQUEST_CHANGES, ReviewVerdict.BLOCK)


def test_a_provider_that_fails_is_reported_as_an_error():
    class _Broken:
        provider_id = 'broken-reviewer'

        def capability_status(self) -> ProviderCapability:
            return ProviderCapability(
                provider_id=self.provider_id,
                configured=True,
                available=True,
                status='ready',
                detail='a broken provider',
            )

        def review(self, request, *, budget) -> ProviderResponse:
            return ProviderResponse(provider_id=self.provider_id, text='', error='the transport failed')

    result = review_bundle(
        _bundle(provider_id='author-provider'),
        reviewers={'broken-reviewer': _Broken()},
        reviewer_provider_id='broken-reviewer',
    )
    assert result.status is ReviewStatus.ERROR
    assert result.verdict is None
    assert any('failed' in reason for reason in result.reasons)


def test_the_known_providers_are_reported():
    from jarvis.selfdev.reviewer import reviewer_report

    report = {item['provider_id']: item for item in reviewer_report(build_review_providers())}
    assert report['mock-reviewer']['available'] is True
    for provider_id in ('minimax', 'openai', 'gemini'):
        assert report[provider_id]['available'] is False
        assert report[provider_id]['status'] == 'not_authorised'


def test_a_review_reply_is_never_executed():
    """A reply that looks like code is parsed as JSON, never run."""

    class _CodeReply:
        provider_id = 'code-reply-reviewer'

        def capability_status(self) -> ProviderCapability:
            return ProviderCapability(
                provider_id=self.provider_id,
                configured=True,
                available=True,
                status='ready',
                detail='a provider that answers with code',
            )

        def review(self, request, *, budget) -> ProviderResponse:
            return ProviderResponse(
                provider_id=self.provider_id,
                text='import os\nos.system("touch /tmp/pwned")',
            )

    result = review_bundle(
        _bundle(provider_id='author-provider'),
        reviewers={'code-reply-reviewer': _CodeReply()},
        reviewer_provider_id='code-reply-reviewer',
    )
    assert result.status is ReviewStatus.REVIEWED
    assert result.verdict is ReviewVerdict.REQUEST_CHANGES
    assert any(finding.code == 'unparsable_reviewer_reply' for finding in result.findings)
