"""HTTP-клиент раннера. Код пользователя НИКОГДА не исполняется в веб-процессе."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from django.conf import settings

from shared.contract import CONTRACT_VERSION, RunRequest, RunResult

logger = logging.getLogger("abramyan.runner")


class RunnerUnavailableError(RuntimeError):
    """Раннер недоступен или ответил некорректно."""


def run_in_runner(request: RunRequest) -> RunResult:
    headers: dict[str, str] = {"content-type": "application/json"}
    if settings.RUNNER_API_TOKEN:
        headers["x-runner-token"] = settings.RUNNER_API_TOKEN

    url = f"{settings.RUNNER_URL.rstrip('/')}/v1/run"
    try:
        with httpx.Client(timeout=settings.RUNNER_TIMEOUT_SECONDS) as client:
            response = client.post(url, json=request.model_dump(mode="json"), headers=headers)
    except httpx.HTTPError as exc:
        logger.warning("runner_request_failed", exc_info=exc, extra={"url": url})
        raise RunnerUnavailableError(str(exc)) from exc

    if response.status_code != 200:
        logger.warning(
            "runner_bad_status",
            extra={"status": response.status_code, "body": response.text[:500]},
        )
        raise RunnerUnavailableError(f"HTTP {response.status_code}")

    try:
        result = RunResult.model_validate(response.json())
    except Exception as exc:  # noqa: BLE001 - валидация внешнего ответа
        raise RunnerUnavailableError("некорректный ответ раннера") from exc

    if result.contract_version != CONTRACT_VERSION:
        raise RunnerUnavailableError(
            f"версия контракта {result.contract_version} != {CONTRACT_VERSION}",
        )
    return result


def health() -> dict[str, Any]:
    url = f"{settings.RUNNER_URL.rstrip('/')}/healthz"
    try:
        with httpx.Client(timeout=3) as client:
            response = client.get(url)
        return {
            "ok": response.status_code == 200,
            "status": response.status_code,
            "body": response.json(),
        }
    except httpx.HTTPError as exc:
        return {"ok": False, "error": str(exc)}
