"""Типизированный доступ к request.user.

django-stubs объявляет `HttpRequest.user` как `User | AnonymousUser`, поэтому
без явного сужения mypy strict не даёт передавать пользователя в сервисы.
Гостевой middleware и `@login_required` гарантируют реального `User`, но
проверка `is_authenticated` не сужает union для mypy — приводим тип здесь
в одном месте, а не в каждом вью.
"""

from __future__ import annotations

from typing import cast

from django.http import HttpRequest

from accounts.models import User


def current_user(request: HttpRequest) -> User:
    """Пользователь для вьюх, где аутентификация обязательна.

    Вызывать только под `@login_required` / `IsAuthenticated` или на страницах
    с гостевым middleware: там `request.user` — настоящий `User`.
    """
    return cast(User, request.user)


def optional_user(request: HttpRequest) -> User | None:
    """Пользователь или None для публичных страниц и анонимных API-запросов."""
    user = request.user
    if getattr(user, "is_authenticated", False):
        return cast(User, user)
    return None
