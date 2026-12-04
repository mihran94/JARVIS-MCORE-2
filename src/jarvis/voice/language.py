"""Automatic language detection for Tamil, Tanglish, English and French.

The detector reads text and, when it is given, fixture audio metadata. It never claims
a language it cannot detect: when there is no signal the result carries no language
and a zero confidence rather than a guess.

Tamil is recognised by its script. Tanglish is recognised by the romanised vocabulary
it borrows from Tamil, which is what separates it from English and French. English and
French are recognised by their own marker words, and French gets a bonus for its
accented characters.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from .models import LanguageDetection

#: The languages this build claims to detect.
SUPPORTED_LANGUAGES: tuple[str, ...] = ('en', 'fr', 'ta', 'tanglish')

#: Tamil script block.
TAMIL_SCRIPT = re.compile(r'[\u0B80-\u0BFF]')

#: Any word made of letters, in any script.
_WORDS = re.compile(r'[^\W\d_]+', re.UNICODE)

#: Romanised Tamil vocabulary. A single one of these words is a strong signal.
TANGLISH_MARKERS = frozenset(
    {
        'vanakkam', 'ninga', 'enna', 'epdi', 'naan', 'nee', 'sapadu',
        'rendu', 'nadu', 'unnai', 'machan', 'kelunga', 'sollunga', 'pudhu',
        'venna', 'vaa', 'po', 'na', 'illa', 'irukka', 'kannu', 'thooru', 'podhu',
        'naanum', 'neeum', 'sollirukka', 'naaun', 'naal', 'indru',
    }
)

#: Distinctive French words. Short function words are left out on purpose: they also
#: occur in English and would make the detector guess.
FRENCH_MARKERS = frozenset(
    {
        'bonjour', 'salut', 'merci', 'systeme', 'creer', 'cree', 'fichier', 'rapport',
        'quelle', 'pourquoi', 'comment', 'avec', 'pour', 'votre', 'beaucoup',
        'bonsoir', 'veuillez', 'sil', 'vous', 'elle', 'nous', 'ils', 'etre', 'avoir',
        'faire', 'mon', 'ma', 'mes', 'ton', 'ta', 'tes', 'nos', 'vos', 'leurs',
        'alors', 'encore', 'aussi', 'mais', 'donc', 'bien', 'tout', 'tous', 'sans',
        'sous', 'apres', 'avant', 'quand', 'si', 'non', 'oui', 'peut', 'faut',
    }
)

#: Distinctive English words.
ENGLISH_MARKERS = frozenset(
    {
        'hello', 'hey', 'please', 'thank', 'thanks', 'check', 'create', 'report',
        'status', 'file', 'computer', 'settings', 'open', 'close', 'start', 'stop',
        'show', 'list', 'what', 'where', 'when', 'why', 'how', 'help', 'jarvis',
        'system', 'workspace', 'desktop', 'browser', 'voice', 'cancel', 'delete',
        'rename', 'write', 'read', 'run', 'give', 'tell', 'make', 'need', 'want',
    }
)

#: Characters that only French uses in this set.
FRENCH_ACCENTS = frozenset('éèêàçùûôîœÉÈÀÇÙ')

#: Preference order when two languages score the same.
_PRIORITY = ('ta', 'tanglish', 'fr', 'en')


def normalise_language(tag: str | None) -> str | None:
    """Turn a language tag into one of the supported language ids.

    `ta-IN` becomes `ta`, `fr-FR` becomes `fr`. An unknown tag returns
    `None`: the detector never invents a language.
    """
    if not isinstance(tag, str):
        return None
    lowered = tag.strip().lower().replace('_', '-')
    if not lowered:
        return None
    base = lowered.split('-')[0]
    if base == 'tl':
        return 'fil' if 'fil' in SUPPORTED_LANGUAGES else None
    if base in SUPPORTED_LANGUAGES:
        return base
    return None


def detect_language(
    text: str | None = None,
    metadata: Mapping[str, object] | None = None,
) -> LanguageDetection:
    """Detect the language of a transcript or of a fixture audio chunk.

    The audio metadata wins when it declares a supported language: the backend knows
    more than the text does. Otherwise the text is scored. When neither gives a
    signal the result carries no language at all.
    """
    declared = None
    if metadata:
        for key in ('language', 'language_hint', 'declared_language'):
            value = metadata.get(key)
            if isinstance(value, str):
                declared = normalise_language(value)
                if declared is not None:
                    break

    if declared is not None:
        return LanguageDetection(
            language=declared,
            confidence=0.95,
            method='audio_metadata',
            reason=f'the fixture declares language {declared!r}',
            scores={declared: 0.95},
        )

    if text is None or not text.strip():
        return LanguageDetection(
            language=None,
            confidence=0.0,
            method='none',
            reason='there is no transcript to inspect',
            scores={},
        )

    scores = _score_text(text)
    best = None
    for language in _PRIORITY:
        if scores.get(language, 0.0) > 0.0 and (best is None or scores[language] > scores[best]):
            best = language
    if best is None:
        return LanguageDetection(
            language=None,
            confidence=0.0,
            method='text',
            reason='no marker of a supported language was found',
            scores=scores,
        )

    hits = scores[best]
    confidence = round(min(0.95, 0.4 + 0.15 * hits), 4)
    return LanguageDetection(
        language=best,
        confidence=confidence,
        method='text',
        reason=f'{hits} marker(s) for {best!r}',
        scores=scores,
    )


def _score_text(text: str) -> dict[str, float]:
    """Score the text against each supported language."""
    scores: dict[str, float] = {language: 0.0 for language in SUPPORTED_LANGUAGES}

    tamil_chars = len(TAMIL_SCRIPT.findall(text))
    letters = len(_WORDS.findall(text))
    if tamil_chars:
        scores['ta'] = round(min(3.0, tamil_chars / 2.0), 4)
        if letters:
            scores['ta'] = round(min(3.0, tamil_chars / letters * 3.0), 4)
        return scores

    words = {word.lower() for word in _WORDS.findall(text)}
    tanglish_hits = len(words & TANGLISH_MARKERS)
    french_hits = len(words & FRENCH_MARKERS)
    english_hits = len(words & ENGLISH_MARKERS)
    accents = sum(1 for char in text if char in FRENCH_ACCENTS)

    if tanglish_hits:
        scores['tanglish'] = round(tanglish_hits * 2.0, 4)
    if french_hits:
        scores['fr'] = round(french_hits + (0.5 if accents else 0.0), 4)
    if english_hits:
        scores['en'] = round(english_hits, 4)
    return scores
