"""Redaction masks secrets by key and by value shape without mutating its input."""

from __future__ import annotations

from jarvis.core.redaction import MASK, redact, redact_text


def test_masks_sensitive_keys():
    out = redact({'password': 'hunter2', 'api_key': 'abc', 'Authorization': 'Bearer xyz', 'safe': 'keep'})
    assert out['password'] == MASK
    assert out['api_key'] == MASK
    assert out['Authorization'] == MASK
    assert out['safe'] == 'keep'


def test_masks_bearer_token_in_a_value():
    assert MASK in redact_text('calling with Bearer abcdefghijklmnop now')
    assert 'abcdefghijklmnop' not in redact_text('calling with Bearer abcdefghijklmnop now')


def test_masks_common_key_prefixes():
    assert MASK in redact_text('sk-abcdefghijklmnopqrst')
    assert MASK in redact_text('AIzaSyA1234567890abcdefghijklmnop')
    assert MASK in redact_text('eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0')


def test_masks_nested_structures():
    out = redact({'outer': {'inner': [{'token': 'secret-value'}, {'ok': 1}]}})
    assert out['outer']['inner'][0]['token'] == MASK
    assert out['outer']['inner'][1]['ok'] == 1


def test_does_not_mutate_input():
    original = {'password': 'hunter2', 'nested': {'secret': 'x'}}
    snapshot = {'password': 'hunter2', 'nested': {'secret': 'x'}}
    redact(original)
    assert original == snapshot


def test_truncates_long_strings():
    out = redact_text('a' * 5000)
    assert len(out) < 5000
    assert 'truncated' in out


def test_depth_limit_is_bounded():
    payload: dict = {}
    node = payload
    for _ in range(30):
        node['next'] = {}
        node = node['next']
    assert redact(payload)  # must not recurse without bound


def test_preserves_scalars():
    assert redact({'n': 1, 'f': 1.5, 'b': True, 'none': None}) == {'n': 1, 'f': 1.5, 'b': True, 'none': None}
