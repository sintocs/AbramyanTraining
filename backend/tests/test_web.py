"""HTML-страницы: рендеринг, доступ, отправка решения, черновики."""

from __future__ import annotations

import pytest
from accounts.models import User
from content.models import Task
from django.test import Client
from django.urls import reverse
from practice.models import Draft, Progress, Submission

from tests.factories import make_task

pytestmark = pytest.mark.django_db


def test_home_renders(client: Client, task: Task) -> None:
    response = client.get(reverse("web:home"))

    assert response.status_code == 200
    assert "Abramyan" in response.content.decode() or "Тренажёр" in response.content.decode()


def test_catalog_renders_tasks(client: Client, task: Task) -> None:
    response = client.get(reverse("web:catalog"))

    assert response.status_code == 200
    assert "Задача 1" in response.content.decode()


def test_catalog_htmx_returns_partial(client: Client, task: Task) -> None:
    response = client.get(reverse("web:catalog"), HTTP_HX_REQUEST="true")

    assert response.status_code == 200
    body = response.content.decode()
    assert "Задача 1" in body
    assert "<html" not in body


def test_catalog_filters_by_section(client: Client) -> None:
    from tests.factories import make_section

    begin = make_section(code="begin", slug="begin", order=1)
    other = make_section(code="integer", slug="integer", order=2)
    make_task(begin, number=1)
    make_task(other, number=1)

    response = client.get(reverse("web:catalog"), {"section": "integer"})

    assert response.status_code == 200
    body = response.content.decode()
    assert "Раздел integer" in body
    assert "Задача 1" in body


def test_task_detail_renders_statement_and_hints(client: Client, task: Task) -> None:
    response = client.get(reverse("web:task", kwargs={"slug": task.slug}))

    assert response.status_code == 200
    body = response.content.decode()
    assert "Сложите два целых числа." in body
    assert "Подсказка уровня 1" in body


def test_task_detail_404_for_unknown_slug(client: Client) -> None:
    assert client.get(reverse("web:task", kwargs={"slug": "nope"})).status_code == 404


def test_unpublished_task_is_hidden(client: Client, task: Task) -> None:
    task.is_published = False
    task.save(update_fields=["is_published"])

    assert client.get(reverse("web:task", kwargs={"slug": task.slug})).status_code == 404


def test_guest_can_run_without_account(
    client: Client,
    task: Task,
    sync_runner: None,
) -> None:
    """Гость — полноценный пользователь: решает сразу, прогресс переносится
    при регистрации (см. accounts.services.merge_guest_into)."""
    response = client.post(
        reverse("web:run", kwargs={"slug": task.slug}),
        {"code": "print(5)"},
    )

    assert response.status_code == 200
    submission = Submission.objects.get()
    assert submission.user.is_guest
    assert submission.verdict == "OK"


def test_run_accepts_solution(
    client_logged_in: Client,
    user: User,
    task: Task,
    sync_runner: None,
) -> None:
    response = client_logged_in.post(
        reverse("web:run", kwargs={"slug": task.slug}),
        {"code": "print(5)"},
    )

    assert response.status_code == 200
    body = response.content.decode()
    assert "Принято" in body
    assert Progress.objects.get(user=user, task=task).status == Progress.Status.SOLVED


def test_run_rejects_empty_code(
    client_logged_in: Client,
    task: Task,
    sync_runner: None,
) -> None:
    response = client_logged_in.post(
        reverse("web:run", kwargs={"slug": task.slug}),
        {"code": "  "},
    )

    assert response.status_code == 400
    assert Submission.objects.count() == 0


def test_run_rejects_oversized_code(client_logged_in: Client, task: Task) -> None:
    response = client_logged_in.post(
        reverse("web:run", kwargs={"slug": task.slug}),
        {"code": "x" * (64 * 1024 + 1)},
    )

    assert response.status_code == 400


def test_draft_saved(client_logged_in: Client, user: User, task: Task) -> None:
    response = client_logged_in.post(
        reverse("web:draft", kwargs={"slug": task.slug}),
        {"code": "print(42)"},
    )

    assert response.status_code == 200
    assert Draft.objects.get(user=user, task=task).code == "print(42)"


def test_dashboard_renders(client_logged_in: Client) -> None:
    response = client_logged_in.get(reverse("web:dashboard"))

    assert response.status_code == 200


def test_profile_updates_settings(client_logged_in: Client, user: User) -> None:
    response = client_logged_in.post(
        reverse("web:profile"),
        {"display_name": "Новое имя", "locale": "en", "daily_goal": "7"},
    )

    assert response.status_code == 302
    user.refresh_from_db()
    assert user.display_name == "Новое имя"
    assert user.locale == "en"
    assert user.daily_goal == 7


def test_healthz(client: Client) -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["db"] is True


def test_sitemap_lists_published_tasks(client: Client, task: Task) -> None:
    response = client.get("/sitemap.xml")

    assert response.status_code == 200
    assert task.slug.encode() in response.content


def test_guest_session_created_for_catalog(client: Client) -> None:
    response = client.get(reverse("web:catalog"))

    assert response.status_code == 200
    assert User.objects.filter(is_guest=True).count() == 1


def test_guest_session_not_created_for_home(client: Client) -> None:
    client.get(reverse("web:home"))

    assert User.objects.filter(is_guest=True).count() == 0
