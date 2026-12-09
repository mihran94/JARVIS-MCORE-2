import sys
from types import SimpleNamespace

import pytest

from jarvis.control.adapters import sendinput, windows
from jarvis.control.models import ControlAction, ControlTarget, Geometry, Observation
from jarvis.core.errors import UncertainEffect


@pytest.fixture
def boundary(monkeypatch):
    calls = []
    mouse = SimpleNamespace(click=lambda **k: calls.append(k), scroll=lambda **k: calls.append(k))
    monkeypatch.setitem(sys.modules, 'pywinauto', SimpleNamespace(mouse=mouse))
    monkeypatch.setattr(windows, '_foreground_hwnd', lambda: 10)
    adapter = windows.WindowsAdapter()
    monkeypatch.setattr(adapter, '_assert_window_identity', lambda target: None)
    monkeypatch.setattr(adapter, 'owner_intervened', lambda: False)
    monkeypatch.setattr(adapter, 'virtual_screen', lambda: (0, 0, 1920, 1080))
    target = ControlTarget(target_id='t', app_id='notepad', hwnd=10, pid=1,
                           geometry=Geometry(left=300, top=200, width=200, height=100), foreground=True)
    observation = Observation(observation_id='o', target=target, observed_at=0, generation=0)
    return adapter, target, observation, calls


def test_target_relative_point_is_translated_once(boundary):
    adapter, target, observation, calls = boundary
    result = adapter.perform(ControlAction(kind='click', target=target, x=10, y=20), observation)
    assert result.ok and calls[0]['coords'] == (310, 220)


@pytest.mark.parametrize('kind,args', [
    ('click', {'x': 210, 'y': 20}), ('scroll', {'x': -1, 'y': 20}),
    ('drag', {'x': 190, 'y': 20, 'dx': 20, 'dy': 0}),
])
def test_pointer_operation_cannot_leave_its_target(boundary, kind, args):
    adapter, target, observation, calls = boundary
    result = adapter.perform(ControlAction(kind=kind, target=target, **args), observation)
    assert not result.ok and not calls


def test_moved_window_invalidates_old_coordinates(boundary):
    adapter, target, observation, calls = boundary
    moved = target.model_copy(update={'geometry': Geometry(left=500, top=200, width=200, height=100)})
    observation = observation.model_copy(update={'target': moved})
    result = adapter.perform(ControlAction(kind='click', target=target, x=10, y=20), observation)
    assert not result.ok and not calls


def test_opt_in_native_sender_gets_one_atomic_click_and_partial_effect_is_never_replayed(boundary, monkeypatch):
    adapter, target, observation, calls = boundary
    adapter.native_pointer = True
    sent = []

    def send(events):
        sent.append(events)
        return 2 if len(events) == 3 else len(events)

    monkeypatch.setattr(sendinput, 'send_events', send)
    with pytest.raises(UncertainEffect):
        adapter.perform(ControlAction(kind='click', target=target, x=10, y=20), observation)
    assert [len(events) for events in sent] == [3, 1]
    assert not calls
