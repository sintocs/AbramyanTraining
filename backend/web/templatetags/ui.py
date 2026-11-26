"""Шаблонные теги: переводы, markdown, бейджи, пагинация."""

from __future__ import annotations

from typing import Any

from django import template
from django.utils.safestring import mark_safe

from web.i18n import tr as _tr
from web.markdown import render_markdown

register = template.Library()

STATUS_CLASSES = {
    "not_started": "badge badge-muted",
    "in_progress": "badge badge-warn",
    "solved": "badge badge-ok",
    "review": "badge badge-info",
}
VERDICT_CLASSES = {
    "OK": "badge badge-ok",
    "WA": "badge badge-err",
    "RE": "badge badge-err",
    "TLE": "badge badge-warn",
    "MLE": "badge badge-warn",
    "OLE": "badge badge-warn",
    "CE": "badge badge-err",
    "IE": "badge badge-muted",
    "queued": "badge badge-muted",
    "running": "badge badge-info",
}


@register.simple_tag(takes_context=True)
def tr(context: dict[str, Any], key: str) -> str:
    lang = context.get("LANG", "ru")
    return _tr(key, lang)


@register.filter(name="tr")
def tr_filter(key: str, lang: str = "ru") -> str:
    return _tr(key, lang)


@register.filter(name="md")
def md_filter(text: str) -> str:
    return mark_safe(render_markdown(text))


@register.filter(name="status_label")
def status_label(status: str, lang: str = "ru") -> str:
    return _tr(f"status.{status or 'not_started'}", lang)


@register.filter(name="status_class")
def status_class(status: str) -> str:
    return STATUS_CLASSES.get(status or "not_started", "badge badge-muted")


@register.filter(name="verdict_label")
def verdict_label(verdict: str, lang: str = "ru") -> str:
    if not verdict:
        return "—"
    return _tr(f"verdict.{verdict}", lang)


@register.filter(name="verdict_class")
def verdict_class(verdict: str) -> str:
    return VERDICT_CLASSES.get(verdict or "", "badge badge-muted")


@register.simple_tag
def difficulty_dots(level: int) -> str:
    filled = max(0, min(5, int(level)))
    dots = "".join(f'<span class="dot {"dot-on" if i < filled else ""}"></span>' for i in range(5))
    return mark_safe(f'<span class="dots" aria-label="сложность {filled} из 5">{dots}</span>')


@register.simple_tag(takes_context=True)
def query_replace(context: dict[str, Any], **kwargs: Any) -> str:
    request = context["request"]
    qd = request.GET.copy()
    for key, value in kwargs.items():
        if value in (None, ""):
            qd.pop(key, None)
        else:
            qd[key] = str(value)
    qd.pop("page", None)
    return f"?{qd.urlencode()}" if qd else "?"


@register.filter(name="pct")
def pct(part: int, total: int) -> int:
    if not total:
        return 0
    return round(part * 100 / total)


@register.filter(name="divide")
def divide(value: float, arg: float) -> float:
    return value / arg if arg else 0
