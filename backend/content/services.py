"""Запросы каталога и агрегация прогресса (без дублирования в views/API)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from django.core.cache import cache
from django.db.models import Count, OuterRef, Q, QuerySet, Subquery
from django.utils import timezone

from content.models import Section, Task, TaskQuerySet

if TYPE_CHECKING:
    from accounts.models import User

SORT_OPTIONS = {
    "number": ("section__order", "number"),
    "difficulty": ("difficulty", "section__order", "number"),
    "status": ("user_status", "section__order", "number"),
    "newest": ("-created_at",),
}


@dataclass(frozen=True)
class CatalogFilters:
    section: str = ""
    subtopic: str = ""
    difficulty: int | None = None
    status: str = ""
    search: str = ""
    sort: str = "number"

    @classmethod
    def from_query(cls, params: dict[str, str]) -> CatalogFilters:
        raw_diff = params.get("difficulty", "").strip()
        difficulty = int(raw_diff) if raw_diff.isdigit() and 1 <= int(raw_diff) <= 5 else None
        sort = params.get("sort", "number")
        if sort not in SORT_OPTIONS:
            sort = "number"
        return cls(
            section=params.get("section", "").strip(),
            subtopic=params.get("subtopic", "").strip(),
            difficulty=difficulty,
            status=params.get("status", "").strip(),
            search=params.get("q", "").strip(),
            sort=sort,
        )


def annotate_user_progress(qs: QuerySet[Task], user: User) -> QuerySet[Task]:
    """Добавляет user_status / user_attempts / user_solved_at одним подзапросом."""
    from practice.models import Progress

    progress = Progress.objects.filter(user=user, task=OuterRef("pk"))
    return qs.annotate(
        user_status=Subquery(progress.values("status")[:1]),
        user_attempts=Subquery(progress.values("attempts")[:1]),
        user_solved_at=Subquery(progress.values("solved_at")[:1]),
    )


def catalog_queryset(user: User | None, filters: CatalogFilters) -> QuerySet[Task]:
    qs = Task.objects.for_catalog()
    if filters.section:
        qs = qs.filter(section__slug=filters.section)
    if filters.subtopic:
        qs = qs.filter(subtopic__slug=filters.subtopic)
    if filters.difficulty:
        qs = qs.filter(difficulty=filters.difficulty)
    if filters.search:
        qs = qs.search(filters.search)

    if user is not None and user.is_authenticated:
        qs = cast("TaskQuerySet", annotate_user_progress(qs, user))
        # Фильтры по статусу возможны только при наличии аннотации прогресса.
        if filters.status == "solved":
            qs = qs.filter(Q(user_status="solved"))
        elif filters.status == "in_progress":
            qs = qs.filter(Q(user_status="in_progress"))
        elif filters.status == "review":
            qs = qs.filter(Q(user_status="review"))
        elif filters.status == "not_started":
            qs = qs.filter(Q(user_status__isnull=True) | Q(user_status="not_started"))

    return qs.order_by(*SORT_OPTIONS[filters.sort], "id")


def sections_with_stats(user: User | None = None) -> list[dict[str, Any]]:
    """Разделы + агрегаты прогресса. Кэш на 5 минут, ключ включает пользователя."""
    key = f"catalog:sections:{user.pk if user and user.is_authenticated else 'anon'}"
    cached = cache.get(key)
    if cached is not None:
        return cast("list[dict[str, Any]]", cached)

    sections = list(
        Section.objects.filter(is_active=True)
        .annotate(
            total=Count("tasks", filter=Q(tasks__is_published=True), distinct=True),
        )
        .order_by("order", "id"),
    )
    solved_map: dict[int, int] = {}
    in_progress_map: dict[int, int] = {}
    if user is not None and user.is_authenticated:
        from practice.models import Progress

        rows = (
            Progress.objects.filter(user=user, task__is_published=True)
            .values("task__section_id", "status")
            .annotate(n=Count("id"))
        )
        for row in rows:
            section_id = row["task__section_id"]
            if row["status"] == Progress.Status.SOLVED:
                solved_map[section_id] = solved_map.get(section_id, 0) + row["n"]
            elif row["status"] == Progress.Status.IN_PROGRESS:
                in_progress_map[section_id] = in_progress_map.get(section_id, 0) + row["n"]

    result = [
        {
            "section": s,
            "total": s.total,
            "solved": solved_map.get(s.pk, 0),
            "in_progress": in_progress_map.get(s.pk, 0),
        }
        for s in sections
    ]
    cache.set(key, result, 60 * 5)
    return result


def invalidate_catalog_cache() -> None:
    pattern = "catalog:sections:*"
    if hasattr(cache, "delete_pattern"):
        cache.delete_pattern(pattern)
    else:  # LocMem и Dummy не умеют маски — сбрасываем целиком
        cache.clear()


def neighbors(task: Task) -> tuple[Task | None, Task | None]:
    """Предыдущая/следующая задача в пределах раздела."""
    base = Task.objects.filter(section=task.section, is_published=True)
    prev_task = base.filter(Q(number__lt=task.number)).order_by("-number").first()
    next_task = base.filter(number__gt=task.number).order_by("number").first()
    return prev_task, next_task


def task_of_the_day(user: User | None = None) -> Task | None:
    """Детерминированная «задача дня»: сдвиг по дате, без искусственных блокировок."""
    day = timezone.localdate()
    count = Task.objects.published().count()
    if count == 0:
        return None
    offset = day.toordinal() % count
    return Task.objects.for_catalog().order_by("id")[offset]
