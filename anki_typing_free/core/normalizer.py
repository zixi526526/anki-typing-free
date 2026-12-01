"""Text normalization utilities for Anki Typing Free."""

from __future__ import annotations

import re
import unicodedata

# Common space-like Unicode characters to treat as ordinary spaces.
_SPACE_TRANSLATION = str.maketrans(
    {
        "\u00a0": " ",  # NO-BREAK SPACE
        "\u1680": " ",
        "\u2000": " ",
        "\u2001": " ",
        "\u2002": " ",
        "\u2003": " ",
        "\u2004": " ",
        "\u2005": " ",
        "\u2006": " ",
        "\u2007": " ",
        "\u2008": " ",
        "\u2009": " ",
        "\u200a": " ",
        "\u202f": " ",  # NARROW NO-BREAK SPACE
        "\u205f": " ",
        "\u3000": " ",  # IDEOGRAPHIC SPACE
        "\u200b": "",   # ZERO WIDTH SPACE
        "\u200c": "",   # ZERO WIDTH NON-JOINER
        "\u200d": "",   # ZERO WIDTH JOINER
        "\ufeff": "",   # BOM / ZERO WIDTH NO-BREAK SPACE
        # Typographic quotes/apostrophes & dashes normalized to ASCII equivalents
        "\u2018": "'",  # LEFT SINGLE QUOTATION MARK
        "\u2019": "'",  # RIGHT SINGLE QUOTATION MARK
        "\u201a": "'",
        "\u201b": "'",
        "\u201c": '"',  # LEFT DOUBLE QUOTATION MARK
        "\u201d": '"',  # RIGHT DOUBLE QUOTATION MARK
        "\u201e": '"',
        "\u201f": '"',
        "\u2010": "-",  # HYPHEN
        "\u2011": "-",  # NON-BREAKING HYPHEN
        "\u2012": "-",  # FIGURE DASH
        "\u2013": "-",  # EN DASH
        "\u2014": "-",  # EM DASH
    }
)

_WHITESPACE_RE = re.compile(r"\s+")
# Punctuation stripped in loose punctuation mode (keeps letters, digits, underscores, whitespace).
_LOOSE_PUNCT_RE = re.compile(r"[^\w\s]", flags=re.UNICODE)


def normalize_text(
    text: str,
    *,
    case_sensitive: bool = False,
    loose_punctuation: bool = False,
) -> str:
    """Normalize text for matching according to configured rules.

    Steps:
    1. Unicode NFC normalization.
    2. Convert NBSP / Unicode spaces to ASCII space; remove zero-width chars;
       unify typographic quotes/apostrophes and dashes.
    3. Optionally strip punctuation when ``loose_punctuation`` is enabled.
    4. Collapse consecutive whitespace (spaces, tabs, newlines) to a single space
       and strip leading/trailing whitespace.
    5. Optionally fold case (case-insensitive by default).
    """
    if not text:
        return ""

    normalized = unicodedata.normalize("NFC", text)
    normalized = normalized.translate(_SPACE_TRANSLATION)

    if loose_punctuation:
        normalized = _LOOSE_PUNCT_RE.sub(" ", normalized)

    normalized = _WHITESPACE_RE.sub(" ", normalized).strip()

    if not case_sensitive:
        normalized = normalized.casefold()

    return normalized
