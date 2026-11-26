"""Доменная логика: отправка, проверка, прогресс, серии, достижения."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import TYPE_CHECKING

from content.services import invalidate_catalog_cache
from django.db import transaction
from django.utils import timezone

from practice.models import (
    Achievement,
    ActivityDay,
    Draft,
    Progress,
    Streak,
    Submission,
    SubmissionResult,
    Verdict,
)
from shared.contract import Limits, RunRequest, RunResult, TestIn

if TYPE_CHECKING:
    from accounts.models import User
    from content.models import Task

logger = logging.getLogger("abramyan.practice")

MAX_CODE_BYTES = 64 * 1024


class SubmissionRejected(ValueError):
    """Некорректная отправка (пустой/слишком длинный код)."""


@transaction.atomic
def submit_solution(
    user: User,
    task: Task,
    code: str,
    *,
    language: str = "python",
    client_token: str | None = None,
) -> Submission:
    if not code.strip():
        raise SubmissionRejected("empty_code")
    if len(code.encode("utf-8")) > MAX_CODE_BYTES:
        raise SubmissionRejected("too_long")
    if language != "python":
        raise SubmissionRejected("unsupported_language")

    if client_token:
        existing = Submission.objects.filter(client_token=client_token, user=user).first()
        if existing is not None:
            return existing

    attempts = Submission.objects.filter(user=user, task=task).count()
    return Submission.objects.create(
        user=user,
        task=task,
        language=language,
        source_code=code,
        attempt_number=attempts + 1,
        client_token=client_token or None,
    )


def build_run_request(submission: Submission) -> RunRequest:
    tests = list(submission.task.test_cases.order_by("index"))
    if not tests:
        msg = f"у задачи {submission.task.slug} нет тестов"
        raise ValueError(msg)
    return RunRequest(
        submission_id=submission.pk,
        language=submission.language,
        source_code=submission.source_code,
        limits=Limits(
            time_ms=submission.task.time_limit_ms,
            memory_mb=submission.task.memory_mb,
        ),
        tests=[
            TestIn(index=t.index, stdin=t.stdin, expected_stdout=t.expected_stdout) for t in tests
        ],
    )


def mark_running(submission: Submission) -> None:
    Submission.objects.filter(pk=submission.pk, status=Submission.Status.QUEUED).update(
        status=Submission.Status.RUNNING,
        started_at=timezone.now(),
    )


@transaction.atomic
def apply_result(submission_id: int, result: RunResult) -> Submission:
    submission = Submission.objects.select_for_update().get(pk=submission_id)
    if submission.is_finished:
        logger.info("submission_already_finished", extra={"submission_id": submission_id})
        return submission

    SubmissionResult.objects.filter(submission=submission).delete()
    SubmissionResult.objects.bulk_create(
        [
            SubmissionResult(
                submission=submission,
                test_index=t.index,
                verdict=t.verdict.value,
                time_ms=t.time_ms,
                memory_kb=t.memory_kb,
                stdout=t.stdout,
                stderr=t.stderr,
                message=t.message,
                output_truncated=t.output_truncated,
            )
            for t in result.tests
        ],
    )

    submission.verdict = result.verdict.value
    submission.status = Submission.Status.FINISHED
    submission.finished_at = timezone.now()
    submission.time_ms = result.total_time_ms
    if result.tests:
        submission.memory_kb = max((t.memory_kb for t in result.tests), default=0)
    submission.save(
        update_fields=[
            "verdict",
            "status",
            "finished_at",
            "time_ms",
            "memory_kb",
        ],
    )

    record_attempt(submission, result.verdict.value)
    return submission


@transaction.atomic
def fail_submission(submission_id: int, reason: str) -> Submission:
    submission = Submission.objects.select_for_update().get(pk=submission_id)
    if submission.is_finished:
        return submission
    submission.status = Submission.Status.FAILED
    submission.verdict = Verdict.INTERNAL_ERROR
    submission.finished_at = timezone.now()
    submission.save(update_fields=["status", "verdict", "finished_at"])
    logger.error("submission_failed", extra={"submission_id": submission_id, "reason": reason})
    return submission


def record_attempt(submission: Submission, verdict: str) -> None:
    now = timezone.now()
    progress, _ = Progress.objects.select_for_update().get_or_create(
        user=submission.user,
        task=submission.task,
        defaults={"status": Progress.Status.IN_PROGRESS},
    )
    progress.attempts += 1
    progress.last_submitted_at = now
    if verdict == Verdict.OK:
        progress.best_verdict = Verdict.OK
        if progress.status != Progress.Status.SOLVED:
            progress.status = Progress.Status.SOLVED
            progress.solved_at = now
        progress.repetitions += 1
        progress.review_due_at = now + timedelta(days=max(1, progress.interval_days or 1))
    else:
        if not progress.best_verdict:
            progress.best_verdict = verdict
        if progress.status == Progress.Status.NOT_STARTED:
            progress.status = Progress.Status.IN_PROGRESS
    progress.save()

    _touch_activity(submission.user, solved=verdict == Verdict.OK)
    if verdict == Verdict.OK:
        _check_achievements(submission.user)
    invalidate_catalog_cache()


def _touch_activity(user: User, *, solved: bool) -> None:
    today = timezone.localdate()
    day, _ = ActivityDay.objects.get_or_create(user=user, date=today)
    day.submissions += 1
    if solved:
        day.solved += 1
    day.save(update_fields=["submissions", "solved"])

    streak, _ = Streak.objects.get_or_create(user=user)
    if streak.last_active_date == today:
        return
    if streak.last_active_date == today - timedelta(days=1):
        streak.current += 1
    else:
        streak.current = 1
    streak.last_active_date = today
    streak.best = max(streak.best, streak.current)
    streak.save(update_fields=["current", "best", "last_active_date"])


def _check_achievements(user: User) -> None:
    solved = Progress.objects.filter(user=user, status=Progress.Status.SOLVED).count()
    streak = Streak.objects.filter(user=user).first()
    current = streak.current if streak else 0
    candidates: list[tuple[str, str, str, bool]] = [
        ("first_solve", "Первая решённая задача", "Решите первую задачу", solved >= 1),
        ("ten_solved", "10 задач", "Решите 10 задач", solved >= 10),
        ("fifty_solved", "50 задач", "Решите 50 задач", solved >= 50),
        ("streak_3", "3 дня подряд", "Занимайтесь 3 дня подряд", current >= 3),
        ("streak_7", "Неделя практики", "Занимайтесь 7 дней подряд", current >= 7),
    ]
    for code, title, description, unlocked in candidates:
        if unlocked:
            Achievement.objects.get_or_create(
                user=user,
                code=code,
                defaults={"title": title, "description": description},
            )


# --- Черновики --------------------------------------------------------------


def save_draft(user: User, task: Task, code: str) -> Draft:
    draft, _ = Draft.objects.update_or_create(
        user=user,
        task=task,
        defaults={"code": code},
    )
    return draft


def get_draft_code(user: User, task: Task) -> str:
    draft = Draft.objects.filter(user=user, task=task).first()
    return draft.code if draft else ""


# --- Разбор ошибок ----------------------------------------------------------


def diagnose(verdict: str, stderr: str = "", stdout: str = "") -> list[str]:
    """Гипотезы о причине падения — ключи i18n (diagnosis.*)."""
    codes: list[str] = []
    stderr = (stderr or "").lower()
    stdout = stdout or ""

    if verdict == "CE":
        return ["syntax"]
    if verdict == "TLE":
        return ["time"]
    if verdict == "MLE":
        return ["memory"]
    if verdict == "RE":
        if "indexerror" in stderr:
            codes.append("runtime_index")
        if "zerodivisionerror" in stderr:
            codes.append("runtime_zero")
        if "nameerror" in stderr:
            codes.append("runtime_name")
        if "syntaxerror" in stderr or "indentationerror" in stderr:
            codes.append("syntax")
        return codes or ["format"]
    if verdict == "WA":
        if not stdout.strip():
            codes.append("format")
        else:
            got_tokens = stdout.split()
            if abs(len(got_tokens) - 1) <= 1:
                codes.append("off_by_one")
            codes.append("format")
        return list(dict.fromkeys(codes))
    return codes


def diagnose_result(result: RunResult) -> list[str]:
    failure = result.first_failure
    if failure is None:
        return []
    return diagnose(failure.verdict.value, failure.stderr, failure.stdout)


# --- Агрегаты для дашборда --------------------------------------------------


def progress_summary(user: User) -> dict[str, object]:
    from content.models import Task

    total = Task.objects.published().count()
    solved = Progress.objects.filter(user=user, status=Progress.Status.SOLVED).count()
    in_progress = Progress.objects.filter(
        user=user,
        status=Progress.Status.IN_PROGRESS,
    ).count()
    streak = Streak.objects.filter(user=user).first()
    today = timezone.localdate()
    today_activity = ActivityDay.objects.filter(user=user, date=today).first()
    solved_today = today_activity.solved if today_activity else 0

    return {
        "total": total,
        "solved": solved,
        "in_progress": in_progress,
        "percent": round(solved * 100 / total) if total else 0,
        "streak_current": streak.current if streak else 0,
        "streak_best": streak.best if streak else 0,
        "solved_today": solved_today,
        "goal": user.daily_goal,
        "goal_done": solved_today >= user.daily_goal,
    }


def activity_calendar(user: User, days: int = 98) -> list[dict[str, object]]:
    """Последние N дней для heatmap (7 колонок)."""
    end = timezone.localdate()
    start = end - timedelta(days=days - 1)
    rows = {
        row.date: row
        for row in ActivityDay.objects.filter(user=user, date__gte=start, date__lte=end)
    }
    result: list[dict[str, object]] = []
    cursor = start
    while cursor <= end:
        row = rows.get(cursor)
        result.append(
            {
                "date": cursor,
                "submissions": row.submissions if row else 0,
                "solved": row.solved if row else 0,
                "level": _heat_level(row.solved if row else 0),
            },
        )
        cursor += timedelta(days=1)
    return result


def _heat_level(solved: int) -> int:
    if solved <= 0:
        return 0
    if solved == 1:
        return 1
    if solved <= 3:
        return 2
    if solved <= 5:
        return 3
    return 4


def recent_submissions(user: User, limit: int = 8) -> list[Submission]:
    return list(
        Submission.objects.filter(user=user)
        .select_related("task", "task__section")
        .order_by("-created_at")[:limit],
    )


def next_recommendation(user: User) -> Task | None:
    """Простейшая рекомендация: первая нерешённая задача по порядку."""
    from content.models import Task

    solved_ids = Progress.objects.filter(
        user=user,
        status=Progress.Status.SOLVED,
    ).values_list("task_id", flat=True)
    return (
        Task.objects.published()
        .exclude(pk__in=solved_ids)
        .order_by("section__order", "number")
        .first()
    )
