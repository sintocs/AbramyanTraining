"""Гостевой режим: аноним получает локальный аккаунт-гостя, который потом
можно «забрать» регистрацией (прогресс переносится)."""

from __future__ import annotations

from collections.abc import Callable

from accounts.models import User
from django.contrib.auth import login
from django.http import HttpRequest, HttpResponse

BOT_MARKERS = ("bot", "crawl", "spider", "slurp", "preview", "curl", "wget", "headless")
SKIP_PREFIXES = (
    "/admin",
    "/static",
    "/media",
    "/healthz",
    "/api/schema",
    "/api/docs",
    "/favicon",
    "/robots.txt",
    "/i18n/",
)
GUEST_PREFIXES = (
    "/catalog",
    "/tasks/",
    "/dashboard",
    "/profile",
)


class GuestSessionMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        request.is_guest = False  # type: ignore[attr-defined]
        if self._needs_guest(request):
            guest = User.objects.create_guest()
            login(request, guest, backend="django.contrib.auth.backends.ModelBackend")
            request.user = guest
            request.is_guest = True  # type: ignore[attr-defined]
        return self.get_response(request)

    @staticmethod
    def _needs_guest(request: HttpRequest) -> bool:
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            return False
        path = request.path_info
        if any(path.startswith(prefix) for prefix in SKIP_PREFIXES):
            return False
        if not any(path.startswith(prefix) for prefix in GUEST_PREFIXES):
            return False
        ua = request.META.get("HTTP_USER_AGENT", "").lower()
        return not any(marker in ua for marker in BOT_MARKERS)
