"""Контекст-процессоры: язык интерфейса, доступность OAuth, навигация."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.http import HttpRequest

from web.i18n import tr


def ui(request: HttpRequest) -> dict[str, Any]:
    lang = (getattr(request, "LANGUAGE_CODE", None) or "ru")[:2]
    user = getattr(request, "user", None)
    is_guest = bool(user is not None and user.is_authenticated and getattr(user, "is_guest", False))
    return {
        "LANG": lang,
        "UI_LANG": lang,
        "t": lambda key: tr(key, lang),
        "IS_GUEST": is_guest,
        "OAUTH_GITHUB": bool(settings.GITHUB_OAUTH_CLIENT_ID),
        "OAUTH_GOOGLE": bool(settings.GOOGLE_OAUTH_CLIENT_ID),
        "APP_NAME": tr("app.name", lang),
        "DEBUG": settings.DEBUG,
    }
