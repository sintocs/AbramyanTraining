"""Импорт/экспорт задач: идемпотентность, атомарность, валидация."""

from __future__ import annotations

from typing import Any

import pytest
from content import importer
from content.models import (
    Hint,
    Section,
    Solution,
    Task,
    TaskTranslation,
)
from content.models import TestCase as ContentCase

pytestmark = pytest.mark.django_db


def _payload(number: int = 1, **task_overrides: Any) -> dict[str, Any]:
    task: dict[str, Any] = {
        "number": number,
        "slug": f"begin-{number}",
        "difficulty": 2,
        "tags": ["io"],
        "translations": {
            "ru": {
                "title": "Сумма двух чисел",
                "statement_md": "Сложите два числа.",
                "input_spec": "Два целых числа.",
                "output_spec": "Сумма.",
            },
            "en": {"title": "Sum of two", "statement_md": "Add two numbers."},
        },
        "tests": [
            {"index": 1, "stdin": "1 2\n", "expected_stdout": "3", "is_sample": True},
            {"index": 2, "stdin": "5 5\n", "expected_stdout": "10"},
        ],
        "hints": [{"level": 1, "language": "ru", "text_md": "Сложите числа"}],
        "solutions": [{"language": "python", "code": "print(1)", "is_reference": True}],
    }
    task.update(task_overrides)
    return {
        "version": 1,
        "section": {
            "code": "begin",
            "slug": "begin",
            "order": 1,
            "title_ru": "Begin",
            "title_en": "Begin",
            "theory_ru": "Теория",
        },
        "tasks": [task],
    }


def test_import_creates_full_graph() -> None:
    report = importer.import_payload(_payload())

    assert report.created == 1
    assert report.errors == []

    task = Task.objects.get(slug="begin-1")
    assert task.number == 1
    assert task.difficulty == 2
    assert task.translations.count() == 2
    assert task.test_cases.count() == 2
    assert task.hints.count() == 1
    assert task.solutions.count() == 1
    assert task.title("ru") == "Сумма двух чисел"
    assert task.title("en") == "Sum of two"


def test_import_is_idempotent() -> None:
    first = importer.import_payload(_payload())
    second = importer.import_payload(_payload())

    assert (first.created, first.updated) == (1, 0)
    assert (second.created, second.updated) == (0, 1)
    assert Task.objects.count() == 1
    assert TaskTranslation.objects.count() == 2
    assert ContentCase.objects.count() == 2
    assert Hint.objects.count() == 1
    assert Solution.objects.count() == 1


def test_import_updates_existing_task_in_place() -> None:
    importer.import_payload(_payload())
    importer.import_payload(_payload(difficulty=4, tests=[{"index": 1, "expected_stdout": "0"}]))

    task = Task.objects.get(slug="begin-1")
    assert task.difficulty == 4
    assert list(task.test_cases.values_list("index", flat=True)) == [1]


def test_invalid_hint_does_not_create_partial_task() -> None:
    """Регрессия: раньше задача записывалась до валидации подсказок."""
    payload = _payload(hints=[{"level": 9, "language": "ru", "text_md": "битая"}])

    report = importer.import_payload(payload)

    assert report.skipped == 1
    assert report.errors and "level" in report.errors[0]
    assert Task.objects.count() == 0
    assert ContentCase.objects.count() == 0


def test_invalid_test_does_not_create_task() -> None:
    payload = _payload(tests=[{"index": 1, "expected_stdout": 42}])

    report = importer.import_payload(payload)

    assert report.skipped == 1
    assert Task.objects.count() == 0


def test_dry_run_rolls_back_everything() -> None:
    report = importer.import_payload(_payload(), dry_run=True)

    assert report.created == 1
    assert Section.objects.count() == 0
    assert Task.objects.count() == 0


def test_unsupported_version_rejected() -> None:
    with pytest.raises(importer.ContentImportError):
        importer.import_payload({"version": 2, "section": {}, "tasks": []})


def test_export_roundtrip() -> None:
    importer.import_payload(_payload())
    section = Section.objects.get(code="begin")
    exported = importer.export_section(section)

    assert exported["version"] == 1
    assert exported["section"]["slug"] == "begin"
    assert len(exported["tasks"]) == 1

    Task.objects.all().delete()
    section.delete()
    assert Task.objects.count() == 0
    report = importer.import_payload(exported)
    assert report.created == 1
    task = Task.objects.get(slug="begin-1")
    assert task.test_cases.count() == 2
    assert task.hints.count() == 1
