"""Санитизация Markdown: XSS, код, таблицы."""

from __future__ import annotations

from web.markdown import render_inline, render_markdown


def test_basic_markdown_rendered() -> None:
    html = render_markdown("**жирный** и `код`")

    assert "<strong>жирный</strong>" in html
    assert "<code>код</code>" in html


def test_script_tag_is_stripped() -> None:
    html = render_markdown("<script>alert(1)</script>")

    assert "<script" not in html.lower()


def test_inline_event_handler_removed() -> None:
    html = render_markdown('<img src="x" onerror="alert(1)">')

    assert "onerror" not in html
    assert "<img" in html  # тег разрешён, а обработчик события — нет


def test_javascript_protocol_removed() -> None:
    html = render_markdown("[клик](javascript:alert(1))")

    assert "javascript:" not in html


def test_iframe_removed() -> None:
    html = render_markdown('<iframe src="https://evil.example"></iframe>')

    assert "<iframe" not in html


def test_fenced_code_block() -> None:
    html = render_markdown("```python\nprint(1)\n```")

    assert "<pre>" in html
    assert "codehilite" in html
    assert "print" in html


def test_table_extension() -> None:
    html = render_markdown("| a | b |\n|---|---|\n| 1 | 2 |")

    assert "<table>" in html
    assert "<td>1</td>" in html


def test_render_inline_keeps_only_inline_tags() -> None:
    html = render_inline("**важно** <div>блок</div>")

    assert "<strong>важно</strong>" in html
    assert "<div>" not in html


def test_empty_input() -> None:
    assert render_markdown("") == ""
    assert render_inline("") == ""


def test_render_is_repeatable_across_threads_like_calls() -> None:
    """Markdown-парсер не должен «залипать» между вызовами."""
    first = render_markdown("# Заголовок")
    second = render_markdown("обычный текст")

    assert "<h1>" in first
    assert "<h1>" not in second
