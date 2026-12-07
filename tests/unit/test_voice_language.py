"""Automatic language detection for Tamil, Tanglish, English and French."""

from __future__ import annotations

from jarvis.voice.language import SUPPORTED_LANGUAGES, detect_language, normalise_language


def test_tamil_script_is_detected():
    result = detect_language('வணக்கம், என் பெயர் ஜார்விஸ்')
    assert result.language == 'ta'
    assert result.confidence > 0
    assert result.method == 'text'


def test_tanglish_is_detected():
    result = detect_language('vanakkam, epdi irukka?')
    assert result.language == 'tanglish'
    assert result.confidence > 0


def test_french_is_detected():
    result = detect_language('bonjour, cree un rapport systeme')
    assert result.language == 'fr'
    assert result.confidence > 0


def test_english_is_detected():
    result = detect_language('please check my computer status')
    assert result.language == 'en'
    assert result.confidence > 0


def test_the_language_with_the_strongest_signal_wins():
    result = detect_language('check my computer status merci')
    assert result.language == 'en'


def test_an_empty_transcript_detects_nothing():
    result = detect_language('')
    assert result.language is None
    assert result.confidence == 0.0
    assert result.method == 'none'


def test_a_transcript_without_a_signal_detects_nothing():
    result = detect_language('xyzzy plugh')
    assert result.language is None
    assert result.reason


def test_an_unknown_script_detects_nothing():
    result = detect_language('こんにちは')
    assert result.language is None


def test_the_audio_metadata_wins_over_the_text():
    result = detect_language('hello there', {'language': 'ta-IN'})
    assert result.language == 'ta'
    assert result.method == 'audio_metadata'
    assert result.confidence > 0.9


def test_an_unsupported_metadata_language_is_ignored():
    result = detect_language('please check my computer status', {'language': 'de-DE'})
    assert result.language == 'en'
    assert result.method == 'text'


def test_a_tanglish_particle_outweighs_the_english_vocabulary_it_borrows():
    """"computer status check pannunga" is Tanglish, not English."""
    result = detect_language('computer status check pannunga')
    assert result.language == 'tanglish'
    # The English words are still reported: the sentence is mixed, and a
    # caller may want to see that.
    assert result.scores['en'] > 0


def test_a_tamil_article_says_tanglish_even_with_english_words_around():
    assert detect_language('oru system report venum').language == 'tanglish'
    assert detect_language('ravikku oru report mail anuppu').language == 'tanglish'
    assert detect_language('notes enna oru file venum').language == 'tanglish'


def test_a_french_command_is_french_and_not_english():
    assert detect_language('creez un rapport systeme').language == 'fr'
    assert detect_language('lancer la commande d occupation du disque dans cmd').language == 'fr'
    assert detect_language('mettez le fichier sur le serveur').language == 'fr'


def test_the_scores_are_reported():
    result = detect_language('vanakkam, please check')
    assert result.scores['tanglish'] > 0
    assert result.scores['en'] > 0


def test_a_language_tag_is_normalised():
    assert normalise_language('ta-IN') == 'ta'
    assert normalise_language('FR_fr') == 'fr'
    assert normalise_language('tanglish') == 'tanglish'
    assert normalise_language('de') is None
    assert normalise_language(None) is None
    assert normalise_language('') is None


def test_only_the_supported_languages_are_claimed():
    assert SUPPORTED_LANGUAGES == ('en', 'fr', 'ta', 'tanglish')
