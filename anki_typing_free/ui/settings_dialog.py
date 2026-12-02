"""Tabbed GUI settings dialog with a dedicated Input Mode Shortcuts page."""

from __future__ import annotations

from typing import Optional, Tuple

from aqt.qt import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QKeySequence,
    QKeySequenceEdit,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    Qt,
    QVBoxLayout,
    QWidget,
)

from ..config_manager import AddonConfig

_Orient = getattr(Qt, "Orientation", Qt)
_StdBtn = getattr(QDialogButtonBox, "StandardButton", QDialogButtonBox)

_ANSWER_ACTION_OPTIONS: Tuple[Tuple[str, str], ...] = (
    ("good", "良好 (Good，等同 Alt+W)"),
    ("easy", "简单 (Easy)"),
    ("hard", "困难 (Hard)"),
    ("again", "重来 (Again)"),
    ("none", "不执行操作"),
)


def _seq_str(edit: QKeySequenceEdit) -> str:
    return edit.keySequence().toString().strip()


class _ShortcutRow(QWidget):
    """QKeySequenceEdit with a compact Clear button for recording single shortcuts."""

    def __init__(self, initial: str, allow_clear: bool = True, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        self.edit = QKeySequenceEdit(QKeySequence(initial), self)
        if hasattr(self.edit, "setMaximumSequenceLength"):
            self.edit.setMaximumSequenceLength(1)
        row.addWidget(self.edit, 1)

        if allow_clear:
            clear_btn = QPushButton("清除", self)
            clear_btn.setFixedWidth(48)
            clear_btn.clicked.connect(self.edit.clear)
            row.addWidget(clear_btn)

    def value(self) -> str:
        return _seq_str(self.edit)

    def set_value(self, seq: str) -> None:
        self.edit.setKeySequence(QKeySequence(seq))


class SettingsDialog(QDialog):
    """Tabbed configuration dialog featuring a dedicated Input Mode Shortcuts page."""

    def __init__(self, config: AddonConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Anki Typing Free 设置")
        self.setMinimumWidth(520)
        self._config = config

        root = QVBoxLayout(self)
        root.setSpacing(10)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_shortcuts_tab(config), "输入模式快捷键")
        self.tabs.addTab(self._build_matching_tab(config), "匹配与清空规则")
        self.tabs.addTab(self._build_audio_ui_tab(config), "音效与界面")
        root.addWidget(self.tabs)

        buttons = QDialogButtonBox(_StdBtn.Ok | _StdBtn.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _build_shortcuts_tab(self, config: AddonConfig) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        # Global toggles
        global_group = QGroupBox("模式切换（全局复习界面有效）")
        global_form = QFormLayout(global_group)
        self.sc_mode = _ShortcutRow(config.toggle_input_mode_shortcut, allow_clear=False)
        self.sc_bar = _ShortcutRow(config.toggle_bar_shortcut, allow_clear=False)
        global_form.addRow("开启/关闭持久输入模式：", self.sc_mode)
        global_form.addRow("折叠/展开底部输入栏：", self.sc_bar)
        layout.addWidget(global_group)

        # Double-Space behavior
        ds_group = QGroupBox("双击空格（Space × 2）")
        ds_form = QFormLayout(ds_group)
        self.chk_double_space = QCheckBox("问题面（未翻面）双击空格 → 翻面显示答案")
        self.chk_double_space.setChecked(config.double_space_flip)
        ds_form.addRow(self.chk_double_space)

        self.combo_answer_ds = QComboBox()
        current_idx = 0
        for idx, (key, label) in enumerate(_ANSWER_ACTION_OPTIONS):
            self.combo_answer_ds.addItem(label, key)
            if key == config.double_space_answer_action:
                current_idx = idx
        self.combo_answer_ds.setCurrentIndex(current_idx)
        ds_form.addRow("答案面（已翻面）双击空格：", self.combo_answer_ds)

        self.spin_space_ms = QSpinBox()
        self.spin_space_ms.setRange(150, 700)
        self.spin_space_ms.setSingleStep(20)
        self.spin_space_ms.setSuffix(" ms")
        self.spin_space_ms.setValue(config.double_space_interval_ms)
        ds_form.addRow("双击判定时间窗口：", self.spin_space_ms)
        layout.addWidget(ds_group)

        # Input Mode action shortcuts
        im_group = QGroupBox("输入模式独立快捷键（点击输入框后直接按下组合键录制）")
        im_form = QFormLayout(im_group)

        self.chk_rating_keys = QCheckBox("启用以下评分快捷键（需先翻面生效）")
        self.chk_rating_keys.setChecked(config.rating_shortcuts_enabled)
        im_form.addRow(self.chk_rating_keys)

        self.sc_easy = _ShortcutRow(config.shortcut_easy)
        self.sc_good = _ShortcutRow(config.shortcut_good)
        self.sc_hard = _ShortcutRow(config.shortcut_hard)
        self.sc_again = _ShortcutRow(config.shortcut_again)
        self.sc_replay = _ShortcutRow(config.shortcut_replay_audio)
        self.sc_undo = _ShortcutRow(config.shortcut_undo)
        self.sc_mute = _ShortcutRow(config.shortcut_toggle_mute)
        self.sc_clear = _ShortcutRow(config.shortcut_clear_input)

        im_form.addRow("评分 · 简单 (Easy)：", self.sc_easy)
        im_form.addRow("评分 · 良好 (Good)：", self.sc_good)
        im_form.addRow("评分 · 困难 (Hard)：", self.sc_hard)
        im_form.addRow("评分 · 重来 (Again)：", self.sc_again)
        im_form.addRow("重播当前卡片音频：", self.sc_replay)
        im_form.addRow("撤销上一次评分：", self.sc_undo)
        im_form.addRow("静音 / 开启键盘音效：", self.sc_mute)
        im_form.addRow("一键清空输入框：", self.sc_clear)
        layout.addWidget(im_group)

        # Reset shortcuts button
        reset_row = QHBoxLayout()
        reset_row.addStretch(1)
        reset_btn = QPushButton("恢复默认快捷键")
        reset_btn.clicked.connect(self._reset_default_shortcuts)
        reset_row.addWidget(reset_btn)
        layout.addLayout(reset_row)

        return page

    def _build_matching_tab(self, config: AddonConfig) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(12)

        match_group = QGroupBox("文本匹配规则")
        match_layout = QVBoxLayout(match_group)
        self.chk_strict_word = QCheckBox("严格完整单词匹配（避免如 sil 命中 silver）")
        self.chk_strict_word.setChecked(config.strict_whole_word)
        self.chk_loose_punct = QCheckBox("宽松标点模式（忽略标点符号差异）")
        self.chk_loose_punct.setChecked(config.loose_punctuation)
        self.chk_case_sens = QCheckBox("区分大小写")
        self.chk_case_sens.setChecked(config.case_sensitive)
        self.chk_inflections = QCheckBox("宽松英文词形匹配（单复数 / 时态 / 分词 / 比较级等）")
        self.chk_inflections.setChecked(config.match_inflections)
        match_layout.addWidget(self.chk_inflections)
        match_layout.addWidget(self.chk_strict_word)
        match_layout.addWidget(self.chk_loose_punct)
        match_layout.addWidget(self.chk_case_sens)
        layout.addWidget(match_group)

        clear_group = QGroupBox("按 Enter 提交后的清空策略")
        clear_layout = QVBoxLayout(clear_group)
        self.chk_clear_match = QCheckBox("匹配成功后自动清空输入框")
        self.chk_clear_match.setChecked(config.clear_on_match)
        self.chk_clear_mismatch = QCheckBox("未匹配时自动清空输入框（不勾选则保留以便修改）")
        self.chk_clear_mismatch.setChecked(config.clear_on_mismatch)
        clear_layout.addWidget(self.chk_clear_match)
        clear_layout.addWidget(self.chk_clear_mismatch)
        layout.addWidget(clear_group)

        layout.addStretch(1)
        return page

    def _build_audio_ui_tab(self, config: AddonConfig) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(12)

        audio_group = QGroupBox("机械键盘本地音效")
        audio_layout = QVBoxLayout(audio_group)

        self.chk_sound = QCheckBox("启用音效（总开关）")
        self.chk_sound.setChecked(config.sound_enabled)
        self.chk_key_sound = QCheckBox("机械键盘按键音（常规键 / 空格 / 退格 / 回车）")
        self.chk_key_sound.setChecked(config.key_sound_enabled)
        self.chk_success_sound = QCheckBox("匹配成功提示音")
        self.chk_success_sound.setChecked(config.success_sound_enabled)
        self.chk_error_sound = QCheckBox("未匹配提示音")
        self.chk_error_sound.setChecked(config.error_sound_enabled)

        vol_row = QHBoxLayout()
        vol_row.addWidget(QLabel("音量："))
        self.slider_vol = QSlider(_Orient.Horizontal)
        self.slider_vol.setRange(0, 100)
        self.slider_vol.setValue(int(round(config.sound_volume * 100)))
        self.lbl_vol = QLabel(f"{self.slider_vol.value()}%")
        self.slider_vol.valueChanged.connect(lambda v: self.lbl_vol.setText(f"{v}%"))
        vol_row.addWidget(self.slider_vol, 1)
        vol_row.addWidget(self.lbl_vol)

        audio_layout.addWidget(self.chk_sound)
        audio_layout.addWidget(self.chk_key_sound)
        audio_layout.addWidget(self.chk_success_sound)
        audio_layout.addWidget(self.chk_error_sound)
        audio_layout.addLayout(vol_row)
        layout.addWidget(audio_group)

        ui_group = QGroupBox("界面显示")
        ui_form = QFormLayout(ui_group)

        self.spin_font = QSpinBox()
        self.spin_font.setRange(11, 28)
        self.spin_font.setSuffix(" px")
        self.spin_font.setValue(config.font_size)
        ui_form.addRow("输入框字号：", self.spin_font)

        self.chk_stats = QCheckBox("显示本次复习命中统计（仅内存计数，不保存输入原文）")
        self.chk_stats.setChecked(config.show_session_stats)
        ui_form.addRow(self.chk_stats)

        self.chk_hints = QCheckBox("在输入栏下方显示快捷键提示条")
        self.chk_hints.setChecked(config.show_shortcut_hints)
        ui_form.addRow(self.chk_hints)

        layout.addWidget(ui_group)
        layout.addStretch(1)
        return page

    def _reset_default_shortcuts(self) -> None:
        d = AddonConfig()
        self.sc_mode.set_value(d.toggle_input_mode_shortcut)
        self.sc_bar.set_value(d.toggle_bar_shortcut)
        self.chk_double_space.setChecked(d.double_space_flip)
        for idx in range(self.combo_answer_ds.count()):
            if self.combo_answer_ds.itemData(idx) == d.double_space_answer_action:
                self.combo_answer_ds.setCurrentIndex(idx)
                break
        self.spin_space_ms.setValue(d.double_space_interval_ms)
        self.chk_rating_keys.setChecked(d.rating_shortcuts_enabled)
        self.sc_easy.set_value(d.shortcut_easy)
        self.sc_good.set_value(d.shortcut_good)
        self.sc_hard.set_value(d.shortcut_hard)
        self.sc_again.set_value(d.shortcut_again)
        self.sc_replay.set_value(d.shortcut_replay_audio)
        self.sc_undo.set_value(d.shortcut_undo)
        self.sc_mute.set_value(d.shortcut_toggle_mute)
        self.sc_clear.set_value(d.shortcut_clear_input)

    def build_config(self) -> AddonConfig:
        ans_action = self.combo_answer_ds.currentData() or "good"
        return AddonConfig(
            toggle_input_mode_shortcut=self.sc_mode.value() or "Ctrl+L",
            toggle_bar_shortcut=self.sc_bar.value() or "Ctrl+Shift+T",
            double_space_flip=self.chk_double_space.isChecked(),
            double_space_answer_action=str(ans_action),
            double_space_interval_ms=self.spin_space_ms.value(),
            rating_shortcuts_enabled=self.chk_rating_keys.isChecked(),
            shortcut_easy=self.sc_easy.value(),
            shortcut_good=self.sc_good.value(),
            shortcut_hard=self.sc_hard.value(),
            shortcut_again=self.sc_again.value(),
            shortcut_replay_audio=self.sc_replay.value(),
            shortcut_undo=self.sc_undo.value(),
            shortcut_toggle_mute=self.sc_mute.value(),
            shortcut_clear_input=self.sc_clear.value(),
            clear_on_match=self.chk_clear_match.isChecked(),
            clear_on_mismatch=self.chk_clear_mismatch.isChecked(),
            case_sensitive=self.chk_case_sens.isChecked(),
            loose_punctuation=self.chk_loose_punct.isChecked(),
            strict_whole_word=self.chk_strict_word.isChecked(),
            match_inflections=self.chk_inflections.isChecked(),
            sound_enabled=self.chk_sound.isChecked(),
            key_sound_enabled=self.chk_key_sound.isChecked(),
            success_sound_enabled=self.chk_success_sound.isChecked(),
            error_sound_enabled=self.chk_error_sound.isChecked(),
            sound_volume=self.slider_vol.value() / 100.0,
            font_size=self.spin_font.value(),
            show_session_stats=self.chk_stats.isChecked(),
            show_shortcut_hints=self.chk_hints.isChecked(),
        )
