"""Convert LeetCode HTML problem statements into clean Markdown."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser


class _MarkdownHTMLParser(HTMLParser):
    """Lightweight HTML-to-Markdown converter tailored for LeetCode descriptions."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self._parts: list[str] = []
        self._list_stack: list[tuple[str, int]] = []
        self._in_pre = False
        self._in_code = False
        self._link_href: str | None = None
        self._link_text: list[str] = []

    def _emit(self, text: str) -> None:
        if self._link_href is not None:
            self._link_text.append(text)
        else:
            self._parts.append(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        tag = tag.lower()

        if tag in {"p", "div"}:
            self._emit("\n\n")
        elif tag == "br":
            self._emit("  \n" if not self._in_pre else "\n")
        elif tag == "pre":
            self._in_pre = True
            self._emit("\n\n```\n")
        elif tag == "code":
            if not self._in_pre:
                self._in_code = True
                self._emit("`")
        elif tag in {"strong", "b"}:
            if not self._in_pre:
                self._emit("**")
        elif tag in {"em", "i"}:
            if not self._in_pre:
                self._emit("*")
        elif tag == "ul":
            self._list_stack.append(("ul", 0))
            self._emit("\n")
        elif tag == "ol":
            self._list_stack.append(("ol", 0))
            self._emit("\n")
        elif tag == "li":
            indent = "  " * max(len(self._list_stack) - 1, 0)
            if self._list_stack and self._list_stack[-1][0] == "ol":
                kind, count = self._list_stack[-1]
                count += 1
                self._list_stack[-1] = (kind, count)
                self._emit(f"\n{indent}{count}. ")
            else:
                self._emit(f"\n{indent}- ")
        elif tag == "sup":
            self._emit("^")
        elif tag == "sub":
            self._emit("_")
        elif tag == "a":
            self._link_href = attr_map.get("href") or ""
            self._link_text = []
        elif tag == "img":
            src = attr_map.get("src") or ""
            alt = attr_map.get("alt") or "diagram"
            if src:
                self._emit(f"![{alt}]({src})")
        elif tag in {"h1", "h2", "h3", "h4"}:
            level = int(tag[1])
            self._emit(f"\n\n{'#' * level} ")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()

        if tag in {"p", "div", "h1", "h2", "h3", "h4"}:
            self._emit("\n\n")
        elif tag == "pre":
            if not (self._parts and self._parts[-1].endswith("\n")):
                self._emit("\n")
            self._emit("```\n\n")
            self._in_pre = False
        elif tag == "code":
            if not self._in_pre and self._in_code:
                self._emit("`")
                self._in_code = False
        elif tag in {"strong", "b"}:
            if not self._in_pre:
                self._emit("**")
        elif tag in {"em", "i"}:
            if not self._in_pre:
                self._emit("*")
        elif tag in {"ul", "ol"}:
            if self._list_stack:
                self._list_stack.pop()
            self._emit("\n\n")
        elif tag == "a":
            href = self._link_href or ""
            label = "".join(self._link_text).strip() or href
            self._link_href = None
            self._link_text = []
            if href:
                self._emit(f"[{label}]({href})")
            else:
                self._emit(label)

    def handle_data(self, data: str) -> None:
        if self._in_pre or self._in_code:
            self._emit(data)
        else:
            collapsed = re.sub(r"[ \t\r\n]+", " ", data)
            self._emit(collapsed)

    def handle_entityref(self, name: str) -> None:
        self._emit(html.unescape(f"&{name};"))

    def handle_charref(self, name: str) -> None:
        self._emit(html.unescape(f"&#{name};"))

    def get_markdown(self) -> str:
        raw = "".join(self._parts)
        raw = re.sub(r"[ \t]+\n", "\n", raw)
        raw = re.sub(r"\n{3,}", "\n\n", raw)
        return raw.strip()


def html_to_markdown(html_content: str) -> str:
    """Convert LeetCode HTML problem text to normalized Markdown."""
    if not html_content:
        return ""
    parser = _MarkdownHTMLParser()
    parser.feed(html_content)
    parser.close()
    return parser.get_markdown()
