"""The reply-language policy and the primary voice provider.

The policy answers one question per turn: **which language should the reply be in, and
should the owner be asked to repeat themselves?**

The rules the owner set are these.

* When the owner speaks Tamil, Tanglish, or mixes Tamil and English, the reply is
  primarily **natural conversational Tamil**. English technical terms and familiar
  English phrases may be mixed in where that is clearer.
* A **text** reply in that situation uses the Tamil script by default.
* When the owner speaks fully in English, or in another language, the reply is in that
  language unless the owner asks for another.
* Language and code-switching are decided **per turn**. The conversation context is used
  for short utterances, for names, for product names and for technical vocabulary -
  never to override a clear switch.
* When the recognition is uncertain and the uncertainty would materially change the
  requested action, the assistant asks for clarification instead of guessing.
* Replies stay natural and concise.

**Gemini Live is the primary voice provider.** It is the only remote provider that
declares Tamil, English and French with live audio and streaming in both directions, so
it is the one that can carry the four-language acceptance. The selector prefers it
whenever it is eligible; an explicit owner choice is still honoured, and the choice is
always recorded.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .language import (
    ENGLISH_MARKERS,
    FRENCH_ACCENTS,
    FRENCH_MARKERS,
    TAMIL_SCRIPT,
    TANGLISH_MARKERS,
    detect_language,
)

#: The provider the owner chose as primary.
PRIMARY_PROVIDER_ID = 'gemini_live'

#: The languages a reply may be written in.
REPLY_LANGUAGES: tuple[str, ...] = ('ta', 'en', 'fr')

#: English vocabulary that is common in Tamil speech.
#:
#: These words do not make a Tamil utterance an English one. A name, a product name or
#: a technical term inside a Tamil sentence is code-switching, not a language change.
BORROWED_TECHNICAL_TERMS: frozenset[str] = frozenset(
    {
        'app', 'audio', 'backup', 'browser', 'calendar', 'chat', 'clipboard', 'cloud',
        'code', 'computer', 'dashboard', 'database', 'delete', 'download', 'drive',
        'email', 'excel', 'file', 'folder', 'gmail', 'google', 'internet', 'jarvis',
        'keyboard', 'link', 'laptop', 'login', 'mac', 'mail', 'message', 'mouse',
        'network', 'notification', 'outlook', 'password', 'pc', 'pdf', 'phone',
        'powerpoint', 'print', 'python', 'report', 'restart', 'screen', 'screenshot',
        'server', 'settings', 'setup', 'shortcut', 'spreadsheet', 'system', 'task',
        'update', 'upload', 'usb', 'video', 'wifi', 'window', 'word', 'youtube',
    }
)

#: Romanised Tamil the policy recognises in addition to the detector's markers.
#:
#: The detector is shared with the recognition tests and stays as it is. The policy
#: needs a wider vocabulary because it decides the reply language, and a sentence
#: that is plainly Tamil in Latin letters must not be answered in English.
POLICY_TANGLISH_MARKERS: frozenset[str] = frozenset(
    {
        'venum', 'venuma', 'venunga', 'pannunga', 'pannungalama', 'pannum',
        'kaalam', 'konjam', 'vaanga', 'vaangala', 'ennangal', 'ennakku',
        'epdhinna', 'kannadi', 'naanum', 'neeum', 'naaun',
    }
)

#: French vocabulary the policy recognises in addition to the detector's markers.
#: The detector's list is short on purpose; the policy decides the reply language,
#: so it needs to recognise a French sentence that is plainly French.
POLICY_FRENCH_MARKERS: frozenset[str] = frozenset(
    {
        'ouvrez', 'lancez', 'creez', 'faites', 'ecrivez', 'verifiez', 'lisez',
        'regardez', 'montrez', 'jouez', 'mettez', 'trouvez', 'cherchez', 'ajoutez',
        'rappelle', 'rappel', 'navigateur', 'rapport', 'fichier', 'ordinateur',
        'systeme', 'statut', 'memoire', 'disque', 'meteo', 'agenda', 'rendez',
        'musique', 'chanson', 'boite', 'reception', 'reglages', 'parametres',
        'nomme', 'appelle', 'demain', 'matin', 'aujourd',
    }
)

#: Below this confidence the recognition is uncertain.
UNCERTAIN_CONFIDENCE = 0.55

#: The risk levels where a wrong guess would materially change the effect.
MATERIAL_RISKS: frozenset[str] = frozenset({'R1', 'R2', 'R3'})

_WORDS = re.compile(r'[^\W\d_]+', re.UNICODE)


class LanguagePolicyDecision(BaseModel):
    """What the policy decided for one turn, and why.

    Nothing here is a guess presented as a fact: the reason is always stated, and the
    confidence is the one the detector produced.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    #: The language the utterance was heard in, as far as it could be told.
    input_language: str | None = None
    #: The language the reply must be in.
    reply_language: str = 'en'
    #: True when the utterance mixed languages on purpose.
    code_switched: bool = False
    #: The confidence of the detection.
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    #: True when the assistant must ask the owner to repeat or confirm.
    clarify: bool = False
    #: The language the conversation was in before this turn.
    context_language: str | None = None
    #: Why the decision was made, in one line.
    reason: str = ''


def _words(text: str) -> list[str]:
    return [word.lower() for word in _WORDS.findall(text)]


def _is_tanglish(word: str) -> bool:
    """Whether a word is romanised Tamil.

    The imperative suffix -unga is the give-away: it is not an English ending, and a
    sentence full of them is Tamil written in Latin letters.
    """
    return (
        word.endswith('unga')
        or word in TANGLISH_MARKERS
        or word in POLICY_TANGLISH_MARKERS
    )


def _code_switched(text: str, words: Sequence[str]) -> bool:
    """True when the utterance mixes Tamil with ordinary English.

    A borrowed technical term does not count: that is code-switching inside Tamil, not
    a switch to English.
    """
    if not TAMIL_SCRIPT.search(text):
        return False
    return bool([word for word in words if word in ENGLISH_MARKERS])


def decide_reply_language(
    text: str | None,
    *,
    context_language: str | None = None,
    confidence: float | None = None,
    action_risk: str = 'R0',
    detection: Any = None,
) -> LanguagePolicyDecision:
    """Decide the reply language for one turn.

    The context_language is the language of the conversation so far. It is used for
    short utterances and for names and technical terms, and never to override a clear
    language change in the turn itself.

    The action_risk is the risk of the action the utterance asks for. When the
    recognition is uncertain and the risk is material, the decision asks for
    clarification instead of guessing.
    """
    spoken = text or ''
    words = _words(spoken)
    detection_result = detection if detection is not None else detect_language(spoken)
    detected = detection_result.language
    measured = float(confidence) if confidence is not None else float(detection_result.confidence)

    tamil_script = bool(TAMIL_SCRIPT.search(spoken))
    tanglish_hits = [word for word in words if _is_tanglish(word)]
    french_hits = [
        word
        for word in words
        if word in FRENCH_MARKERS or word in POLICY_FRENCH_MARKERS
    ]
    french_accents = sum(1 for char in spoken if char in FRENCH_ACCENTS)
    english_words = [word for word in words if word in ENGLISH_MARKERS]
    ordinary_english = [word for word in english_words if word not in BORROWED_TECHNICAL_TERMS]

    reason = ''
    reply = 'en'
    input_language = detected
    code_switched = False

    if tamil_script:
        input_language = 'ta'
        code_switched = _code_switched(spoken, words)
        reply = 'ta'
        reason = 'the utterance is in Tamil script, so the reply is in Tamil'
        if code_switched:
            reason += ' with the English it carries'
    elif tanglish_hits:
        input_language = 'tanglish'
        code_switched = bool(english_words)
        reply = 'ta'
        reason = 'the utterance is romanised Tamil, so the reply is in Tamil'
    elif french_hits or french_accents:
        input_language = 'fr'
        reply = 'fr'
        reason = 'the utterance is in French, so the reply is in French'
    elif ordinary_english:
        input_language = 'en'
        reply = 'en'
        reason = 'the utterance is in English, so the reply is in English'
    elif english_words:
        # Only borrowed technical terms. That is a name or a product name inside
        # another language, and it never changes the reply language on its own.
        input_language = detected or 'en'
        if context_language and context_language in REPLY_LANGUAGES:
            reply = context_language
            reason = 'the utterance carries only technical terms, so the conversation language is used'
        else:
            reason = 'the utterance carries only technical terms, so it does not change the language'
    elif context_language and context_language in REPLY_LANGUAGES:
        reply = context_language
        reason = 'the utterance carries no language of its own, so the conversation language is used'
    else:
        reason = 'no language could be told, so the reply is in English'

    uncertain = measured < UNCERTAIN_CONFIDENCE
    material = str(action_risk).upper() in MATERIAL_RISKS
    clarify = bool(uncertain and material)
    if clarify:
        reason += (
            f'; the recognition is uncertain ({measured:.2f}) and the action is {action_risk},'
            ' so the owner is asked to confirm'
        )

    return LanguagePolicyDecision(
        input_language=input_language,
        reply_language=reply,
        code_switched=code_switched,
        confidence=measured,
        clarify=clarify,
        context_language=context_language,
        reason=reason,
    )
