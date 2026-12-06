"""Real loopback HTTP + durable M-CORE broker; model responses are controlled fixtures."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from jarvis.app import App
from jarvis.core.errors import InvalidState, Refused
from jarvis.core.loopback_http import loopback_json
from jarvis.providers import ollama


@pytest.fixture
def model_server(monkeypatch):
    state = {'tool': 'workspace.create_file', 'arguments': {'name': 'local-note', 'content': 'வணக்கம்'}, 'calls': []}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            state['calls'].append(self.path)
            self.reply({'models': state.get('inventory', [{'name': 'owner:installed'}])})

        def do_POST(self):
            assert self.path == '/api/generate'
            payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            assert payload['model'] == 'owner:installed'
            data = json.loads(payload['prompt'].split('INPUT_JSON:\n')[1])
            state['calls'].append(self.path)
            decision = {'action': 'tool', 'tool': state['tool']}
            if 'schema' in data:
                decision['arguments'] = state['arguments']
            self.reply({'response': json.dumps(decision, ensure_ascii=False), 'done': True})

        def reply(self, body):
            encoded = json.dumps(body).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def isolated(method, path, payload=None, **options):
        assert options['host'] == '127.0.0.1' and options['port'] == 11434
        return loopback_json(method, path, payload, **{**options, 'port': server.server_port})

    monkeypatch.setattr(ollama, 'loopback_json', isolated)
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def open_local(root):
    return App.open(root, provider='ollama-local', local_model='owner:installed')


def approve(app, task):
    action = task['actions'][0]
    return app.orchestrator.approve_action(action['action_id'], action['action_hash'])


def test_local_http_plan_requires_exact_approval_then_verifies_a_real_file(tmp_path, model_server):
    root = tmp_path / 'data'
    with open_local(root) as app:
        task = app.orchestrator.submit('oru local-note file உருவாக்கு', locale='tanglish')
        assert task['task']['provider_id'] == 'ollama-local'
        assert task['task']['status'] == 'WAITING_APPROVAL'
        destination = app.workspace / 'local-note.txt'
        assert not destination.exists()
        with pytest.raises(Refused):
            app.orchestrator.approve_action(task['actions'][0]['action_id'], 'wrong-hash')
        approve(app, task)
    # Restart never needs another model decision or implicitly runs the action.
    calls = len(model_server['calls'])
    with open_local(root) as app:
        assert not destination.exists()
        result = app.orchestrator.run(task['task']['task_id'])
        assert result['task']['status'] == 'SUCCEEDED'
        assert result['actions'][0]['result']['provider_id'] == 'ollama-local'
        assert destination.read_text(encoding='utf-8') == 'வணக்கம்'
        evidence = result['actions'][0]['evidence']
        assert evidence and all(row['result'] == 'pass' for row in evidence)
        with pytest.raises((Refused, InvalidState)):
            app.orchestrator.run(task['task']['task_id'])
    assert len(model_server['calls']) == calls


def test_denial_applies_to_local_model_actions(tmp_path, model_server):
    with open_local(tmp_path / 'data') as app:
        task = app.orchestrator.submit('Create local-note')
        app.orchestrator.deny_action(task['actions'][0]['action_id'])
        with pytest.raises((Refused, InvalidState)):
            app.orchestrator.run(task['task']['task_id'])
        assert not (app.workspace / 'local-note.txt').exists()


@pytest.mark.parametrize('outcome', ['allow', 'deny', 'focus-change', 'stop'])
def test_local_model_automation_keeps_existing_input_safety(tmp_path, model_server, outcome):
    with open_local(tmp_path / 'data') as app:
        simulator = app.control.adapter('simulator')
        simulator.add_window()
        target = simulator.list_targets()[0].model_dump(mode='json')
        model_server['tool'] = 'control.type_text'
        model_server['arguments'] = {'target': target, 'adapter_id': 'simulator', 'text': 'வணக்கம்'}
        app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('text',), ttl_seconds=60)
        goal = 'Type வணக்கம் in this exact target: ' + json.dumps(target)
        task = app.orchestrator.submit(goal, locale='ta')
        assert task['task']['status'] == 'WAITING_APPROVAL'
        assert simulator.typed_text == []
        if outcome == 'deny':
            app.orchestrator.deny_action(task['actions'][0]['action_id'])
        else:
            approve(app, task)
        if outcome == 'focus-change':
            simulator.windows[0].foreground = False
        if outcome == 'stop':
            app.orchestrator.emergency_stop()
        try:
            result = app.orchestrator.run(task['task']['task_id'])
        except (Refused, InvalidState):
            assert outcome in ('deny', 'stop')
        else:
            assert (result['task']['status'] == 'SUCCEEDED') == (outcome == 'allow')
        assert simulator.typed_text == (['வணக்கம்'] if outcome == 'allow' else [])


@pytest.mark.parametrize(('provider', 'model'), [('ollama-local', None), ('ollama-local', ' '), ('mock', 'owner:installed')])
def test_invalid_provider_model_selection_creates_no_data(tmp_path, provider, model):
    root = tmp_path / 'unused'
    with pytest.raises(Refused):
        App.open(root, provider=provider, local_model=model)
    assert not root.exists()



def test_cli_selects_the_local_planner_explicitly(tmp_path, model_server, capsys):
    from jarvis.__main__ import main

    code = main(['--root', str(tmp_path / 'cli'), '--provider', 'ollama-local',
                 '--local-model', 'owner:installed', 'submit', 'create local-note'])
    task = json.loads(capsys.readouterr().out)
    assert code == 0
    assert task['task']['provider_id'] == 'ollama-local'
    assert task['task']['status'] == 'WAITING_APPROVAL'
    assert model_server['calls'] == ['/api/tags', '/api/generate', '/api/generate']


def test_model_planned_observation_records_verifiable_evidence(tmp_path, model_server):
    with open_local(tmp_path / 'data') as app:
        simulator = app.control.adapter('simulator')
        simulator.add_window()
        target = simulator.list_targets()[0].model_dump(mode='json')
        app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('window',), ttl_seconds=60)
        model_server['tool'] = 'control.observe'
        model_server['arguments'] = {'target': target, 'adapter_id': 'simulator'}
        task = app.orchestrator.submit('Observe this exact target: ' + json.dumps(target))
        result = app.orchestrator.run(task['task']['task_id'])
        assert result['task']['status'] == 'SUCCEEDED'
        evidence = result['actions'][0]['evidence']
        assert evidence and evidence[0]['result'] == 'pass'
        assert simulator.typed_text == []


@pytest.mark.parametrize('inventory', [
    [{'name': 'owner:installed', 'remote_model': 'upstream-model'}],
    [{'name': 'owner:installed', 'remote_host': 'https://upstream.invalid'}],
    [{'name': 'owner:installed', 'remote_model': None}],
    [{'name': 'owner:installed', 'model': 'different:cloud'}],
    [{'name': 'owner:installed'}, {'name': 'owner:installed', 'remote_model': 'upstream'}],
])
def test_local_planner_blocks_unverified_model_before_any_prompt(tmp_path, model_server, inventory):
    model_server['inventory'] = inventory
    with open_local(tmp_path / 'data') as app:
        task = app.orchestrator.submit('Create local-note')
        assert task['task']['provider_id'] == 'ollama-local'
        assert task['task']['status'] != 'WAITING_APPROVAL'
        assert not task['actions']
        assert not (app.workspace / 'local-note.txt').exists()
    assert model_server['calls'] == ['/api/tags']
