"""Matching engine for Anki Typing Free."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, List, Optional

from .inflection import tokens_match_inflection
from .normalizer import normalize_text
from .text_extractor import extract_card_regions


class MatchStatus(str, Enum):
    """Outcome of a single Enter-triggered validation."""

    MATCHED = "matched"
    UNMATCHED = "unmatched"
    EMPTY = "empty"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class MatcherConfig:
    """Configurable matching rules."""

    case_sensitive: bool = False
    loose_punctuation: bool = False
    strict_whole_word: bool = False
    match_inflections: bool = True


@dataclass(frozen=True)
class MatchResult:
    """Result returned by the matcher (never exposes back-side answer text)."""

    status: MatchStatus
    matched_side: Optional[str] = None  # "front", "back", "both", or None
    matched_via_inflection: bool = False


@dataclass
class CardTextIndex:
    """Pre-extracted text regions for a single Anki card."""

    card_id: Optional[int]
    front_regions: List[str] = field(default_factory=list)
    back_regions: List[str] = field(default_factory=list)
    available: bool = True

    @classmethod
    def from_html(
        cls,
        card_id: Optional[int],
        front_html: str,
        back_html: str,
    ) -> "CardTextIndex":
        front_regions, back_regions = extract_card_regions(front_html, back_html)
        available = bool(front_regions or back_regions)
        return cls(
            card_id=card_id,
            front_regions=front_regions,
            back_regions=back_regions,
            available=available,
        )

    @classmethod
    def unavailable(cls, card_id: Optional[int] = None) -> "CardTextIndex":
        return cls(card_id=card_id, front_regions=[], back_regions=[], available=False)


_WORD_CHAR_RE = re.compile(r"\w", flags=re.UNICODE)
_TOKEN_RE = re.compile(r"\w+(?:'\w+)*(?:(?<=[sS])'(?!\w))?")
_ENGLISH_TOKEN_RE = re.compile(r"[a-z]+(?:'[a-z]+)*(?:(?<=s)')?", re.ASCII | re.IGNORECASE)
_HYPHEN_OR_SPACE_RE = re.compile(r"[ -]+")


def _matches_region(
    query_norm: str,
    region_norm: str,
    *,
    strict_whole_word: bool,
) -> bool:
    """Check if normalized query occurs continuously inside a normalized region."""
    if not query_norm or not region_norm:
        return False

    if not strict_whole_word:
        return query_norm in region_norm

    # Strict whole-word boundary check:
    # Only enforce a word boundary on edges where query begins/ends with a word char.
    prefix = r"(?<!\w)" if _WORD_CHAR_RE.match(query_norm[0]) else ""
    suffix = r"(?!\w)" if _WORD_CHAR_RE.match(query_norm[-1]) else ""
    pattern = f"{prefix}{re.escape(query_norm)}{suffix}"
    return re.search(pattern, region_norm, flags=re.UNICODE) is not None


def _matches_any(
    query_norm: str,
    regions: Iterable[str],
    config: MatcherConfig,
) -> bool:
    for region in regions:
        region_norm = normalize_text(
            region,
            case_sensitive=config.case_sensitive,
            loose_punctuation=config.loose_punctuation,
        )
        if _matches_region(
            query_norm,
            region_norm,
            strict_whole_word=config.strict_whole_word,
        ):
            return True
    return False


def _case_shape(token: str) -> Optional[str]:
    if token.islower():
        return "lower"
    if token.isupper():
        return "upper"
    if token[0].isupper() and token[1:].islower():
        return "title"
    return None


def _inflection_pair_matches(query: str, region: str, *, case_sensitive: bool) -> bool:
    if query == region:
        return True
    if not (_ENGLISH_TOKEN_RE.fullmatch(query) and _ENGLISH_TOKEN_RE.fullmatch(region)):
        return False
    if case_sensitive:
        shape = _case_shape(query)
        if query.lower() == region.lower() or shape is None or shape != _case_shape(region):
            return False
    return tokens_match_inflection(query, region)


def _token_gaps(text: str, matches: List[re.Match[str]]) -> List[str]:
    return [
        _HYPHEN_OR_SPACE_RE.sub(" ", text[left.end():right.start()])
        for left, right in zip(matches, matches[1:])
    ]


def _matches_any_inflection(
    query_norm: str,
    regions: Iterable[str],
    config: MatcherConfig,
) -> bool:
    query_matches = list(_TOKEN_RE.finditer(query_norm))
    query_tokens = [match.group() for match in query_matches]
    if not any(_ENGLISH_TOKEN_RE.fullmatch(token) for token in query_tokens):
        return False

    prefix = query_norm[:query_matches[0].start()]
    suffix = query_norm[query_matches[-1].end():]
    query_gaps = _token_gaps(query_norm, query_matches)
    count = len(query_tokens)

    for region in regions:
        # Keep apostrophes in English tokens even when other punctuation is loose.
        region_norm = normalize_text(region, case_sensitive=config.case_sensitive)
        region_matches = list(_TOKEN_RE.finditer(region_norm))
        region_gaps = _token_gaps(region_norm, region_matches)
        for start in range(len(region_matches) - count + 1):
            window = region_matches[start:start + count]
            if not config.loose_punctuation and (
                query_gaps != region_gaps[start:start + count - 1]
                or not region_norm.endswith(prefix, 0, window[0].start())
                or not region_norm.startswith(suffix, window[-1].end())
            ):
                continue

            region_tokens = [match.group() for match in window]
            if query_tokens != region_tokens and all(
                _inflection_pair_matches(query_token, region_token, case_sensitive=config.case_sensitive)
                for query_token, region_token in zip(query_tokens, region_tokens)
            ):
                return True
    return False


def match_input(
    user_input: str,
    card_index: Optional[CardTextIndex],
    config: Optional[MatcherConfig] = None,
) -> MatchResult:
    """Validate user input against the current card's front and back regions.

    - Empty or whitespace-only input returns ``MatchStatus.EMPTY`` (never an error).
    - Missing or unavailable card text returns ``MatchStatus.UNAVAILABLE``.
    - Otherwise returns ``MATCHED`` if the normalized input appears continuously
      inside any single front or back region or matches its English inflections.
    """
    cfg = config or MatcherConfig()

    # Empty input check comes first (or after checking whitespace) per T14.
    if user_input is None or not user_input.strip():
        return MatchResult(status=MatchStatus.EMPTY)

    if card_index is None or not card_index.available:
        return MatchResult(status=MatchStatus.UNAVAILABLE)

    query_norm = normalize_text(
        user_input,
        case_sensitive=cfg.case_sensitive,
        loose_punctuation=cfg.loose_punctuation,
    )
    if not query_norm:
        # e.g., user typed only punctuation in loose_punctuation mode
        return MatchResult(status=MatchStatus.EMPTY)

    in_front = _matches_any(query_norm, card_index.front_regions, cfg)
    in_back = _matches_any(query_norm, card_index.back_regions, cfg)

    matched_via_inflection = False
    if not (in_front or in_back) and cfg.match_inflections:
        # Loose normalization for exact matching splits apostrophes. Keep them
        # for the fallback so contractions and possessives stay whole.
        if cfg.loose_punctuation:
            query_norm = normalize_text(user_input, case_sensitive=cfg.case_sensitive)
        in_front = _matches_any_inflection(query_norm, card_index.front_regions, cfg)
        in_back = _matches_any_inflection(query_norm, card_index.back_regions, cfg)
        matched_via_inflection = in_front or in_back

    if in_front and in_back:
        matched_side = "both"
    elif in_front:
        matched_side = "front"
    elif in_back:
        matched_side = "back"
    else:
        return MatchResult(status=MatchStatus.UNMATCHED)

    return MatchResult(
        status=MatchStatus.MATCHED,
        matched_side=matched_side,
        matched_via_inflection=matched_via_inflection,
    )
