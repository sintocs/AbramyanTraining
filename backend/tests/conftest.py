"""Общие фикстуры тестов."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from accounts.models import User
from content.models import Section, Task
from django.core.cache import cache
from django.test import Client

from shared.contract import RunRequest, RunResult, TestResult
from shared.contract import Verdict as ContractVerdict
from tests.factories import make_section, make_task


@pytest.fixture(autouse=True)
def _test_settings(settings: Any, tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Изолируем тесты от продакшен-настроек.

    * staticfiles без манифеста: `{% static %}` не требует collectstatic;
    * STATIC_ROOT во временном каталоге: WhiteNoise не ищет несуществующую папку;
    * чистый кэш: агрегаты каталога кэшируются между запросами.
    """
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    settings.STATIC_ROOT = str(tmp_path_factory.mktemp("static"))
    # WhiteNoise берёт файлы через finders, а не из пустого STATIC_ROOT.
    settings.WHITENOISE_AUTOREFRESH = True
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def user(db: Any) -> User:
    return User.objects.create_user(
        email="student@example.com",
        password="pass12345",
        display_name="Студент",
    )


@pytest.fixture
def section(db: Any) -> Section:
    return make_section()


@pytest.fixture
def task(section: Section) -> Task:
    return make_task(section)


@pytest.fixture
def other_user(db: Any) -> User:
    return User.objects.create_user(
        email="other@example.com",
        password="pass12345",
        display_name="Другой",
    )


@pytest.fixture
def client_logged_in(client: Client, user: User) -> Client:
    client.force_login(user)
    return client


def _ok_runner(request: RunRequest) -> RunResult:
    return RunResult(
        submission_id=request.submission_id,
        verdict=ContractVerdict.OK,
        tests=[
            TestResult(index=test.index, verdict=ContractVerdict.OK, time_ms=3)
            for test in request.tests
        ],
        total_time_ms=3 * len(request.tests),
    )


@pytest.fixture
def sync_runner(monkeypatch: pytest.MonkeyPatch, settings: Any) -> None:
    """Синхронная проверка: код исполняется раннером, но без Celery/Redis."""
    settings.RUNNER_MODE = "sync"
    monkeypatch.setattr("practice.tasks.run_in_runner", _ok_runner)
