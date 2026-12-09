import pytest

from jarvis.core.errors import Refused
from jarvis.dot import coding_approval
from jarvis.dot.coding_approval import ClaudeCodingApproval, open_review_app


def test_approval_sends_only_the_reviewed_text_once():
    gate = ClaudeCodingApproval()
    requests = []

    def send(draft):
        requests.append(draft)
        return 'reply'

    preview = gate.preview('Review this snippet; exclude credentials.json', max_cost_cents=5)
    assert not requests
    assert preview.destination == 'https://api.anthropic.com/v1/messages'
    assert 'credentials.json' not in preview.text
    with pytest.raises(Refused, match='matching'):
        gate.approve_and_send('wrong-id', verified_cost_cents=1, send=send)
    assert gate.approve_and_send(preview.approval_id, verified_cost_cents=1, send=send) == 'reply'
    with pytest.raises(Refused, match='matching'):
        gate.approve_and_send(preview.approval_id, verified_cost_cents=1, send=send)
    assert requests == [preview]


@pytest.mark.parametrize('cost', [None, 0, 6])
def test_missing_or_excessive_cost_blocks_send(cost):
    gate = ClaudeCodingApproval()
    preview = gate.preview('Review an example.', max_cost_cents=5)
    with pytest.raises(Refused, match='verified cost'):
        gate.approve_and_send(preview.approval_id, verified_cost_cents=cost, send=lambda _: pytest.fail('sent'))


def test_expiry_and_stop_block_send(monkeypatch):
    gate = ClaudeCodingApproval()
    monkeypatch.setattr(coding_approval, 'monotonic', lambda: 10)
    expired = gate.preview('Review an example.', max_cost_cents=1)
    monkeypatch.setattr(coding_approval, 'monotonic', lambda: 130)
    with pytest.raises(Refused):
        gate.approve_and_send(expired.approval_id, verified_cost_cents=1, send=lambda _: pytest.fail('sent'))
    stopped = gate.preview('Review another example.', max_cost_cents=1)
    gate.cancel()
    with pytest.raises(Refused):
        gate.approve_and_send(stopped.approval_id, verified_cost_cents=1, send=lambda _: pytest.fail('sent'))


def test_failed_transport_never_reuses_approval():
    gate = ClaudeCodingApproval()
    preview = gate.preview('Review an example.', max_cost_cents=1)

    def timeout(_):
        raise TimeoutError

    with pytest.raises(TimeoutError):
        gate.approve_and_send(preview.approval_id, verified_cost_cents=1, send=timeout)
    with pytest.raises(Refused):
        gate.approve_and_send(preview.approval_id, verified_cost_cents=1, send=lambda _: pytest.fail('replayed'))


def test_app_route_only_passes_an_allowlisted_name_to_the_launcher():
    launched = []

    def launch(app_id):
        launched.append(app_id)
        return True

    assert open_review_app('chatgpt', open_installed_app=launch)
    with pytest.raises(Refused):
        open_review_app('powershell', open_installed_app=launch)
    assert launched == ['chatgpt']
