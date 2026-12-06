"""The reply-language policy: Tamil for Tamil speech, the owner's language otherwise.

The rules under test are the ones the owner set:

* Tamil, Tanglish and mixed Tamil-English are answered in Tamil, with English technical
  terms allowed inside the Tamil.
* Fully English or other-language speech is answered in that language.
* The decision is per turn; the conversation context only covers short utterances, names,
  product names and technical vocabulary.
* Uncertain recognition on a consequential action asks for clarification.
* Gemini Live is the primary provider.
"""

from __future__ import annotations

from jarvis.voice.adapters import build_default_providers
from jarvis.voice.credentials import InMemoryCredentialStore
from jarvis.voice.policy import (
    PRIMARY_PROVIDER_ID,
    REPLY_LANGUAGES,
    decide_reply_language,
)
from jarvis.voice.selection import ProviderSelector
from jarvis.voice.streaming import FixtureTransport, build_fixture_chunks

TAMIL = 'எனது கணினியின் நிலையை சரிபார்த்து ஒரு அறிக்கையை உருவாக்கவும்'
TANGGLISH = 'computer status check pannunga and oru report venum'
ENGLISH = 'check my pc status and create a report'
FRENCH = 'verifiez mon ordinateur et creer un rapport'


def test_tamil_is_answered_in_tamil():
    decision = decide_reply_language(TAMIL)
    assert decision.reply_language == 'ta'
    assert decision.input_language == 'ta'
    assert 'Tamil' in decision.reason


def test_tanglish_is_answered_in_tamil():
    decision = decide_reply_language(TANGGLISH)
    assert decision.reply_language == 'ta'
    assert decision.input_language == 'tanglish'


def test_a_mixed_tamil_english_utterance_is_answered_in_tamil_and_marked_as_switched():
    decision = decide_reply_language('எனது computer-ஐ check பண்ணு and a screenshot எடுத்து')
    assert decision.reply_language == 'ta'
    assert decision.code_switched is True


def test_a_tamil_sentence_with_an_english_technical_term_is_still_tamil():
    decision = decide_reply_language('எனது கணினியின் நிலையை சரிபார்த்து ஒரு report உருவாக்கு')
    assert decision.reply_language == 'ta'
    assert decision.code_switched is True


def test_english_is_answered_in_english():
    decision = decide_reply_language(ENGLISH)
    assert decision.reply_language == 'en'
    assert decision.code_switched is False


def test_french_is_answered_in_french():
    decision = decide_reply_language(FRENCH)
    assert decision.reply_language == 'fr'


def test_a_mid_conversation_switch_is_followed():
    # The first turn is Tamil, the second is plainly English. The context must not
    # drag the second turn back into Tamil.
    first = decide_reply_language(TAMIL)
    second = decide_reply_language(ENGLISH, context_language=first.reply_language)
    assert second.reply_language == 'en'


def test_a_short_utterance_follows_the_conversation():
    decision = decide_reply_language('ok', context_language='ta')
    assert decision.reply_language == 'ta'
    assert 'conversation language' in decision.reason


def test_a_short_utterance_without_a_conversation_falls_back_to_english():
    decision = decide_reply_language('ok')
    assert decision.reply_language == 'en'


def test_a_technical_term_alone_does_not_change_the_language():
    decision = decide_reply_language('report', context_language='ta')
    assert decision.reply_language == 'ta'


def test_a_name_alone_does_not_change_the_language():
    decision = decide_reply_language('Jarvis', context_language='ta')
    assert decision.reply_language == 'ta'


def test_uncertain_recognition_on_a_consequential_action_asks_for_clarification():
    decision = decide_reply_language('hmm', confidence=0.2, action_risk='R1')
    assert decision.clarify is True
    assert 'confirm' in decision.reason


def test_uncertain_recognition_on_a_read_only_action_does_not_ask():
    decision = decide_reply_language('hmm', confidence=0.2, action_risk='R0')
    assert decision.clarify is False


def test_certain_recognition_does_not_ask_even_on_a_consequential_action():
    decision = decide_reply_language(TAMIL, confidence=0.95, action_risk='R2')
    assert decision.clarify is False


def test_the_reply_language_is_always_one_the_policy_allows():
    for text in (TAMIL, TANGGLISH, ENGLISH, FRENCH, 'ok', '', None):
        assert decide_reply_language(text).reply_language in REPLY_LANGUAGES


def test_gemini_live_is_the_primary_provider():
    assert PRIMARY_PROVIDER_ID == 'gemini_live'


def transport_factory():
    def factory(spec):
        return FixtureTransport(build_fixture_chunks()).open(spec)

    return factory


def _selector():
    credentials = InMemoryCredentialStore(
        {'gemini_live': 'key', 'openai': 'key', 'minimax': 'key'}
    )
    transports = {
        'gemini_live': transport_factory(),
        'openai': transport_factory(),
        'minimax': transport_factory(),
    }
    return ProviderSelector(
        build_default_providers(credentials=credentials, transports=transports)
    )


def test_the_primary_provider_wins_when_it_is_eligible():
    selector = _selector()
    decision = selector.select()
    assert decision.provider_id == 'gemini_live'


def test_an_explicit_owner_choice_still_wins_over_the_primary():
    selector = _selector()
    decision = selector.select(provider_id='minimax')
    assert decision.provider_id == 'minimax'
    assert decision.explicit is True


def test_the_primary_is_not_chosen_when_it_is_not_eligible():
    credentials = InMemoryCredentialStore({'minimax': 'key'})
    transports = {'minimax': transport_factory()}
    selector = ProviderSelector(
        build_default_providers(credentials=credentials, transports=transports)
    )
    decision = selector.select()
    assert decision.provider_id == 'minimax'
