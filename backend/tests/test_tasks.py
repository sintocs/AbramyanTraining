"""Celery-задача проверки: ранние выходы, повтор при недоступном раннере."""

from __future__ import annotations

from typing import Any

import pytest
from accounts.models import User
from content.models import Task
from practice import services, tasks
from practice.models import Submission
from practice.runner_client import RunnerUnavailableError

from shared.contract import RunResult
from shared.contract import Verdict as ContractVerdict


@pytest.fixture
def submission(db: Any, user: User, task: Task) -> Submission:
    return services.submit_solution(user, task, "print(5)")


def test_missing_submission_returns_missing(db: Any) -> None:
    assert tasks.judge_submission(999_999) == "missing"


def test_finished_submission_is_not_rejudged(
    submission: Submission,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    Submission.objects.filter(pk=submission.pk).update(
        status=Submission.Status.FINISHED,
        verdict="OK",
    )
    monkeypatch.setattr(
        tasks,
        "run_in_runner",
        lambda *_: pytest.fail("раннер не должен вызываться"),
    )

    assert tasks.judge_submission(submission.pk) == "OK"


def test_judge_applies_runner_result(
    submission: Submission,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_runner(request: Any) -> RunResult:
        return RunResult(
            submission_id=request.submission_id,
            verdict=ContractVerdict.OK,
            total_time_ms=2,
        )

    monkeypatch.setattr(tasks, "run_in_runner", fake_runner)

    assert tasks.judge_submission(submission.pk) == "OK"
    submission.refresh_from_db()
    assert submission.status == Submission.Status.FINISHED


def test_runner_down_retries(
    submission: Submission,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def down(_request: Any) -> RunResult:
        raise RunnerUnavailableError("connection refused")

    monkeypatch.setattr(tasks, "run_in_runner", down)

    # Вызванная напрямую задача пробрасывает исходное исключение
    # (в воркере Celery превращает его в Retry).
    with pytest.raises(RunnerUnavailableError):
        tasks.judge_submission(submission.pk)


def test_unexpected_error_fails_submission(
    submission: Submission,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(_submission: Submission) -> Any:
        raise ValueError("boom")

    monkeypatch.setattr(services, "build_run_request", boom)

    assert tasks.judge_submission(submission.pk) == "failed"
    submission.refresh_from_db()
    assert submission.status == Submission.Status.FAILED
    assert submission.verdict == "IE"


def test_enqueue_runs_inline_in_sync_mode(
    monkeypatch: pytest.MonkeyPatch,
    settings: Any,
) -> None:
    settings.RUNNER_MODE = "sync"
    seen: list[int] = []
    monkeypatch.setattr(tasks, "judge_submission", seen.append)

    tasks.enqueue_submission(42)

    assert seen == [42]


def test_enqueue_uses_broker_in_async_mode(
    monkeypatch: pytest.MonkeyPatch,
    settings: Any,
) -> None:
    settings.RUNNER_MODE = "async"
    seen: list[int] = []

    class _Queued:
        @staticmethod
        def delay(submission_id: int) -> None:
            seen.append(submission_id)

    monkeypatch.setattr(tasks, "judge_submission", _Queued)

    tasks.enqueue_submission(7)

    assert seen == [7]
