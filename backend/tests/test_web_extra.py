"""Дополнительные сценарии HTML-слоя: статус, черновики, health, служебные."""

from __future__ import annotations

from typing import Any

import pytest
from accounts.models import User
from content.models import Task
from django.test import Client
from django.urls import reverse
from django.utils import translation
from practice import services
from practice.models import Submission

from shared.contract import RunResult
from shared.contract import TestResult as ContractTestResult
from shared.contract import Verdict as ContractVerdict
from tests.factories import make_section, make_task

pytestmark = pytest.mark.django_db


def _failed_result(submission_id: int) -> RunResult:
    return RunResult(
        submission_id=submission_id,
        verdict=ContractVerdict.WRONG_ANSWER,
        tests=[
            ContractTestResult(
                index=1,
                verdict=ContractVerdict.WRONG_ANSWER,
                stdout="4",
                stderr="",
                time_ms=3,
            ),
        ],
        total_time_ms=3,
        first_failure=ContractTestResult(
            index=1,
            verdict=ContractVerdict.WRONG_ANSWER,
            stdout="4",
            stderr="",
        ),
    )


def test_submission_status_shows_verdict(
    client_logged_in: Client,
    user: User,
    task: Task,
) -> None:
    submission = services.submit_solution(user, task, "print(4)")
    services.apply_result(submission.pk, _failed_result(submission.pk))

    response = client_logged_in.get(
        reverse("web:submission_status", kwargs={"pk": submission.pk}),
    )

    assert response.status_code == 200
    assert "Неверный ответ" in response.content.decode()


def test_submission_status_is_scoped_to_owner(
    client_logged_in: Client,
    other_user: User,
    task: Task,
) -> None:
    foreign = services.submit_solution(other_user, task, "print(1)")

    response = client_logged_in.get(
        reverse("web:submission_status", kwargs={"pk": foreign.pk}),
    )

    assert response.status_code == 404


def test_task_detail_renders_last_attempt_and_diagnosis(
    client_logged_in: Client,
    user: User,
    task: Task,
) -> None:
    submission = services.submit_solution(user, task, "print(4)")
    services.apply_result(submission.pk, _failed_result(submission.pk))

    response = client_logged_in.get(reverse("web:task", kwargs={"slug": task.slug}))

    assert response.status_code == 200
    assert "Возможная причина" in response.content.decode()


def test_task_detail_english(client: Client, task: Task) -> None:
    with translation.override("en"):
        url = reverse("web:task", kwargs={"slug": task.slug})

    response = client.get(url)

    assert response.status_code == 200
    assert "Add two integers." in response.content.decode()


def test_draft_too_large_returns_413(client_logged_in: Client, task: Task) -> None:
    response = client_logged_in.post(
        reverse("web:draft", kwargs={"slug": task.slug}),
        {"code": "x" * (64 * 1024 + 1)},
    )

    assert response.status_code == 413


def test_run_rate_limit_returns_429(
    client_logged_in: Client,
    task: Task,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("web.views.is_ratelimited", lambda *_, **__: True)

    response = client_logged_in.post(
        reverse("web:run", kwargs={"slug": task.slug}),
        {"code": "print(1)"},
    )

    assert response.status_code == 429
    assert Submission.objects.count() == 0


def test_run_reports_enqueue_failure(
    client_logged_in: Client,
    user: User,
    task: Task,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(_pk: int) -> None:
        raise RuntimeError("broker down")

    monkeypatch.setattr("web.views.enqueue_submission", broken)

    response = client_logged_in.post(
        reverse("web:run", kwargs={"slug": task.slug}),
        {"code": "print(1)"},
    )

    assert response.status_code == 503
    submission = Submission.objects.get(user=user, task=task)
    assert submission.status == Submission.Status.FAILED


def test_profile_ignores_invalid_goal_and_locale(
    client_logged_in: Client,
    user: User,
) -> None:
    response = client_logged_in.post(
        reverse("web:profile"),
        {"display_name": "Имя", "locale": "de", "daily_goal": "сто"},
    )

    assert response.status_code == 302
    user.refresh_from_db()
    assert user.locale == "ru"
    assert user.daily_goal == 3


def test_profile_get_renders(client_logged_in: Client) -> None:
    assert client_logged_in.get(reverse("web:profile")).status_code == 200


def test_dashboard_shows_recommendation(client_logged_in: Client) -> None:
    section = make_section()
    make_task(section, number=1)
    make_task(section, number=2)

    response = client_logged_in.get(reverse("web:dashboard"))

    assert response.status_code == 200


def test_offline_and_shortcuts_render(client: Client) -> None:
    assert client.get(reverse("web:offline")).status_code == 200
    assert client.get(reverse("web:shortcuts")).status_code == 200


def test_healthz_deep_includes_runner(
    client: Client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "practice.runner_client.health",
        lambda: {"ok": True, "status": 200},
    )

    response = client.get("/healthz", {"deep": "1"})

    assert response.status_code == 200
    assert response.json()["runner"]["ok"] is True


def test_healthz_queue_depth_without_redis(
    client: Client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CELERY_BROKER_URL", "amqp://guest@localhost//")

    response = client.get("/healthz")

    assert response.json()["queue"] is None


def test_healthz_queue_depth_reads_redis(
    client: Client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Redis:
        @classmethod
        def from_url(cls, _url: str) -> Any:
            return cls()

        def llen(self, _name: str) -> int:
            return 5

    monkeypatch.setenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
    monkeypatch.setattr("redis.Redis", _Redis)

    response = client.get("/healthz")

    assert response.json()["queue"] == 5


def test_healthz_queue_depth_handles_redis_error(
    client: Client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Broken:
        @classmethod
        def from_url(cls, _url: str) -> Any:
            return cls()

        def llen(self, _name: str) -> int:
            raise RuntimeError("redis down")

    monkeypatch.setenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
    monkeypatch.setattr("redis.Redis", _Broken)

    response = client.get("/healthz")

    assert response.json()["queue"] is None


def test_healthz_reports_degraded_when_db_down(
    client: Client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("web.health._db_ok", lambda: False)

    response = client.get("/healthz")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
