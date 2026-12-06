"""The optional local model runtime: loopback only, opt-in, never an unapproved model."""

from __future__ import annotations

from typing import Any

import pytest

from jarvis.core.errors import Refused
from jarvis.offline import OllamaAdapter, assert_loopback_host


class FakeTransport:
    """A loopback transport stand-in. It records every call and never opens a socket."""

    def __init__(self, *, models: tuple[str, ...] = (), error: Exception | None = None) -> None:
        self.models = list(models)
        self.error = error
        self.calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def call(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        self.calls.append((method, path, payload))
        if self.error is not None:
            raise self.error
        if path == '/api/tags':
            return {'models': [{'name': name} for name in self.models]}
        if path == '/api/generate':
            return {'response': 'the answer from the local model'}
        if path == '/api/pull':
            return {'status': 'success'}
        return {}


def test_disabled_adapter_never_touches_the_transport() -> None:
    transport = FakeTransport(models=('llama3',))
    adapter = OllamaAdapter(enabled=False, transport=transport)

    status = adapter.status()

    assert status['status'] == 'disabled'
    assert status['available'] is False
    assert transport.calls == []


def test_absent_runtime_is_reported_as_unavailable() -> None:
    transport = FakeTransport(error=ConnectionError('connection refused'))
    adapter = OllamaAdapter(enabled=True, transport=transport)

    status = adapter.status()

    assert status['status'] == 'unavailable'
    assert status['available'] is False
    assert 'did not answer' in status['detail']


def test_present_runtime_is_reported_as_available() -> None:
    transport = FakeTransport(models=('llama3:8b',))
    adapter = OllamaAdapter(enabled=True, transport=transport)

    status = adapter.status()

    assert status['status'] == 'available'
    assert status['models'] == ['llama3:8b']


def test_a_non_loopback_host_is_refused() -> None:
    with pytest.raises(Refused) as info:
        OllamaAdapter(host='192.168.1.10')

    assert 'loopback' in info.value.message


def test_loopback_helper_accepts_only_loopback_hosts() -> None:
    assert assert_loopback_host('127.0.0.1') == '127.0.0.1'
    assert assert_loopback_host('localhost') == 'localhost'
    with pytest.raises(Refused):
        assert_loopback_host('example.invalid')


def test_an_unapproved_model_is_never_downloaded() -> None:
    transport = FakeTransport(models=())
    adapter = OllamaAdapter(enabled=True, transport=transport, approved_models=frozenset({'approved:1b'}))

    with pytest.raises(Refused) as info:
        adapter.ensure_model('sneaky:70b')

    assert info.value.code == 'refused'
    assert 'not on the owner approved list' in info.value.message
    assert transport.calls == []


def test_an_approved_model_is_not_downloaded_without_permission() -> None:
    transport = FakeTransport(models=())
    adapter = OllamaAdapter(enabled=True, transport=transport, approved_models=frozenset({'approved:1b'}))

    with pytest.raises(Refused) as info:
        adapter.ensure_model('approved:1b')

    assert 'downloads are not allowed' in info.value.message
    assert ('POST', '/api/pull', {'name': 'approved:1b', 'stream': False}) not in transport.calls


def test_an_approved_model_may_be_pulled_when_the_owner_allows_downloads() -> None:
    transport = FakeTransport(models=())
    adapter = OllamaAdapter(
        enabled=True,
        transport=transport,
        approved_models=frozenset({'approved:1b'}),
        allow_download=True,
    )

    result = adapter.ensure_model('approved:1b')

    assert result == {'model': 'approved:1b', 'status': 'downloaded', 'downloaded': True}
    assert transport.calls[-1][0] == 'POST'
    assert transport.calls[-1][1] == '/api/pull'


def test_an_already_present_model_is_not_downloaded_again() -> None:
    transport = FakeTransport(models=('approved:1b',))
    adapter = OllamaAdapter(enabled=True, transport=transport, approved_models=frozenset({'approved:1b'}))

    result = adapter.ensure_model('approved:1b')

    assert result['status'] == 'present'
    assert result['downloaded'] is False
    assert all(call[1] != '/api/pull' for call in transport.calls)


def test_generation_refuses_an_unapproved_model() -> None:
    transport = FakeTransport(models=('other:1b',))
    adapter = OllamaAdapter(enabled=True, transport=transport, approved_models=frozenset({'approved:1b'}))

    with pytest.raises(Refused) as info:
        adapter.generate('other:1b', 'hello')

    assert 'not on the owner approved list' in info.value.message


def test_generation_refuses_a_model_that_is_not_present_and_never_downloads_it() -> None:
    transport = FakeTransport(models=())
    adapter = OllamaAdapter(enabled=True, transport=transport, approved_models=frozenset({'approved:1b'}))

    with pytest.raises(Refused) as info:
        adapter.generate('approved:1b', 'hello')

    assert 'never downloads it automatically' in info.value.message
    assert all(call[1] != '/api/pull' for call in transport.calls)


def test_generation_returns_untrusted_text() -> None:
    transport = FakeTransport(models=('approved:1b',))
    adapter = OllamaAdapter(enabled=True, transport=transport, approved_models=frozenset({'approved:1b'}))

    result = adapter.generate('approved:1b', 'hello')

    assert result['text'] == 'the answer from the local model'
    assert result['untrusted'] is True
    assert result['cost'] == 0.0
    assert result['transport'] == 'loopback'


def test_generation_refuses_a_disabled_runtime() -> None:
    transport = FakeTransport(models=('approved:1b',))
    adapter = OllamaAdapter(enabled=False, transport=transport, approved_models=frozenset({'approved:1b'}))

    with pytest.raises(Refused) as info:
        adapter.generate('approved:1b', 'hello')

    assert 'not enabled' in info.value.message
    assert transport.calls == []


def test_the_runtime_recovers_once_it_answers() -> None:
    transport = FakeTransport(error=ConnectionError('connection refused'))
    adapter = OllamaAdapter(enabled=True, transport=transport)
    assert adapter.status()['status'] == 'unavailable'

    transport.error = None
    transport.models = ['approved:1b']
    status = adapter.status()

    assert status['status'] == 'available'
    assert status['models'] == ['approved:1b']


def test_capability_report_is_honest() -> None:
    transport = FakeTransport(models=('approved:1b',))
    adapter = OllamaAdapter(enabled=True, transport=transport, approved_models=frozenset({'approved:1b'}))

    report = adapter.capability_report()

    assert report['loopback_only'] is True
    assert report['approved_models'] == ['approved:1b']
    assert report['downloads_allowed'] is False
    assert report['status'] == 'available'


def test_capability_report_of_a_disabled_runtime_says_disabled() -> None:
    report = OllamaAdapter(enabled=False).capability_report()

    assert report['status'] == 'disabled'
    assert report['available'] is False
    assert report['network_requests'] is False


@pytest.mark.parametrize('metadata', [
    {'remote_model': 'upstream-model'}, {'remote_host': 'https://upstream.invalid'}, {'remote_host': None},
])
def test_remote_backed_model_is_not_generated_or_pulled(metadata):
    class RemoteInventory(FakeTransport):
        def call(self, method, path, payload=None):
            super().call(method, path, payload)
            assert (method, path) == ('GET', '/api/tags')
            return {'models': [{'name': 'approved:1b', **metadata}]}

    transport = RemoteInventory()
    adapter = OllamaAdapter(
        enabled=True, transport=transport, approved_models={'approved:1b'}, allow_download=True,
    )
    assert adapter.list_models() == []
    with pytest.raises(Refused):
        adapter.generate('approved:1b', 'do not send this')
    with pytest.raises(Refused, match='remote-backed'):
        adapter.ensure_model('approved:1b')
    assert all(call[1] == '/api/tags' for call in transport.calls)
