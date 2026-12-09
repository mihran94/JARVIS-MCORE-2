"""The one private chat link the owner may hand off to."""

from __future__ import annotations

import pytest

from jarvis.core.errors import Refused
from jarvis.dot import validate_destination

GOOD = 'https://chatgpt.com/c/9f1c2d3e-4b5a-6789-abcd-ef0123456789'


def test_a_single_private_conversation_is_accepted() -> None:
    destination = validate_destination(GOOD)
    assert destination.host == 'chatgpt.com'
    assert destination.conversation_id == '9f1c2d3e-4b5a-6789-abcd-ef0123456789'
    assert destination.single_conversation is True
    assert destination.url == GOOD
    # JARVIS never read the page, so it can never claim it did.
    assert destination.fetched is False
    assert destination.parsed is False
    assert destination.trust == 'owner_supplied'


def test_the_legacy_chat_host_is_accepted_too() -> None:
    assert validate_destination('https://chat.openai.com/c/abcdefghij').host == 'chat.openai.com'


def test_a_trailing_slash_is_the_same_conversation() -> None:
    assert validate_destination(GOOD + '/').conversation_id == '9f1c2d3e-4b5a-6789-abcd-ef0123456789'


@pytest.mark.parametrize(
    ('link', 'code'),
    [
        ('', 'dot_destination_missing'),
        ('    ', 'dot_destination_missing'),
        ('http://chatgpt.com/c/abcdefgh', 'dot_destination_scheme'),
        ('ftp://chatgpt.com/c/abcdefgh', 'dot_destination_scheme'),
        ('file:///c/chatgpt.com/c/abcdefgh', 'dot_destination_scheme'),
        ('https://chatgpt.com:8443/c/abcdefgh', 'dot_destination_port'),
        ('https://chatgpt.com:80/c/abcdefgh', 'dot_destination_port'),
        ('https://evil.example/c/abcdefgh', 'dot_destination_host'),
        ('https://chatgpt.com.evil.example/c/abcdefgh', 'dot_destination_host'),
        ('https://notchatgpt.com/c/abcdefgh', 'dot_destination_host'),
        ('https://user:secret@chatgpt.com/c/abcdefgh', 'dot_destination_credentials'),
        ('https://chatgpt.com/c/abcdefgh?token=abc', 'dot_destination_query'),
        ('https://chatgpt.com/c/abcdefgh#part', 'dot_destination_fragment'),
        ('https://chatgpt.com/', 'dot_destination_not_single_chat'),
        ('https://chatgpt.com/c/', 'dot_destination_not_single_chat'),
        ('https://chatgpt.com/g/abcdefgh', 'dot_destination_not_single_chat'),
        ('https://chatgpt.com/c/short', 'dot_destination_not_single_chat'),
        ('https://chatgpt.com/c/' + 'a' * 65, 'dot_destination_not_single_chat'),
    ],
)
def test_every_other_link_is_refused_with_a_reason(link: str, code: str) -> None:
    with pytest.raises(Refused) as caught:
        validate_destination(link)
    assert caught.value.code == code


def test_a_link_longer_than_the_limit_is_refused() -> None:
    with pytest.raises(Refused) as caught:
        validate_destination('https://chatgpt.com/c/' + 'a' * 4096)
    assert caught.value.code == 'dot_destination_invalid'


def test_control_characters_in_a_link_are_refused() -> None:
    with pytest.raises(Refused) as caught:
        validate_destination('https://chatgpt.com/c/abc\x00defgh')
    assert caught.value.code == 'dot_destination_invalid'


def test_a_non_string_link_is_refused() -> None:
    with pytest.raises(Refused) as caught:
        validate_destination(None)  # type: ignore[arg-type]
    assert caught.value.code == 'dot_destination_missing'
