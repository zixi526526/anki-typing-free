"""Light and Dark mode QSS stylesheets for the Anki Typing Free bar."""

from __future__ import annotations


def build_bar_stylesheet(night_mode: bool, font_size: int = 15) -> str:
    """Return a clean Qt stylesheet matching Anki's light or dark theme."""
    if night_mode:
        bg = "#26282e"
        border = "#3a3d46"
        input_bg = "#1b1d22"
        input_fg = "#eef1f6"
        input_border = "#454954"
        input_focus = "#5b9bf8"
        muted = "#9aa3b2"
        btn_bg = "#32353f"
        btn_hover = "#3f4350"
        btn_fg = "#dce2ec"
        mode_on_bg = "#1e3a5f"
        mode_on_fg = "#8ec5ff"
        mode_on_border = "#3b82f6"
        match_bg = "#143524"
        match_fg = "#6ee7b7"
        match_border = "#10b981"
        err_bg = "#3b181d"
        err_fg = "#fca5a5"
        err_border = "#ef4444"
        warn_bg = "#3b2f14"
        warn_fg = "#fcd34d"
        warn_border = "#f59e0b"
    else:
        bg = "#f5f6f8"
        border = "#d9dde4"
        input_bg = "#ffffff"
        input_fg = "#1c2026"
        input_border = "#c7cdd8"
        input_focus = "#2563eb"
        muted = "#5e6776"
        btn_bg = "#e9ecf2"
        btn_hover = "#dde2eb"
        btn_fg = "#272e3a"
        mode_on_bg = "#dbeafe"
        mode_on_fg = "#1d4ed8"
        mode_on_border = "#3b82f6"
        match_bg = "#dcfce7"
        match_fg = "#15803d"
        match_border = "#22c55e"
        err_bg = "#fee2e2"
        err_fg = "#b91c1c"
        err_border = "#ef4444"
        warn_bg = "#fef3c7"
        warn_fg = "#92400e"
        warn_border = "#f59e0b"

    return f"""
    QFrame#TypingFeedbackBar {{
        background-color: {bg};
        border-top: 1px solid {border};
        border-bottom: 1px solid {border};
    }}

    QLineEdit#TypingInput {{
        background-color: {input_bg};
        color: {input_fg};
        border: 1.5px solid {input_border};
        border-radius: 6px;
        padding: 5px 10px;
        font-size: {font_size}px;
        selection-background-color: {input_focus};
    }}
    QLineEdit#TypingInput:focus {{
        border: 1.5px solid {input_focus};
    }}
    QLineEdit#TypingInput[feedbackState="matched"] {{
        border: 1.5px solid {match_border};
    }}
    QLineEdit#TypingInput[feedbackState="unmatched"] {{
        border: 1.5px solid {err_border};
    }}
    QLineEdit#TypingInput[feedbackState="unavailable"] {{
        border: 1.5px solid {warn_border};
    }}

    QPushButton#ModeToggleBtn {{
        background-color: {btn_bg};
        color: {btn_fg};
        border: 1px solid {border};
        border-radius: 6px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#ModeToggleBtn:hover {{
        background-color: {btn_hover};
    }}
    QPushButton#ModeToggleBtn[modeActive="true"] {{
        background-color: {mode_on_bg};
        color: {mode_on_fg};
        border: 1px solid {mode_on_border};
    }}

    QPushButton#IconBtn {{
        background-color: {btn_bg};
        color: {btn_fg};
        border: 1px solid {border};
        border-radius: 6px;
        padding: 4px 8px;
        font-size: 12px;
    }}
    QPushButton#IconBtn:hover {{
        background-color: {btn_hover};
    }}

    QLabel#FeedbackBadge {{
        border-radius: 5px;
        padding: 3px 9px;
        font-size: 12px;
        font-weight: 600;
        color: {muted};
    }}
    QLabel#FeedbackBadge[feedbackState="matched"] {{
        background-color: {match_bg};
        color: {match_fg};
        border: 1px solid {match_border};
    }}
    QLabel#FeedbackBadge[feedbackState="unmatched"] {{
        background-color: {err_bg};
        color: {err_fg};
        border: 1px solid {err_border};
    }}
    QLabel#FeedbackBadge[feedbackState="unavailable"] {{
        background-color: {warn_bg};
        color: {warn_fg};
        border: 1px solid {warn_border};
    }}
    QLabel#FeedbackBadge[feedbackState="info"] {{
        background-color: {btn_bg};
        color: {btn_fg};
        border: 1px solid {border};
    }}

    QLabel#StatsLabel {{
        color: {muted};
        font-size: 12px;
        padding: 0 4px;
    }}

    QLabel#ShortcutHintLabel {{
        color: {muted};
        font-size: 11px;
        padding-top: 1px;
    }}
    """
