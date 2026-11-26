"""Импорт/экспорт задач в JSON.

Формат (version 1):

{
  "version": 1,
  "section": {"code": "Begin", "slug": "begin", "order": 1,
              "title_ru": "...", "title_en": "...",
              "theory_ru": "...", "theory_en": "..."},
  "tasks": [{
      "number": 1,
      "slug": "begin-1",             // опционально, иначе генерируется
      "difficulty": 1,                // 1..5
      "tags": ["io"],
      "time_limit_ms": 2000,
      "memory_mb": 256,
      "source": "...",
      "attribution": "...",
      "translations": {
          "ru": {"title": "...", "statement_md": "...", "input_spec": "...",
                 "output_spec": "...", "constraints": "...", "notes": "..."},
          "en": {...}
      },
      "tests": [{"index": 1, "stdin": "3 4\\n", "expected_stdout": "12 14",
                 "is_sample": true}],
      "hints": [{"level": 1, "language": "ru", "text_md": "..."}],
      "solutions": [{"language": "python", "code": "...", "is_reference": true}]
  }]
}

Импорт идемпотентен по (section, number): повторный запуск обновляет задачу,
а не дублирует её. Ошибки валидации возвращаются списком с путём к полю.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from django.db import transaction

from content.models import (
    Hint,
    Section,
    Solution,
    Task,
    TaskTranslation,
    TestCase,
    unique_slug,
)


class ContentImportError(ValueError):
    """Ошибка формата импорта."""


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "created": self.created,
            "updated": self.updated,
            "skipped": self.skipped,
            "errors": self.errors,
        }


def _require(mapping: dict[str, Any], key: str, where: str) -> Any:
    if key not in mapping or mapping[key] in (None, ""):
        raise ContentImportError(f"{where}: отсутствует обязательное поле '{key}'")
    return mapping[key]


def _int(value: Any, default: int, where: str) -> int:
    """Приводит значение к int, но ошибку отдаёт как ContentImportError, а не 500."""
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ContentImportError(f"{where}: ожидалось целое число") from exc


def _validate_test(raw: dict[str, Any], where: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ContentImportError(f"{where}: тест должен быть объектом")
    index = raw.get("index")
    if not isinstance(index, int) or index < 1:
        raise ContentImportError(f"{where}: 'index' должен быть целым >= 1")
    expected = raw.get("expected_stdout")
    if not isinstance(expected, str):
        raise ContentImportError(f"{where}: 'expected_stdout' должен быть строкой")
    return {
        "index": index,
        "stdin": str(raw.get("stdin", "")),
        "expected_stdout": expected,
        "is_sample": bool(raw.get("is_sample", False)),
        "weight": _int(raw.get("weight"), 1, f"{where}.weight"),
    }


def _validate_hints(raw_hints: Any, where: str) -> list[dict[str, Any]]:
    """Проверяет подсказки ДО записи: иначе битая подсказка оставит задачу
    частично обновлённой, хотя импорт посчитает её пропущенной."""
    if raw_hints is None:
        return []
    if not isinstance(raw_hints, list):
        raise ContentImportError(f"{where}: 'hints' должен быть массивом")
    hints: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    for i, hint in enumerate(raw_hints, 1):
        spot = f"{where}.hints[{i}]"
        if not isinstance(hint, dict):
            raise ContentImportError(f"{spot}: подсказка должна быть объектом")
        level = hint.get("level")
        if not isinstance(level, int) or level not in (1, 2, 3):
            raise ContentImportError(f"{spot}: 'level' должен быть 1..3")
        language = str(hint.get("language", "ru"))
        if (level, language) in seen:
            raise ContentImportError(f"{spot}: повтор уровня {level} для языка {language}")
        seen.add((level, language))
        hints.append(
            {
                "level": level,
                "language": language,
                "text_md": str(_require(hint, "text_md", spot)),
            },
        )
    return hints


def _validate_solutions(raw_solutions: Any, where: str) -> list[dict[str, Any]]:
    if raw_solutions is None:
        return []
    if not isinstance(raw_solutions, list):
        raise ContentImportError(f"{where}: 'solutions' должен быть массивом")
    solutions: list[dict[str, Any]] = []
    for i, sol in enumerate(raw_solutions, 1):
        spot = f"{where}.solutions[{i}]"
        if not isinstance(sol, dict):
            raise ContentImportError(f"{spot}: решение должно быть объектом")
        solutions.append(
            {
                "language": str(sol.get("language", "python")),
                "code": str(_require(sol, "code", spot)),
                "explanation_md": str(sol.get("explanation_md", "")),
                "is_reference": bool(sol.get("is_reference", True)),
            },
        )
    return solutions


def import_payload(payload: dict[str, Any], *, dry_run: bool = False) -> ImportReport:
    if not isinstance(payload, dict):
        raise ContentImportError("Корневой элемент должен быть объектом")
    if payload.get("version") != 1:
        raise ContentImportError("Поддерживается только version = 1")

    section_raw = _require(payload, "section", "root")
    if not isinstance(section_raw, dict):
        raise ContentImportError("root.section должен быть объектом")

    code = str(_require(section_raw, "code", "section"))
    slug = str(_require(section_raw, "slug", "section"))
    title_ru = str(_require(section_raw, "title_ru", "section"))
    tasks_raw = payload.get("tasks", [])
    if not isinstance(tasks_raw, list):
        raise ContentImportError("root.tasks должен быть массивом")

    report = ImportReport()
    with transaction.atomic():
        section, _ = Section.objects.update_or_create(
            code=code,
            defaults={
                "slug": slug,
                "title_ru": title_ru,
                "title_en": str(section_raw.get("title_en", "")),
                "theory_ru": str(section_raw.get("theory_ru", "")),
                "theory_en": str(section_raw.get("theory_en", "")),
                "order": int(section_raw.get("order", 0)),
                "is_active": bool(section_raw.get("is_active", True)),
            },
        )

        for position, raw in enumerate(tasks_raw, start=1):
            where = f"tasks[{position}]"
            try:
                created = _import_task(section, raw, where)
                if created:
                    report.created += 1
                else:
                    report.updated += 1
            except ContentImportError as exc:
                report.errors.append(str(exc))
                report.skipped += 1

        if dry_run:
            transaction.set_rollback(True)

    return report


def _import_task(section: Section, raw: dict[str, Any], where: str) -> bool:
    if not isinstance(raw, dict):
        raise ContentImportError(f"{where}: задача должна быть объектом")

    number = raw.get("number")
    if not isinstance(number, int) or number < 1:
        raise ContentImportError(f"{where}: 'number' должен быть целым >= 1")

    difficulty = raw.get("difficulty", 1)
    if not isinstance(difficulty, int) or not 1 <= difficulty <= 5:
        raise ContentImportError(f"{where}: 'difficulty' должен быть 1..5")

    translations = _require(raw, "translations", where)
    if not isinstance(translations, dict) or not translations:
        raise ContentImportError(f"{where}: 'translations' должен быть непустым объектом")
    for lang, body in translations.items():
        if not isinstance(body, dict):
            raise ContentImportError(f"{where}.translations.{lang}: должен быть объектом")
        _require(body, "title", f"{where}.translations.{lang}")
        _require(body, "statement_md", f"{where}.translations.{lang}")

    tests_raw = raw.get("tests", [])
    if not isinstance(tests_raw, list) or not tests_raw:
        raise ContentImportError(f"{where}: нужен хотя бы один тест")
    tests = [_validate_test(t, f"{where}.tests[{i}]") for i, t in enumerate(tests_raw, 1)]
    indexes = [t["index"] for t in tests]
    if len(indexes) != len(set(indexes)):
        raise ContentImportError(f"{where}: индексы тестов должны быть уникальны")

    # Всё, что может упасть, проверяем до первой записи в БД.
    hints = _validate_hints(raw.get("hints"), where)
    solutions = _validate_solutions(raw.get("solutions"), where)

    requested_slug = str(raw.get("slug") or f"{section.slug}-{number}")
    existing = Task.objects.filter(section=section, number=number).first()
    slug = existing.slug if existing is not None else unique_slug(Task, requested_slug)

    task, created = Task.objects.update_or_create(
        section=section,
        number=number,
        defaults={
            "slug": slug,
            "difficulty": difficulty,
            "tags": [str(t) for t in raw.get("tags", [])],
            "time_limit_ms": _int(raw.get("time_limit_ms"), 2000, f"{where}.time_limit_ms"),
            "memory_mb": _int(raw.get("memory_mb"), 256, f"{where}.memory_mb"),
            "is_published": bool(raw.get("is_published", True)),
            "source": str(raw.get("source", "")),
            "attribution": str(raw.get("attribution", "")),
            "order": _int(raw.get("order"), number, f"{where}.order"),
        },
    )

    for lang, body in translations.items():
        TaskTranslation.objects.update_or_create(
            task=task,
            language=lang,
            defaults={
                "title": str(body["title"])[:200],
                "statement_md": str(body["statement_md"]),
                "input_spec": str(body.get("input_spec", "")),
                "output_spec": str(body.get("output_spec", "")),
                "constraints": str(body.get("constraints", "")),
                "notes": str(body.get("notes", "")),
            },
        )

    TestCase.objects.filter(task=task).delete()
    TestCase.objects.bulk_create([TestCase(task=task, **t) for t in tests])

    Hint.objects.filter(task=task).delete()
    Hint.objects.bulk_create([Hint(task=task, **hint) for hint in hints])

    Solution.objects.filter(task=task, is_reference=True).delete()
    Solution.objects.bulk_create([Solution(task=task, **sol) for sol in solutions])

    return created


def load_json_file(path: str) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ContentImportError(f"Некорректный JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ContentImportError("Корневой элемент JSON должен быть объектом")
    return data


def export_section(section: Section) -> dict[str, Any]:
    tasks = []
    for task in section.tasks.prefetch_related(
        "translations",
        "test_cases",
        "hints",
        "solutions",
    ):
        tasks.append(
            {
                "number": task.number,
                "slug": task.slug,
                "difficulty": task.difficulty,
                "tags": task.tags,
                "time_limit_ms": task.time_limit_ms,
                "memory_mb": task.memory_mb,
                "is_published": task.is_published,
                "source": task.source,
                "attribution": task.attribution,
                "order": task.order,
                "translations": {
                    t.language: {
                        "title": t.title,
                        "statement_md": t.statement_md,
                        "input_spec": t.input_spec,
                        "output_spec": t.output_spec,
                        "constraints": t.constraints,
                        "notes": t.notes,
                    }
                    for t in task.translations.all()
                },
                "tests": [
                    {
                        "index": tc.index,
                        "stdin": tc.stdin,
                        "expected_stdout": tc.expected_stdout,
                        "is_sample": tc.is_sample,
                        "weight": tc.weight,
                    }
                    for tc in task.test_cases.all()
                ],
                "hints": [
                    {"level": h.level, "language": h.language, "text_md": h.text_md}
                    for h in task.hints.all()
                ],
                "solutions": [
                    {
                        "language": s.language,
                        "code": s.code,
                        "explanation_md": s.explanation_md,
                        "is_reference": s.is_reference,
                    }
                    for s in task.solutions.all()
                ],
            },
        )
    return {
        "version": 1,
        "section": {
            "code": section.code,
            "slug": section.slug,
            "order": section.order,
            "title_ru": section.title_ru,
            "title_en": section.title_en,
            "theory_ru": section.theory_ru,
            "theory_en": section.theory_en,
            "is_active": section.is_active,
        },
        "tasks": tasks,
    }
