"""Окружение e2e: браузер Chromium поверх живого сервера Django.

Тесты помечены `e2e` и по умолчанию не запускаются (см. addopts в pyproject).
Запуск: `pytest -m e2e`. Нужны браузеры: `playwright install chromium`.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

# Playwright держит собственный event loop в главном потоке, и Django
# принимает это за async-контекст, запрещая синхронные ORM-вызовы в фикстурах.
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "1")


@pytest.fixture(scope="session")
def browser() -> Iterator[Any]:
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as playwright:
        try:
            instance = playwright.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - браузер может быть не установлен
            pytest.skip(f"Chromium недоступен: {exc}")
        yield instance
        instance.close()


@pytest.fixture
def page(browser: Any) -> Iterator[Any]:
    context = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ru-RU")
    # CodeMirror тянется с CDN: в e2e проверяем штатный fallback на textarea.
    context.route("https://esm.sh/**", lambda route: route.abort())
    new_page = context.new_page()
    yield new_page
    context.close()


@pytest.fixture
def static_root(settings: Any) -> Path:
    """Статика для живого сервера: отдаём из finders, минуя STATIC_ROOT."""
    from django.conf import settings as django_settings

    settings.ALLOWED_HOSTS = ["*"]
    settings.WHITENOISE_USE_FINDERS = True
    settings.WHITENOISE_AUTOREFRESH = True
    # STATIC_ROOT по умолчанию пуст до collectstatic — WhiteNoise ругался бы
    # предупреждением, поэтому указываем существующий каталог исходников.
    root = Path(django_settings.BASE_DIR) / "static"
    settings.STATIC_ROOT = str(root)
    return root


@pytest.fixture
def live(static_root: Path, live_server: Any) -> Any:
    """Живой сервер: статика через finders, любой Host разрешён."""
    assert static_root.exists()
    return live_server


@pytest.fixture
def real_runner(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Реальное исполнение кода в локальной песочнице (без HTTP-сервиса)."""
    from runner.execute import execute

    settings.RUNNER_MODE = "sync"
    monkeypatch.setattr("practice.tasks.run_in_runner", execute)
