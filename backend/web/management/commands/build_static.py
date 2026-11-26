"""Сборка статической демо-версии сайта для GitHub Pages.

Страницы рендерятся теми же Django-шаблонами, что и рабочее приложение,
поэтому вид совпадает. Отличия статической версии:

* нет аккаунтов, прогресса и серверных запросов;
* проверка решений выполняется в браузере через Pyodide (Web Worker);
* все ссылки переписываются в плоские файлы (`catalog.html`,
  `task-<slug>.html`), чтобы сайт работал из подкаталога GitHub Pages.

Запуск::

    python backend/manage.py build_static --output site
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from content.models import Hint, Solution, Task, TestCase
from content.services import (
    CatalogFilters,
    catalog_queryset,
    neighbors,
    sections_with_stats,
    task_of_the_day,
)
from django.conf import settings
from django.contrib.staticfiles.storage import StaticFilesStorage, staticfiles_storage
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Prefetch
from django.template.loader import render_to_string
from django.utils.functional import LazyObject

from web.i18n import tr

LANG = "ru"

# Страницы, которых в статической версии нет: ссылки ведут на главную.
_DEMO_LABELS = {
    1: "task.hint_idea",
    2: "task.hint_algorithm",
    3: "task.hint_walkthrough",
}


def _base_context() -> dict[str, Any]:
    """Контекст, который обычно добавляют middleware и context processors."""
    return {
        "LANG": LANG,
        "UI_LANG": LANG,
        "t": lambda key: tr(key, LANG),
        "IS_GUEST": True,
        "OAUTH_GITHUB": False,
        "OAUTH_GOOGLE": False,
        "APP_NAME": tr("app.name", LANG),
        "DEBUG": False,
        "STATIC_DEMO": True,
        "messages": [],
        "request": SimpleNamespace(
            resolver_match=SimpleNamespace(url_name=""),
            get_full_path=lambda: "/",
            user=SimpleNamespace(short_name="", is_authenticated=False),
        ),
    }


def _display_sections() -> list[dict[str, Any]]:
    sections = sections_with_stats(None)
    for item in sections:
        item["section"].display_title = item["section"].title(LANG)
    return sections


def _hints_for(task: Task) -> list[dict[str, Any]]:
    hints = [h for h in task.hints.all() if h.language == LANG] or [
        h for h in task.hints.all() if h.language == "ru"
    ]
    return [
        {
            "level": hint.level,
            "label": tr(_DEMO_LABELS.get(hint.level, "task.hint_idea"), LANG),
            "text": hint.text_md,
        }
        for hint in sorted(hints, key=lambda hint: hint.level)
    ]


def _use_plain_static_storage() -> None:
    """Ссылаться на исходные файлы, а не на хэши manifest-хранилища.

    При DEBUG=0 Django включает ManifestStaticFilesStorage, который требует
    предварительного collectstatic. Демо копирует `backend/static` как есть,
    поэтому имена в HTML должны совпадать с именами файлов.
    """
    cast(LazyObject[Any], staticfiles_storage)._wrapped = StaticFilesStorage()


def _page_like() -> SimpleNamespace:
    """Заглушка страницы пагинатора: в демо выводим все задачи сразу."""
    return SimpleNamespace(
        has_other_pages=False,
        number=1,
        paginator=SimpleNamespace(num_pages=1),
    )


def _rewrite_urls(html: str) -> str:
    """Превращает абсолютные Django-ссылки в относительные файлы."""
    html = html.replace('="/static/', '="static/')
    html = re.sub(
        r'"(/tasks/([^/"]+))/"',
        lambda match: f'"task-{match.group(2)}.html"',
        html,
    )
    html = html.replace('="/catalog/?', '="catalog.html?')
    html = html.replace('="/catalog/"', '="catalog.html"')
    html = html.replace('="/"', '="index.html"')
    # Всё, чего в демо нет (аккаунты, дашборд, API, админка), ведёт на главную.
    return re.sub(r'"(/(?!/)[^"]*)"', '"index.html"', html)


class Command(BaseCommand):
    help = "Собирает статическую демо-версию сайта для GitHub Pages."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--output",
            default="site",
            help="Каталог сборки (по умолчанию site/ в корне проекта).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        _use_plain_static_storage()
        output = Path(options["output"])
        if not output.is_absolute():
            output = Path(settings.PROJECT_DIR) / output
        output = output.resolve()
        if output == Path(output.anchor) or output == Path(settings.PROJECT_DIR).resolve():
            raise CommandError("Некорректный каталог сборки")

        if output.exists():
            shutil.rmtree(output)
        output.mkdir(parents=True)

        static_src = Path(settings.STATICFILES_DIRS[0])
        shutil.copytree(static_src, output / "static")

        tasks = list(catalog_queryset(None, CatalogFilters()))
        for task in tasks:
            task.display_title = task.title(LANG)  # type: ignore[attr-defined]

        self._write_home(output)
        self._write_catalog(output, tasks)
        for task in tasks:
            self._write_task(output, task)

        self._write_manifest(output)
        (output / ".nojekyll").write_text("", encoding="utf-8")

        self.stdout.write(
            self.style.SUCCESS(
                f"Готово: {output} ({len(tasks)} задач, {len(tasks) + 2} страниц)",
            ),
        )

    # --- страницы -----------------------------------------------------------

    def _write_home(self, output: Path) -> None:
        sections = _display_sections()
        day_task = task_of_the_day()
        if day_task is not None:
            day_task.display_title = day_task.title(LANG)  # type: ignore[attr-defined]
            day_task.section.display_title = day_task.section.title(LANG)  # type: ignore[attr-defined]

        context = _base_context()
        context.update(
            sections=sections[:6],
            total_sections=len(sections),
            day_task=day_task,
            day_task_title=day_task.title(LANG) if day_task else "",
            feature_cards=[
                ("Мгновенная проверка", "Вердикт и diff по тесту за секунды"),
                ("Микротеория", "5 минут чтения и 3 примера перед разделом"),
                ("Разбор ошибок", "Гипотеза причины, а не просто WA"),
            ],
        )
        self._render(output / "index.html", "web/home.html", context)

    def _write_catalog(self, output: Path, tasks: list[Task]) -> None:
        sections = _display_sections()
        context = _base_context()
        context.update(
            page=_page_like(),
            tasks=tasks,
            filters=CatalogFilters(),
            sections=sections,
            total=len(tasks),
            lang=LANG,
            statuses=[
                ("", tr("common.all", LANG)),
                ("not_started", tr("status.not_started", LANG)),
                ("in_progress", tr("status.in_progress", LANG)),
                ("solved", tr("status.solved", LANG)),
                ("review", tr("status.review", LANG)),
            ],
            sorts=[
                ("number", tr("catalog.sort.number", LANG)),
                ("difficulty", tr("catalog.sort.difficulty", LANG)),
                ("status", tr("catalog.sort.status", LANG)),
                ("newest", tr("catalog.sort.newest", LANG)),
            ],
        )
        self._render(output / "catalog.html", "web/catalog.html", context)

    def _write_task(self, output: Path, task: Task) -> None:
        full_task = (
            Task.objects.published()
            .select_related("section", "subtopic")
            .prefetch_related(
                "translations",
                Prefetch("test_cases", queryset=TestCase.objects.order_by("index")),
                Prefetch("hints", queryset=Hint.objects.order_by("level")),
                Prefetch("solutions", queryset=Solution.objects.filter(language="python")),
            )
            .get(pk=task.pk)
        )
        translation_obj = full_task.translation(LANG)
        prev_task, next_task = neighbors(full_task)
        full_task.section.display_title = full_task.section.title(LANG)  # type: ignore[attr-defined]
        for neighbour in (prev_task, next_task):
            if neighbour is not None:
                neighbour.display_title = neighbour.title(LANG)  # type: ignore[attr-defined]

        tests = [
            {
                "index": case.index,
                "stdin": case.stdin,
                "expected_stdout": case.expected_stdout,
                "is_sample": case.is_sample,
            }
            for case in full_task.test_cases.all()
        ]

        context = _base_context()
        context.update(
            task=full_task,
            section=full_task.section,
            translation=translation_obj,
            task_title=full_task.title(LANG),
            sample_tests=full_task.sample_tests,
            hints=_hints_for(full_task),
            reference_solutions=list(full_task.solutions.all()),
            progress=None,
            draft_code="",
            history=[],
            accepted=None,
            prev_task=prev_task,
            next_task=next_task,
            lang=LANG,
            last_submission=None,
            last_rows=[],
            last_diagnosis=[],
            theory=full_task.section.theory(LANG),
            attempts_since_ok=0,
            static_tests=tests,
            static_time_limit_ms=max(full_task.time_limit_ms, 1000),
        )
        self._render(output / f"task-{task.slug}.html", "web/task.html", context)

    # --- служебное ----------------------------------------------------------

    def _render(self, path: Path, template: str, context: dict[str, Any]) -> None:
        html = render_to_string(template, context)
        path.write_text(_rewrite_urls(html), encoding="utf-8")

    def _write_manifest(self, output: Path) -> None:
        path = output / "static" / "manifest.webmanifest"
        if not path.exists():
            return
        data = json.loads(path.read_text(encoding="utf-8"))
        data["start_url"] = "catalog.html"
        data["scope"] = "./"
        for icon in data.get("icons", []):
            if isinstance(icon, dict) and icon.get("src", "").startswith("/"):
                icon["src"] = icon["src"].lstrip("/")
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
