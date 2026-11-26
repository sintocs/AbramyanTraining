"""OAuth-вход через GitHub и Google (authorization code flow).

SSRF-защита: URL'ы провайдеров фиксированы в коде, редирект — только на
собственный callback. state хранится в сессии и проверяется.
"""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from typing import Any

import httpx
from django.conf import settings
from django.contrib.auth import login
from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect

from accounts.models import OAuthIdentity, User
from accounts.services import merge_guest_into

logger = logging.getLogger("abramyan.oauth")


@dataclass(frozen=True)
class Provider:
    name: str
    authorize_url: str
    token_url: str
    userinfo_url: str
    scope: str
    client_id: str
    client_secret: str
    emails_url: str = ""

    @property
    def configured(self) -> bool:
        return bool(self.client_id and self.client_secret)


def get_provider(name: str) -> Provider | None:
    if name == "github":
        if not (settings.GITHUB_OAUTH_CLIENT_ID and settings.GITHUB_OAUTH_CLIENT_SECRET):
            return None
        return Provider(
            name="github",
            authorize_url="https://github.com/login/oauth/authorize",
            token_url="https://github.com/login/oauth/access_token",
            userinfo_url="https://api.github.com/user",
            emails_url="https://api.github.com/user/emails",
            scope="read:user user:email",
            client_id=settings.GITHUB_OAUTH_CLIENT_ID,
            client_secret=settings.GITHUB_OAUTH_CLIENT_SECRET,
        )
    if name == "google":
        if not (settings.GOOGLE_OAUTH_CLIENT_ID and settings.GOOGLE_OAUTH_CLIENT_SECRET):
            return None
        return Provider(
            name="google",
            authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
            token_url="https://oauth2.googleapis.com/token",
            userinfo_url="https://openidconnect.googleapis.com/v1/userinfo",
            scope="openid email profile",
            client_id=settings.GOOGLE_OAUTH_CLIENT_ID,
            client_secret=settings.GOOGLE_OAUTH_CLIENT_SECRET,
        )
    return None


def start(request: HttpRequest, name: str) -> HttpResponse:
    provider = get_provider(name)
    if provider is None or not provider.configured:
        return HttpResponseBadRequest("OAuth provider is not configured")
    state = secrets.token_urlsafe(24)
    request.session[f"oauth_state_{name}"] = state
    callback = request.build_absolute_uri(f"/accounts/oauth/{name}/callback/")
    params = {
        "client_id": provider.client_id,
        "redirect_uri": callback,
        "scope": provider.scope,
        "state": state,
        "response_type": "code",
    }
    if name == "google":
        params["access_type"] = "online"
        params["prompt"] = "select_account"
    url = str(httpx.URL(provider.authorize_url, params=params))
    return redirect(url)


def _exchange_code(provider: Provider, code: str, callback: str) -> str:
    with httpx.Client(timeout=15) as client:
        response = client.post(
            provider.token_url,
            data={
                "client_id": provider.client_id,
                "client_secret": provider.client_secret,
                "code": code,
                "redirect_uri": callback,
                "grant_type": "authorization_code",
            },
            headers={"Accept": "application/json"},
        )
    response.raise_for_status()
    payload = response.json()
    token = payload.get("access_token")
    if not token:
        msg = "no access_token in response"
        raise ValueError(msg)
    return str(token)


def _fetch_identity(provider: Provider, token: str) -> tuple[str, str, str]:
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    with httpx.Client(timeout=15, headers=headers) as client:
        response = client.get(provider.userinfo_url)
        response.raise_for_status()
        data: dict[str, Any] = response.json()

        email = data.get("email") or ""
        if not email and provider.emails_url:
            emails = client.get(provider.emails_url).json()
            primary = next(
                (e for e in emails if e.get("primary") and e.get("verified")),
                next((e for e in emails if e.get("verified")), None),
            )
            if primary:
                email = primary["email"]

    external_id = str(data.get("id") or data.get("sub") or "")
    name = data.get("name") or data.get("login") or ""
    if not external_id:
        msg = "provider did not return an id"
        raise ValueError(msg)
    return external_id, email.lower(), str(name)


def callback(request: HttpRequest, name: str) -> HttpResponse:
    provider = get_provider(name)
    if provider is None or not provider.configured:
        return HttpResponseBadRequest("OAuth provider is not configured")

    state = request.GET.get("state", "")
    expected = request.session.pop(f"oauth_state_{name}", "")
    if not state or not expected or not secrets.compare_digest(state, expected):
        return HttpResponseBadRequest("invalid oauth state")

    code = request.GET.get("code", "")
    if not code:
        return HttpResponseBadRequest("missing code")

    callback_url = request.build_absolute_uri(f"/accounts/oauth/{name}/callback/")
    try:
        token = _exchange_code(provider, code, callback_url)
        external_id, email, display_name = _fetch_identity(provider, token)
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("oauth_failed", extra={"provider": name, "error": str(exc)})
        return HttpResponseBadRequest("oauth failed")

    if not email:
        return HttpResponseBadRequest("email is required")

    identity = (
        OAuthIdentity.objects.filter(
            provider=name,
            external_id=external_id,
        )
        .select_related("user")
        .first()
    )
    if identity is not None:
        user = identity.user
    else:
        found = User.objects.filter(email=email).first()
        if found is None:
            found = User.objects.create_user(email=email, display_name=display_name[:120])
        user = found
        OAuthIdentity.objects.get_or_create(
            user=user,
            provider=name,
            external_id=external_id,
        )

    guest = request.user if request.user.is_authenticated and request.user.is_guest else None
    if guest is not None:
        merge_guest_into(guest, user)

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("web:dashboard")
