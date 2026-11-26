"""Доменные сервисы: отправка, вердикты, прогресс, серии, достижения."""

from __future__ import annotations

import uuid

import pytest
from accounts.models import User
from content.models import Task
from practice import services
from practice.models import Achievement, ActivityDay, Draft, Progress, Streak, Submission

from shared.contract import RunResult
from shared.contract import TestResult as ContractTestResult
from shared.contract import Verdict as ContractVerdict
from tests.factories import make_task

pytestmark = pytest.mark.django_db


def _run_result(
    submission_id: int,
    verdict: ContractVerdict,
    *,
    tests: int = 1,
    stderr: str = "",
) -> RunResult:
    results = [
        ContractTestResult(
            index=i,
            verdict=verdict if i == 1 else ContractVerdict.OK,
            time_ms=5,
            memory_kb=1024 * i,
            stdout="5" if verdict == ContractVerdict.OK else "4",
            stderr=stderr,
        )
        for i in range(1, tests + 1)
    ]
    return RunResult(
        submission_id=submission_id,
        verdict=verdict,
        tests=results,
        total_time_ms=sum(r.time_ms for r in results),
        first_failure=next((r for r in results if r.verdict != ContractVerdict.OK), None),
    )


def test_submit_rejects_empty_code(user: User, task: Task) -> None:
    with pytest.raises(services.SubmissionRejected, match="empty_code"):
        services.submit_solution(user, task, "   ")


def test_submit_rejects_too_long_code(user: User, task: Task) -> None:
    with pytest.raises(services.SubmissionRejected, match="too_long"):
        services.submit_solution(user, task, "x" * (services.MAX_CODE_BYTES + 1))


def test_submit_rejects_other_languages(user: User, task: Task) -> None:
    with pytest.raises(services.SubmissionRejected, match="unsupported_language"):
        services.submit_solution(user, task, "print(1)", language="cpp")


def test_submit_numbers_attempts(user: User, task: Task) -> None:
    first = services.submit_solution(user, task, "print(1)")
    second = services.submit_solution(user, task, "print(2)")

    assert (first.attempt_number, second.attempt_number) == (1, 2)
    assert Submission.objects.filter(user=user, task=task).count() == 2


def test_submit_is_idempotent_by_client_token(user: User, task: Task) -> None:
    token = str(uuid.uuid4())
    first = services.submit_solution(user, task, "print(1)", client_token=token)
    second = services.submit_solution(user, task, "print(1)", client_token=token)

    assert first.pk == second.pk
    assert Submission.objects.count() == 1


def test_build_run_request_uses_task_limits_and_sorted_tests(user: User, task: Task) -> None:
    submission = services.submit_solution(user, task, "print(1)")
    request = services.build_run_request(submission)

    assert request.submission_id == submission.pk
    assert request.limits.time_ms == task.time_limit_ms
    assert [t.index for t in request.tests] == [1, 2]


def test_apply_ok_updates_progress_activity_streak_and_achievements(
    user: User,
    task: Task,
) -> None:
    submission = services.submit_solution(user, task, "print(5)")

    services.apply_result(submission.pk, _run_result(submission.pk, ContractVerdict.OK))

    submission.refresh_from_db()
    progress = Progress.objects.get(user=user, task=task)
    streak = Streak.objects.get(user=user)
    day = ActivityDay.objects.get(user=user)

    assert submission.status == Submission.Status.FINISHED
    assert submission.verdict == "OK"
    assert progress.status == Progress.Status.SOLVED
    assert progress.attempts == 1
    assert progress.solved_at is not None
    assert progress.review_due_at is not None
    assert streak.current == 1
    assert (day.submissions, day.solved) == (1, 1)
    assert Achievement.objects.filter(user=user, code="first_solve").exists()
    assert submission.results.count() == 1


def test_apply_result_is_idempotent(user: User, task: Task) -> None:
    submission = services.submit_solution(user, task, "print(5)")
    services.apply_result(submission.pk, _run_result(submission.pk, ContractVerdict.OK))

    again = services.apply_result(
        submission.pk,
        _run_result(submission.pk, ContractVerdict.WRONG_ANSWER),
    )

    assert again.verdict == "OK"
    assert again.results.count() == 1
    assert Progress.objects.get(user=user, task=task).attempts == 1


def test_apply_wa_keeps_task_in_progress(user: User, task: Task) -> None:
    submission = services.submit_solution(user, task, "print(4)")

    services.apply_result(
        submission.pk,
        _run_result(submission.pk, ContractVerdict.WRONG_ANSWER),
    )

    progress = Progress.objects.get(user=user, task=task)
    assert progress.status == Progress.Status.IN_PROGRESS
    assert progress.best_verdict == "WA"
    assert progress.solved_at is None
    assert not Achievement.objects.filter(user=user, code="first_solve").exists()


def test_fail_submission_marks_internal_error(user: User, task: Task) -> None:
    submission = services.submit_solution(user, task, "print(1)")

    failed = services.fail_submission(submission.pk, "runner down")
    failed_again = services.fail_submission(submission.pk, "runner down again")

    assert failed.status == Submission.Status.FAILED
    assert failed.verdict == "IE"
    assert failed_again.status == Submission.Status.FAILED


def test_mark_running_only_from_queued(user: User, task: Task) -> None:
    submission = services.submit_solution(user, task, "print(1)")
    services.mark_running(submission)
    services.mark_running(submission)

    submission.refresh_from_db()
    assert submission.status == Submission.Status.RUNNING
    assert submission.started_at is not None


def test_draft_roundtrip(user: User, task: Task) -> None:
    assert services.get_draft_code(user, task) == ""
    services.save_draft(user, task, "print(1)")
    services.save_draft(user, task, "print(2)")

    assert services.get_draft_code(user, task) == "print(2)"
    assert Draft.objects.filter(user=user, task=task).count() == 1


@pytest.mark.parametrize(
    ("verdict", "stderr", "stdout", "expected"),
    [
        ("CE", "", "", ["syntax"]),
        ("TLE", "", "", ["time"]),
        ("MLE", "", "", ["memory"]),
        ("RE", "IndexError: list index out of range", "", ["runtime_index"]),
        ("RE", "ZeroDivisionError", "", ["runtime_zero"]),
        ("RE", "NameError: name 'x' is not defined", "", ["runtime_name"]),
        ("RE", "SyntaxError: invalid syntax", "", ["syntax"]),
        ("RE", "что-то непонятное", "", ["format"]),
        ("WA", "", "", ["format"]),
        ("WA", "", "5 6", ["off_by_one", "format"]),
    ],
)
def test_diagnose_hypotheses(
    verdict: str,
    stderr: str,
    stdout: str,
    expected: list[str],
) -> None:
    assert services.diagnose(verdict, stderr, stdout) == expected


def test_progress_summary_and_recommendation(user: User) -> None:
    section_task = make_task(number=1)
    solved_task = make_task(section_task.section, number=2)
    Progress.objects.create(user=user, task=solved_task, status=Progress.Status.SOLVED)

    summary = services.progress_summary(user)

    assert summary["total"] == 2
    assert summary["solved"] == 1
    assert summary["percent"] == 50
    assert services.next_recommendation(user) == section_task


def test_activity_calendar_fills_every_day(user: User) -> None:
    calendar = services.activity_calendar(user, days=7)

    assert len(calendar) == 7
    assert all(item["level"] == 0 for item in calendar)
