"""Text normalisation that does not lose a language.

Tamil is written in several equivalent Unicode forms: a sequence of letters and a
combining sign can be stored either way, and the two look identical but are not
equal. Comparing them without normalising first makes a word match depend on how
somebody typed it, which is a measurement artefact and a real defect when the text
comes from speech recognition.

This module lives outside the voice package on purpose: the voice package may only
import a short list of standard modules, and this is not one of them.
"""

from __future__ import annotations

import unicodedata


def normalise_text(text: str) -> str:
    """The comparable form of a piece of text.

    The composed form is used, so that a word typed in one form matches the same
    word typed in another, and the result is lowercased for comparison. The
    original text is never modified; only the comparison form is.
    """
    if not isinstance(text, str):
        return ''
    return unicodedata.normalize('NFC', text).casefold()
