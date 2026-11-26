"""Перенос гостевого прогресса в аккаунт.

Гость — полноценная запись User, поэтому при регистрации нужно аккуратно
перелить не только Progress, но и черновики, активность, серию и достижения.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from django.db import transaction
from django.utils import timezone

if TYPE_CHECKING:
    from accounts.models import User

logger = logging.getLogger("abramyan.accounts")


@transaction.atomic
def merge_guest_into(guest: User, user: User) -> int:
    """Переносит всё содержимое гостя в аккаунт. Возвращает число задач."""
    if guest.pk == user.pk or not guest.is_guest:
        return 0

    from practice.models import (
        Achievement,
        ActivityDay,
        Draft,
        Progress,
        Streak,
        Submission,
    )

    merged = 0
    for guest_progress in Progress.objects.select_for_update().filter(user=guest):
        existing = (
            Progress.objects.select_for_update()
            .filter(
                user=user,
                task=guest_progress.task,
            )
            .first()
        )
        if existing is None:
            guest_progress.user = user
            guest_progress.save(update_fields=["user"])
        else:
            existing.attempts += guest_progress.attempts
            existing.repetitions = max(existing.repetitions, guest_progress.repetitions)
            existing.ease_factor = min(existing.ease_factor, guest_progress.ease_factor)
            existing.interval_days = max(existing.interval_days, guest_progress.interval_days)
            existing.best_verdict = existing.best_verdict or guest_progress.best_verdict
            if guest_progress.status == Progress.Status.SOLVED and (
                existing.status != Progress.Status.SOLVED
            ):
                existing.status = Progress.Status.SOLVED
                existing.solved_at = (
                    existing.solved_at or guest_progress.solved_at or timezone.now()
                )
            existing.last_submitted_at = max(
                filter(None, [existing.last_submitted_at, guest_progress.last_submitted_at]),
                default=None,
            )
            existing.review_due_at = max(
                filter(None, [existing.review_due_at, guest_progress.review_due_at]),
                default=None,
            )
            existing.save()
            guest_progress.delete()
        merged += 1

    for draft in Draft.objects.filter(user=guest):
        Draft.objects.update_or_create(
            user=user,
            task=draft.task,
            defaults={"code": draft.code, "language": draft.language},
        )
        draft.delete()

    for day in ActivityDay.objects.filter(user=guest):
        target, _ = ActivityDay.objects.get_or_create(user=user, date=day.date)
        target.submissions += day.submissions
        target.solved += day.solved
        target.save(update_fields=["submissions", "solved"])
        day.delete()

    guest_streak = Streak.objects.filter(user=guest).first()
    if guest_streak is not None:
        streak, _ = Streak.objects.get_or_create(user=user)
        if guest_streak.last_active_date is not None and (
            streak.last_active_date is None
            or guest_streak.last_active_date > streak.last_active_date
        ):
            streak.last_active_date = guest_streak.last_active_date
        streak.current = max(streak.current, guest_streak.current)
        streak.best = max(streak.best, guest_streak.best)
        streak.save(update_fields=["current", "best", "last_active_date"])
        guest_streak.delete()

    for achievement in Achievement.objects.filter(user=guest):
        Achievement.objects.get_or_create(
            user=user,
            code=achievement.code,
            defaults={
                "title": achievement.title,
                "description": achievement.description,
            },
        )
        achievement.delete()

    Submission.objects.filter(user=guest).update(user=user)
    guest.delete()
    logger.info("guest_progress_merged", extra={"user_id": user.pk, "tasks": merged})
    return merged
