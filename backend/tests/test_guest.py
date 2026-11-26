"""Гостевой режим и перенос прогресса в аккаунт."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest
from accounts.models import User
from accounts.services import merge_guest_into
from practice import services
from practice.models import (
    Achievement,
    ActivityDay,
    Draft,
    Progress,
    Streak,
    Submission,
)

from tests.factories import make_task

pytestmark = pytest.mark.django_db


def test_merge_moves_progress_and_drafts(db: Any) -> None:
    task = make_task()
    guest = User.objects.create_guest()
    user = User.objects.create_user(email="real@example.com", password="pass12345")
    Progress.objects.create(user=guest, task=task, attempts=2, best_verdict="WA")
    Draft.objects.create(user=guest, task=task, code="print(1)")

    merged = merge_guest_into(guest, user)

    assert merged == 1
    assert Progress.objects.filter(user=user, task=task, attempts=2).exists()
    assert Draft.objects.filter(user=user, task=task, code="print(1)").exists()
    assert not User.objects.filter(pk=guest.pk).exists()


def test_merge_combines_duplicate_progress(db: Any) -> None:
    task = make_task()
    guest = User.objects.create_guest()
    user = User.objects.create_user(email="real@example.com", password="pass12345")
    Progress.objects.create(user=guest, task=task, attempts=3, status=Progress.Status.SOLVED)
    Progress.objects.create(user=user, task=task, attempts=1, status=Progress.Status.IN_PROGRESS)

    merge_guest_into(guest, user)

    progress = Progress.objects.get(user=user, task=task)
    assert progress.attempts == 4
    assert progress.status == Progress.Status.SOLVED
    assert progress.solved_at is not None


def test_merge_moves_activity_streak_achievements_and_submissions(db: Any) -> None:
    task = make_task()
    guest = User.objects.create_guest()
    user = User.objects.create_user(email="real@example.com", password="pass12345")
    today = date.today()
    ActivityDay.objects.create(user=guest, date=today, submissions=2, solved=1)
    ActivityDay.objects.create(user=user, date=today, submissions=1, solved=0)
    Streak.objects.create(user=guest, current=3, best=5, last_active_date=today)
    Achievement.objects.create(user=guest, code="first_solve", title="Первая задача")
    Submission.objects.create(user=guest, task=task, source_code="print(1)")

    merge_guest_into(guest, user)

    day = ActivityDay.objects.get(user=user, date=today)
    assert (day.submissions, day.solved) == (3, 1)
    streak = Streak.objects.get(user=user)
    assert (streak.current, streak.best) == (3, 5)
    assert Achievement.objects.filter(user=user, code="first_solve").exists()
    assert Submission.objects.filter(user=user).count() == 1


def test_merge_keeps_longest_streak(db: Any) -> None:
    guest = User.objects.create_guest()
    user = User.objects.create_user(email="real@example.com", password="pass12345")
    yesterday = date.today() - timedelta(days=1)
    Streak.objects.create(user=guest, current=2, best=2, last_active_date=yesterday)
    Streak.objects.create(
        user=user,
        current=5,
        best=9,
        last_active_date=date.today(),
    )

    merge_guest_into(guest, user)

    streak = Streak.objects.get(user=user)
    assert (streak.current, streak.best) == (5, 9)
    assert streak.last_active_date == date.today()


def test_merge_is_noop_for_non_guest_or_same_user(db: Any) -> None:
    user = User.objects.create_user(email="real@example.com", password="pass12345")

    assert merge_guest_into(user, user) == 0
    assert merge_guest_into(user, user) == 0


def test_guest_can_submit_and_gets_progress(db: Any) -> None:
    task = make_task()
    guest = User.objects.create_guest()

    submission = services.submit_solution(guest, task, "print(5)")

    assert submission.user_id == guest.pk
    assert guest.short_name == "Гость"
    assert guest.is_real_user is False
