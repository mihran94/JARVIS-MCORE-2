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

#: The Tanglish particles and case suffixes.
#:
#: These are the words that carry the language when the sentence borrows its
#: vocabulary from English: "computer status check pannunga" is Tanglish, even
#: though "computer", "status" and "check" are all English words. A word that
#: ends in a Tamil case suffix - the ``-kku`` of *ravikku* - counts as one too.
TANGLISH_STRUCTURAL = frozenset(
    {
        'eppo', 'epdi', 'epdina', 'eppadi', 'eppadhu', 'enna', 'ennu',
        'illa', 'illadi', 'irukku', 'irundhu', 'ingu', 'inga', 'anda',
        'venum', 'venna', 'venuma', 'vaa', 'po', 'kondu', 'konda',
        'ku', 'kku', 'nu', 'oru', 'podu', 'podunga', 'pannu', 'pannunga',
        'pannudhu', 'pannuvenum', 'poidu', 'poidungal', 'porudhu', 'anuppu',
        'anuppinga', 'sollu', 'sollunga', 'solradhu', 'solrandhu', 'ezhuthu',
        'ezhuthuvenum', 'sapadu', 'naan', 'nee', 'naal', 'naanum', 'vanakkam',
    }
)

#: The case suffixes that mark a word as Tamil in shape.
#:
#: The list is short on purpose. A suffix that English words also end with would
#: mark English words as Tanglish: "hindu" and "kindu" end in "-ndu", so
#: "-ndu" is not a marker here. The suffix that really does mark a Tamil word
#: is "-kku", the case ending of *ravikku*.
TANGLISH_SUFFIXES = ('kku', 'venum', 'venuma')

#: French words.
#:
#: The distinctive ones are the strongest signal, and the function words that
#: follow are the ones English does not use: *le*, *du*, *il*, *chez*. The ones
#: that English shares - *son*, *on*, *plus*, *la* - are deliberately absent,
#: because a word that both languages use would make the detector guess.
FRENCH_MARKERS = frozenset(
    {
        'bonjour', 'salut', 'merci', 'systeme', 'creer', 'cree', 'fichier', 'rapport',
        'quelle', 'pourquoi', 'comment', 'avec', 'pour', 'votre', 'beaucoup',
        'bonsoir', 'veuillez', 'sil', 'vous', 'elle', 'nous', 'ils', 'etre', 'avoir',
        'faire', 'mon', 'ma', 'mes', 'ton', 'ta', 'tes', 'nos', 'vos', 'leurs',
        'alors', 'encore', 'aussi', 'mais', 'donc', 'bien', 'tout', 'tous', 'sans',
        'sous', 'apres', 'avant', 'quand', 'si', 'non', 'oui', 'peut', 'faut',
        # French words that carry no English meaning, and the ones this build
        # needs to tell a French request from an English one.
        'le', 'les', 'une', 'du', 'des', 'aux', 'ses', 'cet', 'cette', 'ces',
        'est', 'sont', 'dans', 'sur', 'au', 'tres', 'combien', 'quel', 'quels',
        'quelles', 'ne', 'pas', 'moins', 'peu', 'ensuite', 'enfin', 'puis', 'chez',
        'vers', 'entre', 'depuis', 'pendant', 'hier', 'aujourdhui', 'maintenant',
        'toujours', 'jamais', 'rien', 'personne', 'chose', 'il', 'elles',
        'je', 'tu', 'notre', 'memoire', 'courriel', 'bloc', 'processus', 'serveur',
        'reunion', 'medecin', 'demain', 'etat', 'commande', 'equipe', 'actualites',
        'nomme', 'appelle', 'occupation', 'disque', 'libre', 'reste', 'temps',
        'pluie', 'faites', 'lancer', 'lance', 'aller', 'allez', 'ete',
        'envoyez', 'envoyer', 'creez', 'ouvrez', 'ouvrir', 'cherchez', 'chercher',
        'mettez', 'mettre', 'rappelez', 'rappeler', 'listez', 'lister', 'televersez',
        'televerser', 'verifiez', 'verifier', 'ecrivez', 'ecrire', 'rappel',
    }
)

#: The French imperative ending. A word that ends in it is a French command,
#: and no English word does.
FRENCH_IMPERATIVE_SUFFIX = 'ez'

#: Distinctive English words.
ENGLISH_MARKERS = frozenset(
    {
        'hello', 'hey', 'please', 'thank', 'thanks', 'check', 'create', 'report',
        'status', 'file', 'computer', 'settings', 'open', 'close', 'start', 'stop',
        'show', 'list', 'what', 'where', 'when', 'why', 'how', 'help', 'jarvis',
        'system', 'workspace', 'desktop', 'browser', 'voice', 'cancel', 'delete',
        'rename', 'write', 'read', 'run', 'give', 'tell', 'make', 'need', 'want',
        'will', 'tomorrow', 'rain', 'remind', 'reminder', 'meeting', 'memory',
        'much', 'right', 'now', 'written', 'called', 'machine', 'bring', 'forecast',
        'week', 'send', 'mail', 'disk', 'usage', 'process', 'server', 'drive',
        'upload', 'note', 'notes', 'name', 'named', 'call', 'doctor', 'pc', 'box',
        'writeup', 'made', 'free', 'used', 'total', 'launch', 'today', 'new',
        'folder', 'text', 'line', 'page', 'view', 'window', 'app', 'search',
        'email', 'subject', 'message', 'reply', 'attach', 'state', 'cpu',
        'temperature', 'battery', 'uptime', 'network', 'address', 'printer',
        'exit', 'menu', 'toolbar', 'print', 'undo', 'redo', 'copy',
        'paste', 'saved', 'summary', 'lunch', 'dinner',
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
    """Score the text against each supported language.

    A Tanglish particle outweighs the English vocabulary a Tanglish sentence
    borrows, because that borrowing is exactly what makes a sentence Tanglish
    and not English. French is recognised by its own words and by the shape of
    its imperatives. English is what is left when nothing else is there.
    """
    scores: dict[str, float] = {language: 0.0 for language in SUPPORTED_LANGUAGES}

    tamil_chars = len(TAMIL_SCRIPT.findall(text))
    letters = len(_WORDS.findall(text))
    if tamil_chars:
        scores['ta'] = round(min(3.0, tamil_chars / 2.0), 4)
        if letters:
            scores['ta'] = round(min(3.0, tamil_chars / letters * 3.0), 4)
        return scores

    words = {word.lower() for word in _WORDS.findall(text)}
    tanglish_structural = len(words & TANGLISH_STRUCTURAL)
    tanglish_structural += sum(
        1 for word in words
        if word not in TANGLISH_STRUCTURAL and word.endswith(TANGLISH_SUFFIXES)
    )
    tanglish_vocab = len(words & TANGLISH_MARKERS)
    french_hits = len(words & FRENCH_MARKERS)
    french_imperatives = sum(
        1 for word in words if word.endswith(FRENCH_IMPERATIVE_SUFFIX)
    )
    english_hits = len(words & ENGLISH_MARKERS)
    accents = sum(1 for char in text if char in FRENCH_ACCENTS)

    if tanglish_structural:
        scores['tanglish'] = round(
            3.0 * min(tanglish_structural, 2) + 0.5 * tanglish_vocab, 4
        )
        # The English vocabulary in a Tanglish sentence is borrowed, so it is
        # reported but it cannot outweigh the particle that makes the sentence
        # Tanglish. The English score is kept, because a caller may want to see
        # that the sentence is mixed.
        scores['en'] = round(min(float(english_hits), 2.5), 4)
    else:
        scores['tanglish'] = round(0.5 * tanglish_vocab, 4)
        scores['en'] = round(english_hits, 4)

    scores['fr'] = round(
        1.25 * french_hits
        + 0.5 * french_imperatives
        + (0.5 if accents else 0.0),
        4,
    )
    return scores
