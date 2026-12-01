"""Embedded compact typing bar and shortcut-isolated QLineEdit for Anki Reviewer."""

from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

from aqt.qt import (
    QEvent,
    QFrame,
    QHBoxLayout,
    QKeyEvent,
    QKeySequence,
    QLabel,
    QLineEdit,
    QPushButton,
    Qt,
    QVBoxLayout,
    pyqtSignal,
)

from ..audio import SoundEngine
from ..config_manager import AddonConfig
from .styles import build_bar_stylesheet

# Qt6 / Qt5 enum compatibility helpers
_Key = getattr(Qt, "Key", Qt)
_Mod = getattr(Qt, "KeyboardModifier", Qt)
_EventType = getattr(QEvent, "Type", QEvent)
_FocusPolicy = getattr(Qt, "FocusPolicy", Qt)
_SeqMatch = getattr(QKeySequence, "SequenceMatch", QKeySequence)

_ANSWER_ACTION_LABELS: Dict[str, str] = {
    "easy": "简单",
    "good": "良好",
    "hard": "困难",
    "again": "重来",
}


def _event_to_sequence(event: QKeyEvent) -> Optional[QKeySequence]:
    """Convert a QKeyEvent into a comparable single-step QKeySequence."""
    key = event.key()
    if key in (
        _Key.Key_Control,
        _Key.Key_Shift,
        _Key.Key_Alt,
        _Key.Key_Meta,
        _Key.Key_unknown,
        0,
    ):
        return None
    mods = event.modifiers()
    # Mask out KeypadModifier / GroupSwitchModifier so matching is consistent
    clean_mods = mods & (
        _Mod.ControlModifier
        | _Mod.AltModifier
        | _Mod.ShiftModifier
        | _Mod.MetaModifier
    )
    try:
        mod_int = int(clean_mods.value) if hasattr(clean_mods, "value") else int(clean_mods)
        key_int = int(key.value) if hasattr(key, "value") else int(key)
        return QKeySequence(mod_int | key_int)
    except Exception:
        return None


def _seq_exact_match(pressed: Optional[QKeySequence], target: QKeySequence) -> bool:
    if pressed is None or target.isEmpty():
        return False
    try:
        return pressed.matches(target) == _SeqMatch.ExactMatch
    except Exception:
        return False


class TypingLineEdit(QLineEdit):
    """Custom QLineEdit with strict Anki shortcut isolation, double-Space flip/rate,
    mechanical keystroke audio, and fully configurable Input Mode shortcuts."""

    submitRequested = pyqtSignal(str)
    doubleSpaceRequested = pyqtSignal()
    ratingRequested = pyqtSignal(str)  # "easy" | "good" | "hard" | "again"
    replayAudioRequested = pyqtSignal()
    undoRequested = pyqtSignal()
    toggleMuteRequested = pyqtSignal()
    exitInputModeRequested = pyqtSignal()

    def __init__(
        self,
        sound_engine: SoundEngine,
        config: AddonConfig,
        parent: Optional[QFrame] = None,
    ) -> None:
        super().__init__(parent)
        self._sound = sound_engine
        self._config = config
        self._last_space_ms: Optional[float] = None
        self._passthrough_sequences: List[QKeySequence] = []
        self._action_bindings: List[Tuple[QKeySequence, str]] = []
        self.setObjectName("TypingInput")
        self.setFocusPolicy(_FocusPolicy.StrongFocus)
        self.setPlaceholderText("随手输入当前卡片中的单词、词组或例句，按 Enter 校验…")
        self.update_config(config)

    def update_config(self, config: AddonConfig) -> None:
        self._config = config
        self._passthrough_sequences = []
        for seq_str in (
            config.toggle_input_mode_shortcut,
            config.toggle_bar_shortcut,
        ):
            if seq_str:
                self._passthrough_sequences.append(QKeySequence(seq_str))

        bindings: List[Tuple[QKeySequence, str]] = []
        if config.rating_shortcuts_enabled:
            for seq_str, action in (
                (config.shortcut_easy, "easy"),
                (config.shortcut_good, "good"),
                (config.shortcut_hard, "hard"),
                (config.shortcut_again, "again"),
            ):
                if seq_str:
                    bindings.append((QKeySequence(seq_str), action))
        for seq_str, action in (
            (config.shortcut_replay_audio, "replay_audio"),
            (config.shortcut_undo, "undo"),
            (config.shortcut_toggle_mute, "toggle_mute"),
            (config.shortcut_clear_input, "clear_input"),
        ):
            if seq_str:
                bindings.append((QKeySequence(seq_str), action))
        self._action_bindings = bindings

    def reset_double_space(self) -> None:
        self._last_space_ms = None

    def _matches_passthrough(self, event: QKeyEvent) -> bool:
        """Allow global toggle shortcuts (Ctrl+L, Ctrl+Shift+T) to reach QShortcut."""
        pressed = _event_to_sequence(event)
        for seq in self._passthrough_sequences:
            if _seq_exact_match(pressed, seq):
                return True
        return False

    def _match_input_mode_action(self, event: QKeyEvent) -> Optional[str]:
        pressed = _event_to_sequence(event)
        for seq, action in self._action_bindings:
            if _seq_exact_match(pressed, seq):
                return action
        return None

    def event(self, ev: QEvent) -> bool:
        # Claim ShortcutOverride so Anki's main-window single-key or Alt shortcuts
        # never hijack typing, Space, 1-4, Enter, Esc, or Input Mode shortcuts while focused.
        if ev.type() == _EventType.ShortcutOverride:
            if isinstance(ev, QKeyEvent):
                if self._matches_passthrough(ev):
                    return False
                ev.accept()
                return True
        return super().event(ev)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        mods = event.modifiers()

        has_ctrl = bool(mods & _Mod.ControlModifier)
        has_alt = bool(mods & _Mod.AltModifier)
        has_meta = bool(mods & _Mod.MetaModifier)

        # Escape exits Input Mode and restores Anki reviewer focus
        if key == _Key.Key_Escape and not has_ctrl and not has_alt:
            self._last_space_ms = None
            event.accept()
            self.exitInputModeRequested.emit()
            return

        # Configurable Input Mode shortcuts (Alt+Q/W/E/R, Alt+A/Z/S, Ctrl+U, etc.)
        action = self._match_input_mode_action(event)
        if action is not None:
            self._last_space_ms = None
            event.accept()
            if action in ("easy", "good", "hard", "again"):
                self.ratingRequested.emit(action)
            elif action == "replay_audio":
                self.replayAudioRequested.emit()
            elif action == "undo":
                self.undoRequested.emit()
            elif action == "toggle_mute":
                self.toggleMuteRequested.emit()
            elif action == "clear_input":
                self.clear()
                self._sound.play_backspace()
            return

        # Enter / Return triggers validation (never Anki flip/rate)
        if key in (_Key.Key_Return, _Key.Key_Enter) and not has_ctrl and not has_alt:
            self._last_space_ms = None
            if not event.isAutoRepeat():
                self._sound.play_enter()
            event.accept()
            self.submitRequested.emit(self.text())
            return

        # Space: single press types space; quick double-Space flips (question) or rates (answer)
        double_space_active = (
            self._config.double_space_flip
            or self._config.double_space_answer_action != "none"
        )
        if key == _Key.Key_Space and not has_ctrl and not has_alt and not has_meta:
            if not event.isAutoRepeat() and double_space_active:
                now_ms = time.monotonic() * 1000.0
                if (
                    self._last_space_ms is not None
                    and (now_ms - self._last_space_ms) <= self._config.double_space_interval_ms
                ):
                    self._last_space_ms = None
                    # Remove the single space inserted by the first tap
                    pos = self.cursorPosition()
                    txt = self.text()
                    if pos > 0 and txt[pos - 1] == " ":
                        self.backspace()
                    self._sound.play_space()
                    event.accept()
                    self.doubleSpaceRequested.emit()
                    return
                self._last_space_ms = now_ms
            if not event.isAutoRepeat():
                self._sound.play_space()
            super().keyPressEvent(event)
            event.accept()
            return

        # Backspace / Delete
        if key in (_Key.Key_Backspace, _Key.Key_Delete):
            self._last_space_ms = None
            if not event.isAutoRepeat():
                self._sound.play_backspace()
            super().keyPressEvent(event)
            event.accept()
            return

        # Any other key resets double-space window
        if key not in (_Key.Key_Shift, _Key.Key_Control, _Key.Key_Alt, _Key.Key_Meta):
            self._last_space_ms = None

        # Regular printable character keystroke -> mechanical sound
        if (
            not has_ctrl
            and not has_alt
            and not has_meta
            and not event.isAutoRepeat()
            and event.text()
            and event.text().isprintable()
        ):
            self._sound.play_key()

        super().keyPressEvent(event)
        event.accept()


class TypingFeedbackBar(QFrame):
    """Compact bottom panel embedded between Anki's card webview and answer bar."""

    toggleInputModeClicked = pyqtSignal()
    toggleMuteClicked = pyqtSignal()
    settingsClicked = pyqtSignal()

    def __init__(
        self,
        sound_engine: SoundEngine,
        config: AddonConfig,
        night_mode: bool = False,
        parent: Optional[QFrame] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("TypingFeedbackBar")
        self._config = config
        self._night_mode = night_mode
        self._input_mode_active = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 7, 12, 6)
        outer.setSpacing(3)

        # Row 1: Mode badge | Input field | Feedback badge | Stats | Mute | Settings
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        self.mode_btn = QPushButton("○ 输入模式 (Ctrl+L)")
        self.mode_btn.setObjectName("ModeToggleBtn")
        self.mode_btn.setProperty("modeActive", "false")
        self.mode_btn.setFocusPolicy(_FocusPolicy.NoFocus)
        self.mode_btn.setToolTip("开启/关闭持久输入模式（开启后切换卡片自动保持输入状态）")
        self.mode_btn.clicked.connect(self.toggleInputModeClicked.emit)
        row.addWidget(self.mode_btn)

        self.input_edit = TypingLineEdit(sound_engine, config, self)
        row.addWidget(self.input_edit, 1)

        self.feedback_label = QLabel("")
        self.feedback_label.setObjectName("FeedbackBadge")
        self.feedback_label.setProperty("feedbackState", "idle")
        self.feedback_label.setVisible(False)
        row.addWidget(self.feedback_label)

        self.stats_label = QLabel("")
        self.stats_label.setObjectName("StatsLabel")
        self.stats_label.setVisible(False)
        row.addWidget(self.stats_label)

        self.mute_btn = QPushButton("🔊")
        self.mute_btn.setObjectName("IconBtn")
        self.mute_btn.setFocusPolicy(_FocusPolicy.NoFocus)
        self.mute_btn.setToolTip("静音/开启机械键盘音效")
        self.mute_btn.clicked.connect(self.toggleMuteClicked.emit)
        row.addWidget(self.mute_btn)

        self.settings_btn = QPushButton("⚙")
        self.settings_btn.setObjectName("IconBtn")
        self.settings_btn.setFocusPolicy(_FocusPolicy.NoFocus)
        self.settings_btn.setToolTip("打开 Typing Free 设置与快捷键配置")
        self.settings_btn.clicked.connect(self.settingsClicked.emit)
        row.addWidget(self.settings_btn)

        outer.addLayout(row)

        # Row 2: Dynamic shortcut hint bar
        self.hint_label = QLabel("")
        self.hint_label.setObjectName("ShortcutHintLabel")
        outer.addWidget(self.hint_label)

        self.apply_config(config)
        self.apply_theme(night_mode)

    def _repolish(self, widget: object) -> None:
        style = widget.style()  # type: ignore[attr-defined]
        if style is not None:
            style.unpolish(widget)
            style.polish(widget)

    def apply_theme(self, night_mode: bool) -> None:
        self._night_mode = night_mode
        self.setStyleSheet(build_bar_stylesheet(night_mode, self._config.font_size))

    def apply_config(self, config: AddonConfig) -> None:
        self._config = config
        self.input_edit.update_config(config)
        self.setStyleSheet(build_bar_stylesheet(self._night_mode, config.font_size))
        self.mute_btn.setText("🔊" if config.sound_enabled else "🔇")
        mute_key = config.shortcut_toggle_mute or "未设置"
        self.mute_btn.setToolTip(f"静音/开启机械键盘音效 ({mute_key})")
        self._refresh_mode_button()
        self._refresh_hints()
        self.stats_label.setVisible(config.show_session_stats and bool(self.stats_label.text()))

    def _refresh_mode_button(self) -> None:
        key = self._config.toggle_input_mode_shortcut or "Ctrl+L"
        if self._input_mode_active:
            self.mode_btn.setText(f"● 输入模式 ON ({key})")
            self.mode_btn.setProperty("modeActive", "true")
        else:
            self.mode_btn.setText(f"○ 输入模式 ({key})")
            self.mode_btn.setProperty("modeActive", "false")
        self._repolish(self.mode_btn)

    def _refresh_hints(self) -> None:
        cfg = self._config
        parts = ["Enter 校验"]

        # Double-Space summary
        ds_actions: List[str] = []
        if cfg.double_space_flip:
            ds_actions.append("翻面")
        ans_label = _ANSWER_ACTION_LABELS.get(cfg.double_space_answer_action)
        if ans_label:
            ds_actions.append(ans_label)
        if ds_actions:
            parts.append(f"空格×2 {'/'.join(ds_actions)}")

        if cfg.rating_shortcuts_enabled:
            rating_items = [
                f"{seq}{lbl}"
                for seq, lbl in (
                    (cfg.shortcut_easy, "简单"),
                    (cfg.shortcut_good, "良好"),
                    (cfg.shortcut_hard, "困难"),
                    (cfg.shortcut_again, "重来"),
                )
                if seq
            ]
            if rating_items:
                parts.append(" ".join(rating_items))

        if cfg.shortcut_replay_audio:
            parts.append(f"{cfg.shortcut_replay_audio} 重播")
        if cfg.shortcut_undo:
            parts.append(f"{cfg.shortcut_undo} 撤销")
        if cfg.shortcut_toggle_mute:
            parts.append(f"{cfg.shortcut_toggle_mute} 静音")
        if cfg.shortcut_clear_input:
            parts.append(f"{cfg.shortcut_clear_input} 清空")
        parts.append("Esc 退出")

        self.hint_label.setText("  ·  ".join(parts))
        self.hint_label.setVisible(cfg.show_shortcut_hints)

    def set_input_mode_active(self, active: bool) -> None:
        self._input_mode_active = active
        self._refresh_mode_button()

    def set_feedback(self, state: str, message: str) -> None:
        """Update visual feedback state: 'idle', 'matched', 'unmatched', 'unavailable', 'info'."""
        self.input_edit.setProperty("feedbackState", state)
        self._repolish(self.input_edit)

        if state == "idle" or not message:
            self.feedback_label.setText("")
            self.feedback_label.setProperty("feedbackState", "idle")
            self.feedback_label.setVisible(False)
        else:
            self.feedback_label.setText(message)
            self.feedback_label.setProperty("feedbackState", state)
            self.feedback_label.setVisible(True)
        self._repolish(self.feedback_label)

    def update_stats(self, matched: int, total: int) -> None:
        if not self._config.show_session_stats or total <= 0:
            self.stats_label.setText("")
            self.stats_label.setVisible(False)
            return
        pct = int(round((matched / total) * 100))
        self.stats_label.setText(f"{matched}/{total} ({pct}%)")
        self.stats_label.setVisible(True)

    def reset_for_new_card(self) -> None:
        self.input_edit.clear()
        self.input_edit.reset_double_space()
        self.set_feedback("idle", "")
