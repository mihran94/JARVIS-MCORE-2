"""Canonical hashing is stable, order independent and collision sensitive."""

from __future__ import annotations

from jarvis.core.hashing import canonical, constant_time_eq, digest, digest_bytes, digest_text


def test_canonical_ignores_key_order():
    assert canonical({'a': 1, 'b': 2}) == canonical({'b': 2, 'a': 1})


def test_canonical_is_compact_and_ascii():
    encoded = canonical({'k': 'v', 'n': 1})
    assert encoded == b'{"k":"v","n":1}'


def test_canonical_escapes_non_ascii():
    assert canonical({'k': 'é'}) == b'{"k":"\\u00e9"}'


def test_digest_is_stable_across_calls():
    payload = {'tool': 'system.report', 'args': {'name': 'x'}}
    assert digest(payload) == digest(payload)


def test_digest_changes_with_any_field():
    assert digest({'a': 1}) != digest({'a': 2})
    assert digest({'a': 1}) != digest({'b': 1})


def test_digest_bytes_and_text_agree_for_utf8():
    assert digest_bytes(b'abc') == digest_text('abc')


def test_constant_time_eq():
    assert constant_time_eq('abc', 'abc')
    assert not constant_time_eq('abc', 'abd')
    assert not constant_time_eq('abc', 'ab')


def test_canonical_handles_non_json_types():
    # default=str keeps hashing total: an arbitrary object must not raise.
    assert digest({'path': object()})
    assert digest({'when': None}) == digest({'when': None})
    # A set has no canonical ordering, so it is stringified rather than silently reordered.
    assert digest({'x': {1, 2}}) == digest({'x': {2, 1}})
