"""The transports never reach the network unless they are told to.

These tests prove the two gates: with the default wiring no socket is opened at all,
and a live session needs both a credential and the explicit authorisation flag.
"""

from __future__ import annotations

import socket
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

import jarvis
from jarvis.core.errors import Refused
from jarvis.voice.adapters import build_default_providers
from jarvis.voice.base import make_session_spec
from jarvis.voice.capability import capability_report
from jarvis.voice.credentials import CREDENTIAL_ENV_VARS, InMemoryCredentialStore
from jarvis.voice.transports import GeminiLiveConfig, GeminiLiveTransport

SRC_DIR = str(Path(jarvis.__file__).resolve().parents[1])
SECRET = 'super-secret-credential-value'
REMOTE_IDS = ('gemini_live', 'openai', 'minimax', 'groq')


def forbid_sockets(monkeypatch):
    """Make every socket operation an immediate failure."""

    def forbidden(*args, **kwargs):
        raise AssertionError('the voice stack must not open a socket')

    monkeypatch.setattr(socket, 'socket', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)


def forbid_websockets(monkeypatch):
    """Install a websocket client that fails when it is used."""

    def forbidden(*args, **kwargs):
        raise AssertionError('the voice stack must not open a websocket')

    module = ModuleType('websockets')
    module.connect = forbidden
    sync_module = ModuleType('websockets.sync')
    client_module = ModuleType('websockets.sync.client')
    client_module.connect = forbidden
    sync_module.client = client_module
    module.sync = sync_module
    monkeypatch.setitem(sys.modules, 'websockets', module)
    monkeypatch.setitem(sys.modules, 'websockets.sync', sync_module)
    monkeypatch.setitem(sys.modules, 'websockets.sync.client', client_module)
    return module


def test_the_default_wiring_never_opens_a_socket(monkeypatch):
    forbid_sockets(monkeypatch)
    forbid_websockets(monkeypatch)
    store = InMemoryCredentialStore({provider_id: SECRET for provider_id in CREDENTIAL_ENV_VARS})
    providers = build_default_providers(credentials=store)

    for provider_id, provider in providers.items():
        spec = make_session_spec(provider_id, session_id='ses_probe')
        if provider_id == 'local':
            session = provider.open_session(spec)
            assert list(session.receive()) is not None
            continue
        with pytest.raises(Refused):
            provider.open_session(spec)


def test_the_default_wiring_is_reported_as_never_live(monkeypatch):
    forbid_sockets(monkeypatch)
    forbid_websockets(monkeypatch)
    store = InMemoryCredentialStore({provider_id: SECRET for provider_id in CREDENTIAL_ENV_VARS})
    report = capability_report(providers=build_default_providers(credentials=store))
    rows = {row['provider_id']: row for row in report['providers']}
    for provider_id in REMOTE_IDS:
        assert rows[provider_id]['transport_state'] == 'no_transport'
        assert rows[provider_id]['live_tested'] is False
    assert report['capabilities']['live_audio']['status'] == 'not_tested'


def test_a_wired_transport_without_the_authorisation_flag_opens_no_socket(monkeypatch):
    forbid_sockets(monkeypatch)
    forbid_websockets(monkeypatch)
    store = InMemoryCredentialStore({'gemini_live': SECRET})
    transport = GeminiLiveTransport(
        credentials=store,
        config=GeminiLiveConfig(live_authorised=False),
    )
    providers = build_default_providers(credentials=store, transports={'gemini_live': transport})
    with pytest.raises(Refused) as excinfo:
        providers['gemini_live'].open_session(make_session_spec('gemini_live', session_id='ses_probe'))
    assert 'live authorisation flag' in str(excinfo.value)


def test_a_transport_without_a_credential_opens_no_socket(monkeypatch):
    forbid_sockets(monkeypatch)
    forbid_websockets(monkeypatch)
    transport = GeminiLiveTransport(
        credentials=InMemoryCredentialStore(),
        config=GeminiLiveConfig(live_authorised=True),
    )
    providers = build_default_providers(transports={'gemini_live': transport})
    with pytest.raises(Refused) as excinfo:
        providers['gemini_live'].open_session(make_session_spec('gemini_live', session_id='ses_probe'))
    assert 'not authorised' in str(excinfo.value)


def test_the_transport_package_loads_no_network_client_when_it_is_imported():
    # The socket module itself may be in sys.modules: the standard library pulls it
    # in. What must not be loaded is a network client.
    # The package is put on the path from inside the child. Handing the child a
    # rebuilt environment block is what breaks process creation on Windows, where the
    # inherited block carries hidden per-drive entries that a rebuilt one must not.
    code = (
        f'import sys; sys.path.insert(0, {SRC_DIR!r});'
        'import jarvis.voice.transports, jarvis.voice.microphone;'
        "print('websockets' in sys.modules, 'httpx' in sys.modules)"
    )
    result = subprocess.run(
        [sys.executable, '-c', code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == 'False False'


def test_the_credential_never_reaches_a_record(monkeypatch):
    forbid_sockets(monkeypatch)
    forbid_websockets(monkeypatch)
    store = InMemoryCredentialStore({'gemini_live': SECRET})
    transport = GeminiLiveTransport(
        credentials=store,
        config=GeminiLiveConfig(live_authorised=True),
    )
    status = transport.status()
    assert SECRET not in status.detail
    assert SECRET not in repr(status)
    providers = build_default_providers(credentials=store, transports={'gemini_live': transport})
    report = capability_report(providers=providers)
    assert SECRET not in repr(report)


def test_an_insecure_endpoint_is_refused_before_anything_is_opened(monkeypatch):
    forbid_sockets(monkeypatch)
    forbid_websockets(monkeypatch)
    store = InMemoryCredentialStore({'gemini_live': SECRET})
    transport = GeminiLiveTransport(
        credentials=store,
        config=GeminiLiveConfig(live_authorised=True, endpoint='ws://example.test/ws'),
    )
    with pytest.raises(Refused):
        transport.open(make_session_spec('gemini_live', session_id='ses_probe'))
