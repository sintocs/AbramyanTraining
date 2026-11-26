"""E2E-сценарий: регистрация → решение задачи → Accepted → прогресс."""

from __future__ import annotations

from typing import Any

import pytest
from content.models import Task
from django.urls import reverse

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

SOLUTION = "a, b = map(int, input().split())\nprint(a + b)\n"


def test_register_solve_and_see_progress(
    page: Any,
    live: Any,
    task: Task,
    real_runner: None,
) -> None:
    base = str(live.url)

    # 1. Регистрация (кнопка именно в форме, а не «Выйти» в шапке).
    page.goto(f"{base}{reverse('accounts:register')}")
    page.fill("#id_email", "e2e@example.com")
    page.fill("#id_display_name", "E2E")
    page.fill("#id_password1", "strong-pass-12345")
    page.fill("#id_password2", "strong-pass-12345")
    page.click("#main form button[type=submit]")
    page.wait_for_url("**/dashboard/", timeout=20_000)

    # 2. Задача и отправка решения через htmx.
    page.goto(f"{base}{task.get_absolute_url()}")
    page.wait_for_selector("#code", state="visible")
    page.fill("#code", SOLUTION)
    page.click("#run-button")
    page.wait_for_selector("#results .badge-ok", timeout=30_000)
    assert "Принято" in page.inner_text("#results")

    # 3. Прогресс на дашборде: счётчик и последняя попытка с вердиктом.
    page.goto(f"{base}{reverse('web:dashboard')}")
    body = page.inner_text("body")
    assert "1 / 1" in body
    assert "Принято" in body


def test_guest_can_open_task_and_run(
    page: Any,
    live: Any,
    task: Task,
    real_runner: None,
) -> None:
    base = str(live.url)

    page.goto(f"{base}{reverse('web:catalog')}")
    page.wait_for_selector("text=Задача 1")

    page.goto(f"{base}{task.get_absolute_url()}")
    page.wait_for_selector("#code", state="visible")
    assert page.locator("#run-button").is_visible()
