"""Configuration loader/saver with safe defaults for Anki Typing Free."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional

from .core import MatcherConfig

VALID_ANSWER_DOUBLE_SPACE_ACTIONS = frozenset({"none", "easy", "good", "hard", "again"})


@dataclass
class AddonConfig:
    toggle_input_mode_shortcut: str = "Ctrl+L"
    toggle_bar_shortcut: str = "Ctrl+Shift+T"
    double_space_flip: bool = True
    double_space_answer_action: str = "good"
    double_space_interval_ms: int = 320
    rating_shortcuts_enabled: bool = True
    shortcut_easy: str = "Alt+Q"
    shortcut_good: str = "Alt+W"
    shortcut_hard: str = "Alt+E"
    shortcut_again: str = "Alt+R"
    shortcut_replay_audio: str = "Alt+A"
    shortcut_undo: str = "Alt+Z"
    shortcut_toggle_mute: str = "Alt+S"
    shortcut_clear_input: str = "Ctrl+U"
    clear_on_match: bool = True
    clear_on_mismatch: bool = False
    case_sensitive: bool = False
    loose_punctuation: bool = False
    strict_whole_word: bool = False
    sound_enabled: bool = True
    key_sound_enabled: bool = True
    success_sound_enabled: bool = True
    error_sound_enabled: bool = True
    sound_volume: float = 0.75
    font_size: int = 15
    show_session_stats: bool = True
    show_shortcut_hints: bool = True
    match_inflections: bool = True

    def to_matcher_config(self) -> MatcherConfig:
        return MatcherConfig(
            case_sensitive=self.case_sensitive,
            loose_punctuation=self.loose_punctuation,
            strict_whole_word=self.strict_whole_word,
            match_inflections=self.match_inflections,
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Optional[Dict[str, Any]]) -> "AddonConfig":
        defaults = cls()
        if not isinstance(raw, dict):
            return defaults

        def _bool(key: str, default: bool) -> bool:
            return bool(raw.get(key, default))

        def _str(key: str, default: str, allow_empty: bool = False) -> str:
            if key not in raw:
                return default
            val = raw.get(key)
            if not isinstance(val, str):
                return default
            cleaned = val.strip()
            if not cleaned and not allow_empty:
                return default
            return cleaned

        def _int(key: str, default: int, lo: int, hi: int) -> int:
            try:
                return max(lo, min(hi, int(raw.get(key, default))))
            except (TypeError, ValueError):
                return default

        def _float(key: str, default: float, lo: float, hi: float) -> float:
            try:
                return max(lo, min(hi, float(raw.get(key, default))))
            except (TypeError, ValueError):
                return default

        ans_action = _str(
            "double_space_answer_action", defaults.double_space_answer_action
        ).lower()
        if ans_action not in VALID_ANSWER_DOUBLE_SPACE_ACTIONS:
            ans_action = defaults.double_space_answer_action

        return cls(
            toggle_input_mode_shortcut=_str(
                "toggle_input_mode_shortcut", defaults.toggle_input_mode_shortcut
            ),
            toggle_bar_shortcut=_str(
                "toggle_bar_shortcut", defaults.toggle_bar_shortcut
            ),
            double_space_flip=_bool("double_space_flip", defaults.double_space_flip),
            double_space_answer_action=ans_action,
            double_space_interval_ms=_int(
                "double_space_interval_ms", defaults.double_space_interval_ms, 120, 800
            ),
            rating_shortcuts_enabled=_bool(
                "rating_shortcuts_enabled", defaults.rating_shortcuts_enabled
            ),
            shortcut_easy=_str("shortcut_easy", defaults.shortcut_easy, allow_empty=True),
            shortcut_good=_str("shortcut_good", defaults.shortcut_good, allow_empty=True),
            shortcut_hard=_str("shortcut_hard", defaults.shortcut_hard, allow_empty=True),
            shortcut_again=_str("shortcut_again", defaults.shortcut_again, allow_empty=True),
            shortcut_replay_audio=_str(
                "shortcut_replay_audio", defaults.shortcut_replay_audio, allow_empty=True
            ),
            shortcut_undo=_str("shortcut_undo", defaults.shortcut_undo, allow_empty=True),
            shortcut_toggle_mute=_str(
                "shortcut_toggle_mute", defaults.shortcut_toggle_mute, allow_empty=True
            ),
            shortcut_clear_input=_str(
                "shortcut_clear_input", defaults.shortcut_clear_input, allow_empty=True
            ),
            clear_on_match=_bool("clear_on_match", defaults.clear_on_match),
            clear_on_mismatch=_bool("clear_on_mismatch", defaults.clear_on_mismatch),
            case_sensitive=_bool("case_sensitive", defaults.case_sensitive),
            loose_punctuation=_bool("loose_punctuation", defaults.loose_punctuation),
            strict_whole_word=_bool("strict_whole_word", defaults.strict_whole_word),
            match_inflections=_bool("match_inflections", defaults.match_inflections),
            sound_enabled=_bool("sound_enabled", defaults.sound_enabled),
            key_sound_enabled=_bool("key_sound_enabled", defaults.key_sound_enabled),
            success_sound_enabled=_bool(
                "success_sound_enabled", defaults.success_sound_enabled
            ),
            error_sound_enabled=_bool(
                "error_sound_enabled", defaults.error_sound_enabled
            ),
            sound_volume=_float("sound_volume", defaults.sound_volume, 0.0, 1.0),
            font_size=_int("font_size", defaults.font_size, 11, 28),
            show_session_stats=_bool("show_session_stats", defaults.show_session_stats),
            show_shortcut_hints=_bool(
                "show_shortcut_hints", defaults.show_shortcut_hints
            ),
        )
