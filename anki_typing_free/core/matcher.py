"""Matching engine for Anki Typing Free."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, List, Optional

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


@dataclass(frozen=True)
class MatchResult:
    """Result returned by the matcher (never exposes back-side answer text)."""

    status: MatchStatus
    matched_side: Optional[str] = None  # "front", "back", "both", or None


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


def match_input(
    user_input: str,
    card_index: Optional[CardTextIndex],
    config: Optional[MatcherConfig] = None,
) -> MatchResult:
    """Validate user input against the current card's front and back regions.

    - Empty or whitespace-only input returns ``MatchStatus.EMPTY`` (never an error).
    - Missing or unavailable card text returns ``MatchStatus.UNAVAILABLE``.
    - Otherwise returns ``MATCHED`` if the normalized input appears continuously
      inside any single front or back region, else ``UNMATCHED``.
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

    if in_front and in_back:
        return MatchResult(status=MatchStatus.MATCHED, matched_side="both")
    if in_front:
        return MatchResult(status=MatchStatus.MATCHED, matched_side="front")
    if in_back:
        return MatchResult(status=MatchStatus.MATCHED, matched_side="back")

    return MatchResult(status=MatchStatus.UNMATCHED)
