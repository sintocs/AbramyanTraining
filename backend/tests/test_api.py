"""REST API: каталог, детали, отправка, идемпотентность, доступ."""

from __future__ import annotations

import uuid

import pytest
from accounts.models import User
from content.models import Task
from django.urls import reverse
from practice import services
from practice.models import Progress, Submission
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


@pytest.fixture
def api() -> APIClient:
    return APIClient()


def test_list_tasks_is_public(api: APIClient, task: Task) -> None:
    response = api.get("/api/v1/tasks/")

    assert response.status_code == 200
    assert response.data["count"] == 1
    row = response.data["results"][0]
    assert row["slug"] == task.slug
    assert row["title"] == "Задача 1"
    assert row["status"] == Progress.Status.NOT_STARTED
    assert "statement" not in row


def test_detail_hides_hidden_tests_and_returns_samples(api: APIClient, task: Task) -> None:
    response = api.get(f"/api/v1/tasks/{task.slug}/")

    assert response.status_code == 200
    assert response.data["statement"] == "Сложите два целых числа."
    assert [t["index"] for t in response.data["sample_tests"]] == [1]
    assert len(response.data["hints"]) == 3
    assert "test_cases" not in response.data


def test_detail_switches_language(api: APIClient, task: Task) -> None:
    response = api.get(f"/api/v1/tasks/{task.slug}/?lang=en")

    assert response.data["title"] == "Task 1"
    assert response.data["statement"] == "Add two integers."


def test_detail_404_for_unpublished(api: APIClient, task: Task) -> None:
    task.is_published = False
    task.save(update_fields=["is_published"])

    assert api.get(f"/api/v1/tasks/{task.slug}/").status_code == 404


def test_submit_requires_authentication(api: APIClient, task: Task) -> None:
    response = api.post(
        "/api/v1/submissions/",
        {"task": task.slug, "code": "print(5)"},
        format="json",
    )

    assert response.status_code in (401, 403)
    assert Submission.objects.count() == 0


def test_submit_runs_and_records_progress(
    api: APIClient,
    user: User,
    task: Task,
    sync_runner: None,
) -> None:
    api.force_authenticate(user=user)

    response = api.post(
        "/api/v1/submissions/",
        {"task": task.slug, "code": "print(5)"},
        format="json",
    )

    assert response.status_code == 201, response.data
    assert response.data["verdict"] == "OK"
    assert response.data["status"] == Submission.Status.FINISHED
    assert len(response.data["results"]) == 2
    assert Progress.objects.get(user=user, task=task).status == Progress.Status.SOLVED


def test_submit_is_idempotent_by_client_token(
    api: APIClient,
    user: User,
    task: Task,
    sync_runner: None,
) -> None:
    api.force_authenticate(user=user)
    token = str(uuid.uuid4())
    body = {"task": task.slug, "code": "print(5)", "client_token": token}

    first = api.post("/api/v1/submissions/", body, format="json")
    second = api.post("/api/v1/submissions/", body, format="json")

    assert first.status_code == second.status_code == 201
    assert first.data["id"] == second.data["id"]
    assert Submission.objects.count() == 1


def test_submit_empty_code_returns_domain_error(
    api: APIClient,
    user: User,
    task: Task,
    sync_runner: None,
) -> None:
    api.force_authenticate(user=user)

    response = api.post(
        "/api/v1/submissions/",
        {"task": task.slug, "code": "   "},
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["code"] == "empty_code"


def test_submissions_are_scoped_to_owner(
    api: APIClient,
    user: User,
    other_user: User,
    task: Task,
) -> None:
    own = services.submit_solution(user, task, "print(1)")
    foreign = services.submit_solution(other_user, task, "print(2)")

    api.force_authenticate(user=user)
    listing = api.get("/api/v1/submissions/")

    assert listing.status_code == 200
    assert [row["id"] for row in listing.data["results"]] == [own.pk]
    assert api.get(f"/api/v1/submissions/{foreign.pk}/").status_code == 404


def test_my_submissions_requires_auth(api: APIClient, task: Task) -> None:
    url = f"/api/v1/tasks/{task.slug}/my-submissions/"

    assert api.get(url).status_code in (401, 403)


def test_my_submissions_returns_history(
    api: APIClient,
    user: User,
    task: Task,
) -> None:
    services.submit_solution(user, task, "print(1)")
    services.submit_solution(user, task, "print(2)")
    api.force_authenticate(user=user)

    response = api.get(f"/api/v1/tasks/{task.slug}/my-submissions/")

    assert response.status_code == 200
    assert len(response.data) == 2


def test_progress_endpoint(api: APIClient, user: User, task: Task) -> None:
    Progress.objects.create(user=user, task=task, status=Progress.Status.SOLVED)
    api.force_authenticate(user=user)

    response = api.get("/api/v1/progress/")

    assert response.status_code == 200
    assert response.data["summary"]["solved"] == 1
    assert response.data["sections"][0]["total"] == 1
    assert response.data["rows"][0]["task_slug"] == task.slug


def test_me_endpoint(api: APIClient, user: User) -> None:
    api.force_authenticate(user=user)

    response = api.get("/api/v1/me/")

    assert response.status_code == 200
    assert response.data["email"] == user.email
    assert response.data["is_guest"] is False


def test_openapi_schema_is_generated(api: APIClient) -> None:
    response = api.get(reverse("api-schema"))

    assert response.status_code == 200
    assert b"/api/v1/tasks/" in response.content
