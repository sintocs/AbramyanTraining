"""Безопасный рендер Markdown: markdown → bleach (whitelist) + Pygments."""

from __future__ import annotations

import bleach
import markdown as md
from markdown.extensions.codehilite import CodeHiliteExtension
from markdown.extensions.fenced_code import FencedCodeExtension
from markdown.extensions.tables import TableExtension

ALLOWED_TAGS = frozenset(
    {
        "a",
        "abbr",
        "b",
        "blockquote",
        "br",
        "code",
        "dd",
        "del",
        "div",
        "dl",
        "dt",
        "em",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "i",
        "img",
        "ins",
        "kbd",
        "li",
        "ol",
        "p",
        "pre",
        "s",
        "span",
        "strong",
        "sub",
        "sup",
        "table",
        "tbody",
        "td",
        "th",
        "thead",
        "tr",
        "ul",
    },
)
ALLOWED_ATTRS: dict[str, list[str]] = {
    "a": ["href", "title", "rel"],
    "img": ["src", "alt", "title", "width", "height"],
    "code": ["class"],
    "div": ["class"],
    "span": ["class"],
    "pre": ["class"],
    "th": ["align"],
    "td": ["align"],
    "*": ["class"],
}

_EXTENSIONS = [
    FencedCodeExtension(),
    CodeHiliteExtension(guess_lang=False),
    TableExtension(),
]


def render_markdown(text: str) -> str:
    if not text:
        return ""
    # Новый экземпляр на вызов: Markdown не потокобезопасен (Django — многопоточный).
    html = md.markdown(text, extensions=_EXTENSIONS, output_format="html")
    return str(
        bleach.clean(
            html,
            tags=ALLOWED_TAGS,
            attributes=ALLOWED_ATTRS,
            protocols=["http", "https", "mailto"],
            strip=True,
        )
    )


def render_inline(text: str) -> str:
    if not text:
        return ""
    html = md.markdown(text, extensions=_EXTENSIONS, output_format="html")
    # только первая строка/абзац — для коротких подписей
    return str(
        bleach.clean(
            html,
            tags={"p", "code", "strong", "em", "a", "br"},
            attributes={"a": ["href"]},
            protocols=["http", "https", "mailto"],
            strip=True,
        )
    )
