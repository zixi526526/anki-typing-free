"""Anki Typing Free (随手打字反馈) — Anki Desktop Add-on entry point."""

from __future__ import annotations

_controller = None


def _init_addon() -> None:
    global _controller
    if _controller is not None:
        return
    from .controller import TypingFeedbackController

    _controller = TypingFeedbackController(__name__)
    _controller.install()


# Only auto-initialize when running inside Anki Desktop (allows standalone unit tests).
try:
    import aqt  # noqa: F401

    if getattr(aqt, "mw", None) is not None:
        _init_addon()
except ImportError:
    pass
