"""Core text extraction, normalization, and matching engine for Anki Typing Free."""

from .matcher import CardTextIndex, MatchResult, MatchStatus, MatcherConfig, match_input
from .normalizer import normalize_text
from .text_extractor import extract_card_regions, extract_text_regions

__all__ = [
    "CardTextIndex",
    "MatchResult",
    "MatchStatus",
    "MatcherConfig",
    "extract_card_regions",
    "extract_text_regions",
    "match_input",
    "normalize_text",
]
