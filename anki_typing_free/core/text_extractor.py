"""HTML text region extractor for Anki cards.

Extracts visible semantic text regions from rendered Anki card HTML without:
- leaking HTML tag names, attributes, CSS, scripts, comments, or hidden elements
- matching [sound:...] markers or Anki replay buttons
- concatenating unrelated block regions or front/back boundaries into fake phrases
- breaking continuous phrases wrapped in inline HTML tags (<span>, <b>, <i>, etc.)
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple

# Tags whose entire subtree should be skipped.
_SKIP_TAGS = frozenset(
    {
        "script",
        "style",
        "noscript",
        "template",
        "svg",
        "math",
        "iframe",
        "object",
        "embed",
        "canvas",
        "audio",
        "video",
        "head",
        "title",
    }
)

# Block-level / semantic boundary tags that separate independent text regions.
_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "br",
        "button",
        "caption",
        "dd",
        "details",
        "dialog",
        "div",
        "dl",
        "dt",
        "fieldset",
        "figcaption",
        "figure",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "legend",
        "li",
        "main",
        "nav",
        "ol",
        "option",
        "p",
        "pre",
        "section",
        "summary",
        "table",
        "tbody",
        "td",
        "tfoot",
        "th",
        "thead",
        "tr",
        "ul",
    }
)

# Void HTML elements that never have a closing tag.
_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)

# CSS classes commonly styled as independent block lines/chips in Anki templates
# so adjacent labels don't glue onto real sentences.
_BLOCK_CLASS_TOKENS = frozenset(
    {
        "prompt-line",
        "sense-index",
        "sense-pos",
        "sense-def",
        "sense-badge",
        "type-badge",
        "task-route",
        "section-label",
        "rail-label",
        "sound-label",
        "sound-ipa",
    }
)

# Classes whose entire element should be ignored (Anki audio replay buttons, etc.).
_SKIP_CLASS_TOKENS = frozenset(
    {
        "replay-button",
        "soundLink",
        "soundlink",
    }
)

_SOUND_TAG_RE = re.compile(r"\[sound:[^\]]*\]", flags=re.IGNORECASE)
_STYLE_HIDDEN_RE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:;|$)",
    flags=re.IGNORECASE,
)
_STYLE_BLOCK_RE = re.compile(
    r"(?:^|;)\s*display\s*:\s*(?:block|flex|grid|list-item|table|table-row|table-cell)\s*(?:;|$)",
    flags=re.IGNORECASE,
)
_WHITESPACE_RE = re.compile(r"\s+")


def _is_hidden_element(tag: str, attrs_map: Dict[str, Optional[str]]) -> bool:
    """Return True if the element should be excluded from visible card text."""
    if tag in _SKIP_TAGS:
        return True
    if "hidden" in attrs_map:
        return True
    aria_hidden = (attrs_map.get("aria-hidden") or "").strip().lower()
    if aria_hidden == "true":
        return True
    style = attrs_map.get("style") or ""
    if style and _STYLE_HIDDEN_RE.search(style):
        return True
    classes = set((attrs_map.get("class") or "").split())
    if classes & _SKIP_CLASS_TOKENS:
        return True
    return False


def _is_block_element(tag: str, attrs_map: Dict[str, Optional[str]]) -> bool:
    """Return True if the element starts/ends an independent text region."""
    if tag in _BLOCK_TAGS:
        return True
    style = attrs_map.get("style") or ""
    if style and _STYLE_BLOCK_RE.search(style):
        return True
    classes = set((attrs_map.get("class") or "").split())
    if classes & _BLOCK_CLASS_TOKENS:
        return True
    return False


class _RegionHTMLParser(HTMLParser):
    """Stateful HTML parser that extracts clean visible text regions."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.regions: List[str] = []
        self._buf: List[str] = []
        # Stack of (tag, is_hidden, is_block)
        self._stack: List[Tuple[str, bool, bool]] = []
        self._hidden_depth: int = 0

    def _flush(self) -> None:
        if not self._buf:
            return
        raw = "".join(self._buf)
        self._buf.clear()
        cleaned = _SOUND_TAG_RE.sub(" ", raw)
        cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
        if cleaned:
            self.regions.append(cleaned)

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag_l = tag.lower()
        attrs_map = {k.lower(): v for k, v in attrs}
        hidden = _is_hidden_element(tag_l, attrs_map)
        block = _is_block_element(tag_l, attrs_map)

        if block and self._hidden_depth == 0:
            self._flush()

        if tag_l in _VOID_TAGS:
            return

        if hidden:
            self._hidden_depth += 1
        self._stack.append((tag_l, hidden, block))

    def handle_startendtag(
        self, tag: str, attrs: List[Tuple[str, Optional[str]]]
    ) -> None:
        tag_l = tag.lower()
        attrs_map = {k.lower(): v for k, v in attrs}
        if _is_block_element(tag_l, attrs_map) and self._hidden_depth == 0:
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in _VOID_TAGS:
            return

        # Pop matching tag (tolerant of slightly malformed HTML).
        match_idx = -1
        for idx in range(len(self._stack) - 1, -1, -1):
            if self._stack[idx][0] == tag_l:
                match_idx = idx
                break

        if match_idx == -1:
            if tag_l in _BLOCK_TAGS and self._hidden_depth == 0:
                self._flush()
            return

        # Unwind down to match_idx.
        while len(self._stack) > match_idx:
            _, was_hidden, was_block = self._stack.pop()
            if was_block and self._hidden_depth == 0:
                self._flush()
            if was_hidden:
                self._hidden_depth = max(0, self._hidden_depth - 1)

    def handle_data(self, data: str) -> None:
        if self._hidden_depth > 0 or not data:
            return
        self._buf.append(data)

    def handle_comment(self, data: str) -> None:
        # Never extract HTML comments.
        return

    def finalize(self) -> List[str]:
        self._flush()
        return self.regions


def extract_text_regions(rendered_html: str) -> List[str]:
    """Extract deduplicated, ordered visible text regions from rendered HTML."""
    if not rendered_html or not isinstance(rendered_html, str):
        return []

    # Strip Anki [sound:...] markers before parsing in case they appear in raw text.
    sanitized = _SOUND_TAG_RE.sub(" ", rendered_html)

    parser = _RegionHTMLParser()
    parser.feed(sanitized)
    parser.close()
    raw_regions = parser.finalize()

    # Deduplicate exact identical regions while preserving order.
    seen = set()
    unique_regions: List[str] = []
    for region in raw_regions:
        # Run html.unescape once more only if literal entities survived.
        text = html.unescape(region) if "&" in region else region
        text = _WHITESPACE_RE.sub(" ", text).strip()
        if text and text not in seen:
            seen.add(text)
            unique_regions.append(text)
    return unique_regions


def extract_card_regions(
    front_html: str,
    back_html: str,
) -> Tuple[List[str], List[str]]:
    """Extract independent text regions for front and back HTML.

    Front and back regions are kept strictly separate so the end of the front
    and the beginning of the back are never concatenated into a synthetic phrase.
    """
    return extract_text_regions(front_html), extract_text_regions(back_html)
