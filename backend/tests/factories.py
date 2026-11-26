"""Фабрики тестовых данных.

Обычные функции вместо factory-boy: тестам нужен предсказуемый минимум
полей, а не полный граф связей.
"""

from __future__ import annotations

from typing import Any

from content.models import (
    Hint,
    Section,
    Solution,
    Subtopic,
    Task,
    TaskTranslation,
    TestCase,
)


def make_section(code: str = "begin", slug: str = "begin", **overrides: Any) -> Section:
    defaults: dict[str, Any] = {
        "code": code,
        "slug": slug,
        "order": 1,
        "title_ru": f"Раздел {code}",
        "title_en": f"Section {code}",
        "theory_ru": "Микротеория: ввод и вывод.",
        "theory_en": "Micro-theory: input and output.",
    }
    defaults.update(overrides)
    return Section.objects.create(**defaults)


def make_subtopic(section: Section, slug: str = "io", **overrides: Any) -> Subtopic:
    defaults: dict[str, Any] = {
        "section": section,
        "slug": slug,
        "order": 1,
        "title_ru": "Ввод-вывод",
        "title_en": "Input/output",
    }
    defaults.update(overrides)
    return Subtopic.objects.create(**defaults)


def make_task(
    section: Section | None = None,
    *,
    number: int = 1,
    slug: str | None = None,
    **overrides: Any,
) -> Task:
    section = section or make_section()
    defaults: dict[str, Any] = {
        "section": section,
        "number": number,
        "slug": slug or f"{section.slug}-{number}",
        "difficulty": 1,
        "tags": ["io"],
        "time_limit_ms": 2000,
        "memory_mb": 256,
    }
    defaults.update(overrides)
    task = Task.objects.create(**defaults)

    TaskTranslation.objects.create(
        task=task,
        language="ru",
        title=f"Задача {number}",
        statement_md="Сложите два целых числа.",
        input_spec="Два целых числа через пробел.",
        output_spec="Их сумма.",
    )
    TaskTranslation.objects.create(
        task=task,
        language="en",
        title=f"Task {number}",
        statement_md="Add two integers.",
        input_spec="Two integers separated by a space.",
        output_spec="Their sum.",
    )
    TestCase.objects.create(
        task=task,
        index=1,
        stdin="2 3\n",
        expected_stdout="5",
        is_sample=True,
    )
    TestCase.objects.create(task=task, index=2, stdin="10 -4\n", expected_stdout="6")
    for level in (1, 2, 3):
        Hint.objects.create(
            task=task,
            level=level,
            language="ru",
            text_md=f"Подсказка уровня {level}",
        )
    Solution.objects.create(
        task=task,
        language="python",
        code="print(sum(map(int, input().split())))",
    )
    return task
