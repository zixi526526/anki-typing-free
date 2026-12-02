"""Main Anki Reviewer controller wiring gui_hooks, card extraction, persistent Input Mode,
shortcuts, audio feedback, and settings."""

from __future__ import annotations

import logging
from typing import Any, Optional

from aqt import gui_hooks, mw
from aqt.qt import QAction, QKeySequence, QShortcut, QTimer, Qt
from aqt.theme import theme_manager

from .audio import SoundEngine
from .config_manager import AddonConfig
from .core import CardTextIndex, MatchStatus, match_input
from .ui import SettingsDialog, TypingFeedbackBar

logger = logging.getLogger("anki_typing_free")

_ShortcutCtx = getattr(Qt, "ShortcutContext", Qt)


def _extract_card_index(card: Any) -> CardTextIndex:
    """Safely extract front & back rendered HTML from an Anki card without flipping it."""
    if card is None:
        return CardTextIndex.unavailable(None)

    card_id = getattr(card, "id", None)
    front_html = ""
    back_html = ""
    try:
        # Anki 23.10+ / 24.x / 25.x / 26.x preferred read-only render_output() API
        if hasattr(card, "render_output"):
            out = card.render_output()
            front_html = getattr(out, "question_text", "") or ""
            back_html = getattr(out, "answer_text", "") or ""
        else:
            front_html = card.question() if hasattr(card, "question") else ""
            back_html = card.answer() if hasattr(card, "answer") else ""
    except Exception:
        # Privacy: never log card text or user input
        logger.warning("Card text extraction failed")
        return CardTextIndex.unavailable(card_id)

    return CardTextIndex.from_html(card_id, front_html, back_html)


def _resolve_ease_button(rating_name: str, button_count: int) -> Optional[int]:
    """Map semantic rating ('easy', 'good', 'hard', 'again') to Anki ease int."""
    if button_count >= 4:
        return {"again": 1, "hard": 2, "good": 3, "easy": 4}.get(rating_name)
    if button_count == 3:
        return {"again": 1, "hard": 2, "good": 2, "easy": 3}.get(rating_name)
    if button_count == 2:
        return {"again": 1, "hard": 1, "good": 2, "easy": 2}.get(rating_name)
    return None


class TypingFeedbackController:
    """Lifecycle controller installed onto Anki's main window."""

    def __init__(self, addon_module_name: str) -> None:
        self._addon_name = addon_module_name
        self._config = self._load_config()
        self._sound = SoundEngine()
        self._apply_sound_config()

        self._bar: Optional[TypingFeedbackBar] = None
        self._bar_user_hidden: bool = False
        self._input_mode_active: bool = False

        self._current_card_id: Optional[int] = None
        self._last_was_answer: bool = False
        self._current_index: CardTextIndex = CardTextIndex.unavailable(None)

        # Re-entrancy guards (prevents Qt focusChanged -> refresh_if_needed recursion)
        self._in_card_hook: bool = False
        self._applying_focus: bool = False

        # Coalesced single-shot timers for asynchronous focus lock
        self._focus_timer_primary = QTimer(mw)
        self._focus_timer_primary.setSingleShot(True)
        self._focus_timer_primary.timeout.connect(self._focus_input_box)

        self._focus_timer_followup = QTimer(mw)
        self._focus_timer_followup.setSingleShot(True)
        self._focus_timer_followup.timeout.connect(self._focus_input_box)

        # Session-only in-memory counts (never stores typed text or card content)
        self._session_total: int = 0
        self._session_matched: int = 0

        self._shortcut_mode: Optional[QShortcut] = None
        self._shortcut_bar: Optional[QShortcut] = None
        self._menu_action: Optional[QAction] = None

    def _load_config(self) -> AddonConfig:
        raw = None
        try:
            raw = mw.addonManager.getConfig(self._addon_name)
        except Exception:
            raw = None
        return AddonConfig.from_dict(raw)

    def _save_config(self, config: AddonConfig) -> None:
        self._config = config
        try:
            mw.addonManager.writeConfig(self._addon_name, config.to_dict())
        except Exception:
            logger.warning("Failed to persist addon config")
        self._apply_sound_config()
        if self._bar is not None:
            self._bar.apply_config(self._config)
        self._setup_shortcuts()

    def _apply_sound_config(self) -> None:
        self._sound.configure(
            enabled=self._config.sound_enabled,
            key_enabled=self._config.key_sound_enabled,
            success_enabled=self._config.success_sound_enabled,
            error_enabled=self._config.error_sound_enabled,
            volume=self._config.sound_volume,
        )

    def install(self) -> None:
        """Register hooks, shortcuts, menu entry, and attach the embedded bar."""
        self._ensure_bar()
        self._setup_shortcuts()
        self._setup_menu()

        gui_hooks.reviewer_did_show_question.append(self.on_show_question)
        gui_hooks.reviewer_did_show_answer.append(self.on_show_answer)
        gui_hooks.state_did_change.append(self.on_state_did_change)
        if hasattr(gui_hooks, "theme_did_change"):
            gui_hooks.theme_did_change.append(self.on_theme_did_change)

        try:
            mw.addonManager.setConfigAction(self._addon_name, self.open_settings)
        except Exception:
            pass

    def _ensure_bar(self) -> TypingFeedbackBar:
        if self._bar is not None:
            return self._bar

        night_mode = bool(getattr(theme_manager, "night_mode", False))
        bar = TypingFeedbackBar(self._sound, self._config, night_mode=night_mode, parent=mw)

        # Wire UI signals
        bar.toggleInputModeClicked.connect(self.toggle_input_mode)
        bar.toggleMuteClicked.connect(self.toggle_mute)
        bar.settingsClicked.connect(self.open_settings)

        edit = bar.input_edit
        edit.submitRequested.connect(self.on_submit_input)
        edit.doubleSpaceRequested.connect(self.on_double_space_triggered)
        edit.ratingRequested.connect(self.on_rating_requested)
        edit.replayAudioRequested.connect(self.on_replay_audio)
        edit.undoRequested.connect(self.on_undo)
        edit.toggleMuteRequested.connect(self.toggle_mute)
        edit.exitInputModeRequested.connect(self.exit_input_mode)

        # Embed right between mw.web and mw.bottomWeb inside Anki's mainLayout
        layout = getattr(mw, "mainLayout", None)
        bottom_web = getattr(mw, "bottomWeb", None)
        if layout is not None:
            idx = layout.indexOf(bottom_web) if bottom_web is not None else -1
            if idx >= 0:
                layout.insertWidget(idx, bar)
            else:
                layout.addWidget(bar)

        bar.setVisible(getattr(mw, "state", "") == "review" and not self._bar_user_hidden)
        self._bar = bar
        return bar

    def _set_bar_visible(self, bar: TypingFeedbackBar, visible: bool) -> None:
        if bar.isVisible() != visible:
            bar.setVisible(visible)

    def _setup_shortcuts(self) -> None:
        for sc in (self._shortcut_mode, self._shortcut_bar):
            if sc is not None:
                try:
                    sc.setEnabled(False)
                    sc.deleteLater()
                except Exception:
                    pass

        self._shortcut_mode = QShortcut(
            QKeySequence(self._config.toggle_input_mode_shortcut), mw
        )
        self._shortcut_mode.setContext(_ShortcutCtx.WindowShortcut)
        self._shortcut_mode.activated.connect(self.toggle_input_mode)

        self._shortcut_bar = QShortcut(
            QKeySequence(self._config.toggle_bar_shortcut), mw
        )
        self._shortcut_bar.setContext(_ShortcutCtx.WindowShortcut)
        self._shortcut_bar.activated.connect(self.toggle_bar_visibility)

    def _setup_menu(self) -> None:
        if self._menu_action is not None:
            return
        try:
            action = QAction("Typing Free 设置...", mw)
            action.triggered.connect(self.open_settings)
            mw.form.menuTools.addAction(action)
            self._menu_action = action
        except Exception:
            pass

    def _is_in_review(self) -> bool:
        return getattr(mw, "state", "") == "review" and getattr(mw, "reviewer", None) is not None

    def _cancel_pending_focus(self) -> None:
        self._focus_timer_primary.stop()
        self._focus_timer_followup.stop()

    def _focus_input_box(self) -> None:
        if self._applying_focus or self._in_card_hook:
            return
        if not self._is_in_review() or not self._input_mode_active:
            return
        if self._bar is None or not self._bar.isVisible():
            return
        # Never steal focus when main window is inactive (e.g. Settings dialog or another app)
        if hasattr(mw, "isActiveWindow") and not mw.isActiveWindow():
            return
        if self._bar.input_edit.hasFocus():
            return

        self._applying_focus = True
        try:
            self._bar.input_edit.setFocus()
        finally:
            self._applying_focus = False

    def _schedule_focus_lock(self, delay_ms: int = 40) -> None:
        """Defer focus asynchronously so Anki's reviewer/focus hooks fully unwind first.

        Synchronous setFocus() inside reviewer_did_show_question triggers
        QApplication.focusChanged -> mw.on_focus_did_change -> reviewer.refresh_if_needed
        -> nextCard -> _showQuestion, causing a RecursionError on Anki 26+.
        """
        if not self._input_mode_active:
            return
        self._focus_timer_primary.start(max(0, delay_ms))
        self._focus_timer_followup.start(max(180, delay_ms + 140))

    # --- Hook handlers ---

    def on_state_did_change(self, new_state: str, old_state: str) -> None:
        bar = self._ensure_bar()
        if new_state == "review":
            self._set_bar_visible(bar, not self._bar_user_hidden)
            if self._input_mode_active and not self._bar_user_hidden:
                self._schedule_focus_lock(delay_ms=50)
        else:
            self._cancel_pending_focus()
            self._set_bar_visible(bar, False)
            self._current_card_id = None
            self._last_was_answer = False
            self._current_index = CardTextIndex.unavailable(None)

    def on_theme_did_change(self) -> None:
        if self._bar is not None:
            self._bar.apply_theme(bool(getattr(theme_manager, "night_mode", False)))

    def on_show_question(self, card: Any) -> None:
        if self._in_card_hook:
            return
        self._in_card_hook = True
        try:
            bar = self._ensure_bar()
            self._set_bar_visible(bar, not self._bar_user_hidden)

            card_id = getattr(card, "id", None)
            is_new_turn = (card_id != self._current_card_id) or self._last_was_answer
            self._current_card_id = card_id
            self._last_was_answer = False
            self._current_index = _extract_card_index(card)

            if is_new_turn:
                bar.reset_for_new_card()

            if self._input_mode_active and not self._bar_user_hidden:
                self._schedule_focus_lock(delay_ms=50)
        finally:
            self._in_card_hook = False

    def on_show_answer(self, card: Any) -> None:
        if self._in_card_hook:
            return
        self._in_card_hook = True
        try:
            bar = self._ensure_bar()
            card_id = getattr(card, "id", None)
            self._last_was_answer = True
            # Keep existing input & feedback intact when flipping the same card;
            # only refresh index if card_id changed or was unavailable.
            if card_id != self._current_card_id or not self._current_index.available:
                self._current_card_id = card_id
                self._current_index = _extract_card_index(card)

            if self._input_mode_active and not self._bar_user_hidden:
                self._schedule_focus_lock(delay_ms=50)
        finally:
            self._in_card_hook = False

    # --- Input Mode & Actions ---

    def toggle_input_mode(self) -> None:
        if not self._is_in_review():
            return
        bar = self._ensure_bar()
        if self._input_mode_active:
            self.exit_input_mode()
        else:
            self._bar_user_hidden = False
            self._set_bar_visible(bar, True)
            self._input_mode_active = True
            bar.set_input_mode_active(True)
            self._schedule_focus_lock(delay_ms=0)

    def exit_input_mode(self) -> None:
        self._cancel_pending_focus()
        self._input_mode_active = False
        if self._bar is not None:
            self._bar.set_input_mode_active(False)
            if self._bar.input_edit.hasFocus():
                self._bar.input_edit.clearFocus()
        # Return keyboard focus asynchronously to Anki's reviewer webview
        web = getattr(mw, "web", None)
        if web is not None:
            QTimer.singleShot(0, lambda: self._safe_focus_web(web))

    def _safe_focus_web(self, web: Any) -> None:
        if self._input_mode_active or self._applying_focus:
            return
        self._applying_focus = True
        try:
            web.setFocus()
        except Exception:
            pass
        finally:
            self._applying_focus = False

    def toggle_bar_visibility(self) -> None:
        if not self._is_in_review():
            return
        bar = self._ensure_bar()
        if bar.isVisible():
            self._bar_user_hidden = True
            self._set_bar_visible(bar, False)
            if self._input_mode_active:
                self.exit_input_mode()
        else:
            self._bar_user_hidden = False
            self._set_bar_visible(bar, True)

    def toggle_mute(self) -> None:
        new_cfg = AddonConfig(**{**self._config.to_dict(), "sound_enabled": not self._config.sound_enabled})
        self._save_config(new_cfg)
        if self._bar is not None:
            status_txt = "音效已开启" if new_cfg.sound_enabled else "音效已静音"
            self._bar.set_feedback("info", status_txt)

    def open_settings(self) -> None:
        self._cancel_pending_focus()
        dlg = SettingsDialog(self._config, parent=mw)
        if dlg.exec():
            new_cfg = dlg.build_config()
            self._save_config(new_cfg)
        if self._input_mode_active and self._is_in_review():
            self._schedule_focus_lock(delay_ms=50)

    def on_submit_input(self, text: str) -> None:
        if self._bar is None:
            return
        result = match_input(text, self._current_index, self._config.to_matcher_config())

        if result.status == MatchStatus.EMPTY:
            # Empty input: no judgment, no error, no stats increment
            return

        if result.status == MatchStatus.UNAVAILABLE:
            self._bar.set_feedback("unavailable", "当前卡片文本不可用")
            return

        self._session_total += 1
        if result.status == MatchStatus.MATCHED:
            self._session_matched += 1
            feedback = "✓ 匹配成功（词形变化）" if result.matched_via_inflection else "✓ 匹配成功"
            self._bar.set_feedback("matched", feedback)
            self._sound.play_success()
            if self._config.clear_on_match:
                self._bar.input_edit.clear()
        else:
            self._bar.set_feedback("unmatched", "✕ 卡片中未匹配到该内容")
            self._sound.play_error()
            if self._config.clear_on_mismatch:
                self._bar.input_edit.clear()

        self._bar.update_stats(self._session_matched, self._session_total)

    def on_double_space_triggered(self) -> None:
        """Question side: flip card; Answer side: execute configured rating (default 'good')."""
        if not self._is_in_review():
            return
        reviewer = mw.reviewer
        state = getattr(reviewer, "state", "")
        if state == "question":
            if not self._config.double_space_flip:
                return
            try:
                reviewer._showAnswer()
            except Exception:
                logger.warning("Failed to flip card on double-Space")
            if self._input_mode_active:
                self._schedule_focus_lock(delay_ms=50)
        elif state == "answer":
            action = self._config.double_space_answer_action
            if action in ("easy", "good", "hard", "again"):
                self.on_rating_requested(action)

    def on_rating_requested(self, rating_name: str) -> None:
        if not self._is_in_review():
            return
        reviewer = mw.reviewer
        if getattr(reviewer, "state", "") != "answer":
            if self._bar is not None:
                self._bar.set_feedback("info", "请先双击空格翻面再评分")
            return

        card = getattr(reviewer, "card", None)
        btn_count = 4
        try:
            if card is not None and getattr(mw, "col", None) is not None:
                btn_count = int(mw.col.sched.answerButtons(card))
        except Exception:
            btn_count = 4

        ease = _resolve_ease_button(rating_name, btn_count)
        if ease is not None:
            try:
                reviewer._answerCard(ease)
            except Exception:
                logger.warning("Failed to rate card with ease=%s", ease)

    def on_replay_audio(self) -> None:
        if not self._is_in_review():
            return
        try:
            mw.reviewer.replayAudio()
        except Exception:
            pass

    def on_undo(self) -> None:
        if not self._is_in_review():
            return
        try:
            mw.onUndo()
            if self._input_mode_active:
                self._schedule_focus_lock(delay_ms=60)
        except Exception:
            pass
