"""Celery-задачи проверки. В веб-процессе код пользователя не исполняется."""

from __future__ import annotations

import logging

from celery import shared_task
from django.conf import settings

from practice import services
from practice.models import Submission
from practice.runner_client import RunnerUnavailableError, run_in_runner

logger = logging.getLogger("abramyan.judge")


@shared_task(  # type: ignore[untyped-decorator]
    bind=True,
    name="practice.tasks.judge_submission",
    max_retries=3,
    default_retry_delay=5,
    acks_late=True,
)
def judge_submission(self, submission_id: int) -> str:  # type: ignore[no-untyped-def]
    submission = Submission.objects.select_related("task", "user").filter(pk=submission_id).first()
    if submission is None:
        logger.warning("submission_missing", extra={"submission_id": submission_id})
        return "missing"
    if submission.is_finished:
        return submission.verdict or "finished"

    services.mark_running(submission)
    try:
        request = services.build_run_request(submission)
        result = run_in_runner(request)
    except RunnerUnavailableError as exc:
        if self.request.retries < self.max_retries:
            logger.warning(
                "runner_unavailable_retry",
                extra={"submission_id": submission_id, "retry": self.request.retries},
            )
            raise self.retry(exc=exc) from exc
        services.fail_submission(submission_id, f"runner unavailable: {exc}")
        return "failed"
    except Exception as exc:  # noqa: BLE001 - задача не должна падать молча
        logger.exception("judge_crashed", extra={"submission_id": submission_id})
        services.fail_submission(submission_id, str(exc))
        return "failed"

    services.apply_result(submission_id, result)
    logger.info(
        "judged",
        extra={"submission_id": submission_id, "verdict": result.verdict.value},
    )
    return result.verdict.value


def enqueue_submission(submission_id: int) -> None:
    """Единая точка постановки в очередь; sync-режим — для локалки/CI."""
    if settings.RUNNER_MODE == "sync":
        judge_submission(submission_id)
    else:
        judge_submission.delay(submission_id)
