"""Регистрация, вход, перенос гостя, OAuth."""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from accounts import oauth
from accounts.models import User
from django.test import Client
from django.urls import reverse
from practice.models import Progress

from tests.factories import make_task

pytestmark = pytest.mark.django_db


def test_register_creates_user_and_logs_in(client: Client) -> None:
    response = client.post(
        reverse("accounts:register"),
        {
            "email": "New@Example.com",
            "display_name": "Новичок",
            "password1": "strong-pass-123",
            "password2": "strong-pass-123",
        },
    )

    assert response.status_code == 302
    user = User.objects.get(email="new@example.com")
    assert user.check_password("strong-pass-123")
    assert client.session["_auth_user_id"] == str(user.pk)


def test_register_rejects_taken_email(client: Client, user: User) -> None:
    response = client.post(
        reverse("accounts:register"),
        {
            "email": user.email,
            "display_name": "Дубль",
            "password1": "strong-pass-123",
            "password2": "strong-pass-123",
        },
    )

    assert response.status_code == 200
    assert User.objects.filter(email=user.email).count() == 1


def test_register_rejects_password_mismatch(client: Client) -> None:
    response = client.post(
        reverse("accounts:register"),
        {
            "email": "mismatch@example.com",
            "display_name": "Кто-то",
            "password1": "strong-pass-123",
            "password2": "another-pass-123",
        },
    )

    assert response.status_code == 200
    assert not User.objects.filter(email="mismatch@example.com").exists()


def test_register_moves_guest_progress(client: Client) -> None:
    task = make_task()
    guest = User.objects.create_guest()
    Progress.objects.create(user=guest, task=task, status=Progress.Status.SOLVED)
    client.force_login(guest)

    response = client.post(
        reverse("accounts:register"),
        {
            "email": "fresh@example.com",
            "display_name": "Гость",
            "password1": "strong-pass-123",
            "password2": "strong-pass-123",
        },
    )

    assert response.status_code == 302
    new_user = User.objects.get(email="fresh@example.com")
    assert Progress.objects.filter(user=new_user, task=task).exists()
    assert not User.objects.filter(pk=guest.pk).exists()


def test_register_redirects_authenticated_user(client_logged_in: Client) -> None:
    response = client_logged_in.get(reverse("accounts:register"))

    assert response.status_code == 302


def test_guest_can_open_login_form(client: Client) -> None:
    guest = User.objects.create_guest()
    client.force_login(guest)

    assert client.get(reverse("accounts:login")).status_code == 200


def test_login_merges_guest_into_existing_account(client: Client) -> None:
    task = make_task()
    guest = User.objects.create_guest()
    Progress.objects.create(user=guest, task=task, status=Progress.Status.SOLVED)
    client.force_login(guest)
    target = User.objects.create_user(email="target@example.com", password="pass12345")

    response = client.post(
        reverse("accounts:login"),
        {"username": target.email, "password": "pass12345"},
    )

    assert response.status_code == 302
    assert Progress.objects.filter(user=target, task=task).exists()
    assert not User.objects.filter(pk=guest.pk).exists()


def test_oauth_start_without_config_is_bad_request(
    client: Client,
    settings: Any,
) -> None:
    settings.GITHUB_OAUTH_CLIENT_ID = ""
    settings.GITHUB_OAUTH_CLIENT_SECRET = ""

    response = client.get(reverse("accounts:oauth_start", args=["github"]))

    assert response.status_code == 400


def test_oauth_start_redirects_with_state(client: Client, settings: Any) -> None:
    settings.GITHUB_OAUTH_CLIENT_ID = "client-id"
    settings.GITHUB_OAUTH_CLIENT_SECRET = "client-secret"

    response = client.get(reverse("accounts:oauth_start", args=["github"]))

    assert response.status_code == 302
    location = urlparse(response["Location"])
    params = parse_qs(location.query)
    assert location.netloc == "github.com"
    assert params["state"][0] == client.session["oauth_state_github"]


def test_oauth_callback_rejects_bad_state(client: Client, settings: Any) -> None:
    settings.GITHUB_OAUTH_CLIENT_ID = "client-id"
    settings.GITHUB_OAUTH_CLIENT_SECRET = "client-secret"
    session = client.session
    session["oauth_state_github"] = "expected"
    session.save()

    response = client.get(
        reverse("accounts:oauth_callback", args=["github"]),
        {"state": "forged", "code": "abc"},
    )

    assert response.status_code == 400


def test_oauth_callback_logs_in_existing_user(
    client: Client,
    settings: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings.GOOGLE_OAUTH_CLIENT_ID = "client-id"
    settings.GOOGLE_OAUTH_CLIENT_SECRET = "client-secret"
    user = User.objects.create_user(email="oauth@example.com", display_name="OAuth")
    session = client.session
    session["oauth_state_google"] = "state"
    session.save()
    monkeypatch.setattr(oauth, "_exchange_code", lambda *_: "token")
    monkeypatch.setattr(
        oauth,
        "_fetch_identity",
        lambda *_: ("ext-1", "oauth@example.com", "OAuth"),
    )

    response = client.get(
        reverse("accounts:oauth_callback", args=["google"]),
        {"state": "state", "code": "code"},
    )

    assert response.status_code == 302
    assert client.session["_auth_user_id"] == str(user.pk)
    assert user.oauth_identities.filter(provider="google").exists()


def test_oauth_callback_creates_user_when_unknown(
    client: Client,
    settings: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings.GITHUB_OAUTH_CLIENT_ID = "client-id"
    settings.GITHUB_OAUTH_CLIENT_SECRET = "client-secret"
    session = client.session
    session["oauth_state_github"] = "state"
    session.save()
    monkeypatch.setattr(oauth, "_exchange_code", lambda *_: "token")
    monkeypatch.setattr(
        oauth,
        "_fetch_identity",
        lambda *_: ("ext-2", "new@example.com", "Новый"),
    )

    response = client.get(
        reverse("accounts:oauth_callback", args=["github"]),
        {"state": "state", "code": "code"},
    )

    assert response.status_code == 302
    assert User.objects.filter(email="new@example.com").exists()


def test_oauth_callback_missing_code(client: Client, settings: Any) -> None:
    settings.GITHUB_OAUTH_CLIENT_ID = "client-id"
    settings.GITHUB_OAUTH_CLIENT_SECRET = "client-secret"
    session = client.session
    session["oauth_state_github"] = "state"
    session.save()

    response = client.get(
        reverse("accounts:oauth_callback", args=["github"]),
        {"state": "state"},
    )

    assert response.status_code == 400
