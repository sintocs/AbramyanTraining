"""Каталог: фильтры, поиск, агрегаты, соседи."""

from __future__ import annotations

import pytest
from accounts.models import User
from content.models import Task
from content.services import (
    CatalogFilters,
    catalog_queryset,
    neighbors,
    sections_with_stats,
    task_of_the_day,
)
from practice.models import Progress

from tests.factories import make_section, make_task

pytestmark = pytest.mark.django_db


def test_catalog_hides_unpublished_and_inactive() -> None:
    active = make_section(code="begin", slug="begin")
    make_task(active, number=1)
    make_task(active, number=2, is_published=False)
    hidden_section = make_section(code="hidden", slug="hidden", is_active=False)
    make_task(hidden_section, number=1)

    qs = catalog_queryset(None, CatalogFilters())

    assert [t.slug for t in qs] == ["begin-1"]


def test_filter_by_section_subtopic_and_difficulty() -> None:
    begin = make_section(code="begin", slug="begin", order=1)
    other = make_section(code="integer", slug="integer", order=2)
    easy = make_task(begin, number=1, difficulty=1)
    hard = make_task(begin, number=2, difficulty=5)
    make_task(other, number=1, difficulty=1)

    by_section = catalog_queryset(None, CatalogFilters(section="begin"))
    by_difficulty = catalog_queryset(None, CatalogFilters(difficulty=5))
    by_both = catalog_queryset(None, CatalogFilters(section="begin", difficulty=1))

    assert set(by_section.values_list("pk", flat=True)) == {easy.pk, hard.pk}
    assert list(by_difficulty) == [hard]
    assert list(by_both) == [easy]


def test_search_by_number_title_and_tag() -> None:
    section = make_section()
    first = make_task(section, number=1)
    second = make_task(section, number=7)

    assert list(catalog_queryset(None, CatalogFilters(search="7"))) == [second]
    assert list(catalog_queryset(None, CatalogFilters(search="Задача 1"))) == [first]
    assert set(catalog_queryset(None, CatalogFilters(search="io"))) == {first, second}


def test_status_filters_need_authenticated_user(user: User) -> None:
    section = make_section()
    solved = make_task(section, number=1)
    started = make_task(section, number=2)
    make_task(section, number=3)
    Progress.objects.create(user=user, task=solved, status=Progress.Status.SOLVED)
    Progress.objects.create(user=user, task=started, status=Progress.Status.IN_PROGRESS)

    assert list(catalog_queryset(user, CatalogFilters(status="solved"))) == [solved]
    assert list(catalog_queryset(user, CatalogFilters(status="in_progress"))) == [started]
    assert len(catalog_queryset(user, CatalogFilters(status="not_started"))) == 1
    # Аноним не имеет прогресса: фильтр по статусу игнорируется.
    assert len(catalog_queryset(None, CatalogFilters(status="solved"))) == 3


def test_sections_with_stats_counts_progress(user: User) -> None:
    begin = make_section(code="begin", slug="begin", order=1)
    integer = make_section(code="integer", slug="integer", order=2)
    solved = make_task(begin, number=1)
    make_task(begin, number=2)
    make_task(integer, number=1)
    Progress.objects.create(user=user, task=solved, status=Progress.Status.SOLVED)

    stats = sections_with_stats(user)

    assert [item["section"].code for item in stats] == ["begin", "integer"]
    assert stats[0]["total"] == 2
    assert stats[0]["solved"] == 1
    assert stats[1]["total"] == 1
    assert stats[1]["solved"] == 0


def test_neighbors_within_section() -> None:
    section = make_section()
    first = make_task(section, number=1)
    second = make_task(section, number=2)
    third = make_task(section, number=3)

    assert neighbors(second) == (first, third)
    assert neighbors(first)[0] is None
    assert neighbors(third)[1] is None


def test_catalog_filters_from_query_ignores_garbage() -> None:
    filters = CatalogFilters.from_query({"difficulty": "9", "sort": "hack", "q": "  "})

    assert filters.difficulty is None
    assert filters.sort == "number"
    assert filters.search == ""


def test_task_of_the_day_is_published() -> None:
    section = make_section()
    published = make_task(section, number=1)
    make_task(section, number=2, is_published=False)

    assert task_of_the_day() == published


def test_sort_by_difficulty() -> None:
    section = make_section()
    hard = make_task(section, number=1, difficulty=5)
    easy = make_task(section, number=2, difficulty=1)

    assert list(catalog_queryset(None, CatalogFilters(sort="difficulty"))) == [easy, hard]


def test_unpublished_tasks_are_not_counted_for_day() -> None:
    make_task(make_section(), number=1, is_published=False)

    assert Task.objects.published().count() == 0
    assert task_of_the_day() is None
