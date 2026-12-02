"""English inflection lookup using the bundled LemmInflect lexicon."""

from __future__ import annotations

import gzip
import os
import re
import threading
from typing import Dict, FrozenSet, Iterable, Optional, Set

_LEMMA_MAP: Optional[Dict[str, FrozenSet[str]]] = None
_KNOWN_WORDS: FrozenSet[str] = frozenset()
_LOAD_LOCK = threading.Lock()

_ASCII_WORD_RE = re.compile(r"[a-z]+")
_CONSONANT = "[b-df-hj-np-tv-z]"
_PLURAL_IES_RE = re.compile(_CONSONANT + r"ies$")
_DOUBLED_CONSONANT_RE = re.compile(rf"({_CONSONANT})\1$")


def _load_lexicon() -> None:
    global _LEMMA_MAP, _KNOWN_WORDS

    if _LEMMA_MAP is not None:
        return

    with _LOAD_LOCK:
        if _LEMMA_MAP is not None:
            return

        rows: Dict[str, Set[str]] = {}
        path = os.path.join(os.path.dirname(__file__), "data", "lemma_lu.csv.gz")
        with gzip.open(path, "rt", encoding="utf-8") as lexicon:
            for row in lexicon:
                word, _, lemmas = row.rstrip("\r\n").split(",", 2)
                if not word or " " in word:
                    continue
                rows.setdefault(word.lower(), set()).update(
                    lemma.lower() for lemma in lemmas.split("/") if lemma
                )

        known_words = set(rows)
        lemma_map = {}
        for word, lemmas in rows.items():
            lemma_map[word] = frozenset(lemmas)
            known_words.update(lemmas)

        _KNOWN_WORDS = frozenset(known_words)
        _LEMMA_MAP = lemma_map


def _regular_candidates(word: str) -> Iterable[str]:
    if len(word) >= 5 and _PLURAL_IES_RE.search(word):
        yield word[:-3] + "y"
        yield word[:-1]
    elif len(word) >= 5 and word.endswith(("ches", "shes", "xes", "zes", "sses")):
        yield word[:-2]
    elif len(word) >= 4 and word.endswith("s") and not word.endswith(("ss", "us")):
        yield word[:-1]
    elif len(word) >= 5 and word.endswith(("ed", "ing")):
        stem = word[:-2] if word.endswith("ed") else word[:-3]
        if len(stem) >= 3:
            yield stem
            yield stem + "e"
            if len(word) >= 6 and _DOUBLED_CONSONANT_RE.search(stem):
                yield stem[:-1]


def get_lemmas(token: str) -> FrozenSet[str]:
    """Return the lowercased token and its possible English base forms."""
    _load_lexicon()
    assert _LEMMA_MAP is not None

    word = token.lower()
    forms = {word}
    if len(word) > 3 and word.endswith("'s"):
        forms.add(word[:-2])
    elif len(word) > 3 and word.endswith("s'"):
        forms.add(word[:-1])

    for form in tuple(forms):
        forms.update(_LEMMA_MAP.get(form, ()))
        if form not in _KNOWN_WORDS and _ASCII_WORD_RE.fullmatch(form):
            # An unlisted form of a known word is more likely a typo.
            forms.update(
                candidate
                for candidate in _regular_candidates(form)
                if candidate and candidate not in _KNOWN_WORDS
            )

    return frozenset(forms)


def tokens_match_inflection(q_tok: str, r_tok: str) -> bool:
    """Check whether two tokens have a form or lemma in common."""
    return not get_lemmas(q_tok).isdisjoint(get_lemmas(r_tok))
