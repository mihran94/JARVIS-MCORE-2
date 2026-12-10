import sys
import types

import pytest

from jarvis import native_provider_settings as native


def model(provider='gemini_live', **updates):
    return {'provider_id': provider, 'credential': 'missing', 'owner_enabled': False,
            'transport_available': True, 'spending_cap': 0, 'gemini_readiness': 'gemini_key_missing',
            **updates}


def test_display_ignores_secret_values_and_unverified_gateway_readiness():
    marker = 'dummy-value-must-not-be-displayed'
    row = native.masked_provider(model(credential=marker, title=marker, gemini_readiness=marker,
                                      gemini_readiness_message=marker, free_tier_verified=True))
    assert marker not in str(row)
    assert not row['free_verified'] and not row['credential_saved']
    assert native.masked_provider({'provider_id': '../../other'}) is None
    assert native.masked_provider(model(free_tier_verified=True,
                                        gemini_readiness='local_record_matched'))['free_verified']


@pytest.mark.parametrize('bad', ['', '-1', 'Infinity', 'NaN', '1000.0001', '1e2', '1,5', '.', '1.2.3'])
def test_bad_cap_is_never_translated_to_a_change(bad):
    with pytest.raises(ValueError):
        native.provider_cap(bad)


def test_native_changes_through_real_authenticated_api_without_vendor_calls(api_client):
    http, csrf = api_client
    class Client:
        def call(self, path, body):
            response = http.post(path, json=body, headers={'X-Jarvis-CSRF': csrf})
            assert response.status_code == 200
            assert 'native-test-fake-key' not in response.text
            return response.json()

    client = Client()
    row = native.provider_change(client, 'gemini_live', 'credential', 'native-test-fake-key')
    assert row['credential_saved'] and row['cap'] == 0 and not row['enabled']
    assert native.provider_change(client, 'gemini_live', 'owner_enabled', True)['enabled'] is True
    assert not native.provider_change(client, 'gemini_live', 'clear_credential', True)['credential_saved']
    assert http.get('/api/gemini/status').json()['ready'] is False
    row = native.provider_change(client, 'openai', 'spending_cap', native.provider_cap('0.25'))
    assert row['cap'] == 0.25 and not row['enabled']
    with pytest.raises(ValueError):
        native.provider_change(client, 'nvidia', 'owner_enabled', True)


class Var:
    def __init__(self, value=None):
        self.value = value

    def get(self):
        return self.value

    def set(self, val):
        self.value = val


class Widget:
    def __init__(self, parent=None, **options):
        self.children = []
        self.bindings = {}
        self.options = options
        self.entry = ''
        if parent:
            parent.children.append(self)

    def pack(self, **_):
        pass

    def grid(self, **_):
        pass

    def columnconfigure(self, *_a, **_kw):
        pass

    def configure(self, **options):
        self.options.update(options)

    def bind(self, event, callback, **_):
        self.bindings[event] = callback

    def get(self):
        return self.entry

    def delete(self, *_a):
        self.entry = ''

    def instate(self, modes):
        return self.options.get('state') in modes

    def click(self):
        if not self.instate(('disabled',)):
            self.options['command']()


@pytest.fixture
def settings_ui(monkeypatch):
    tk = types.ModuleType('tkinter')
    tk.StringVar = Var
    available = ['Label', 'Combobox', 'Entry', 'Button', 'Frame']
    tk.ttk = types.SimpleNamespace(**dict.fromkeys(available, Widget))
    confirmations, allow, enabled = [], [False], [True]

    def confirm(*args, **kw):
        confirmations.append((args, kw))
        return allow[0]

    tk.messagebox = types.SimpleNamespace(askyesno=confirm)
    monkeypatch.setitem(sys.modules, 'tkinter', tk)
    parent = Widget()
    calls = []
    data = {'gemini_live': model(), 'openai': model('openai'), 'nvidia': model('nvidia')}

    def call(path, body=None):
        calls.append((path, body))
        if path == native.PROVIDERS_PATH:
            return {'providers': list(data.values())}
        row = data[path.split('/')[-1]]
        if 'credential' in body:
            row['credential'] = 'present'
        elif body.get('clear_credential'):
            row['credential'] = 'missing'
        else:
            row.update(body)
        return {'provider': dict(row)}

    def find(query, tree=parent):
        for widget in tree.children:
            if query(widget):
                return widget
            child = find(query, widget)
            if child:
                return child
        return None

    refresh = native.attach_provider_settings(parent, object(), types.SimpleNamespace(call=call),
                                               lambda action, success, failure: success(action()),
                                               lambda _: pytest.fail('must not log to chat'),
                                               lambda: enabled[0])
    refresh()
    return types.SimpleNamespace(parent=parent, calls=calls, allow=allow, enabled=enabled,
                                 find=find, button=lambda text: find(lambda w: w.options.get('text') == text),
                                 confirmations=confirmations, data=data, refresh=refresh)


def test_masked_key_saves_without_switching_provider_and_clears_on_hide(settings_ui):
    ui = settings_ui
    key = ui.find(lambda w: w.options.get('show') == '*')
    assert key.options['exportselection'] is False
    assert key.bindings['<<Copy>>'](None) == 'break'
    key.entry = 'fake-user-entered-key'
    ui.button('Save key').click()
    assert ui.calls == [(native.PROVIDERS_PATH, None),
                        (native.PROVIDERS_PATH + '/gemini_live', {'credential': 'fake-user-entered-key'})]
    assert key.get() == ''
    assert not ui.data['gemini_live']['owner_enabled']
    assert ui.data['gemini_live']['spending_cap'] == 0
    key.entry = 'pending-second-key'
    ui.button('Replace key').click()
    assert len(ui.calls) == 2  # default-no confirmation
    assert key.get() == ''
    key.entry = 'another-pending-key'
    ui.parent.bindings['<Unmap>'](None)
    assert key.get() == ''


def test_caps_and_enable_require_explicit_confirmation_and_offline_refuses(settings_ui):
    ui = settings_ui
    cap = ui.find(lambda w: w.options.get('width') == 9)
    cap.options['textvariable'].set('10')
    ui.button('Save cap').click()
    ui.button('Enable').click()
    assert len(ui.calls) == 1
    assert all(kw['default'] == 'no' for _, kw in ui.confirmations)
    ui.allow[0] = True
    ui.button('Save cap').click()
    assert ui.calls[-1][1] == {'spending_cap': 10.0}
    assert not ui.data['gemini_live']['owner_enabled']
    ui.enabled[0] = False
    ui.button('Enable').click()
    assert len(ui.calls) == 2
