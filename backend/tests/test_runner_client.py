"""HTTP-клиент раннера: заголовки, ошибки, версия контракта, health."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from practice import runner_client
from practice.runner_client import RunnerUnavailableError

from shared.contract import RunRequest, RunResult
from shared.contract import TestIn as ContractTestIn
from shared.contract import Verdict as ContractVerdict


class _FakeResponse:
    def __init__(self, status_code: int = 200, payload: Any = None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text or (str(payload) if payload is not None else "")

    def json(self) -> Any:
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class _FakeClient:
    def __init__(self, response: _FakeResponse | Exception) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def __enter__(self) -> _FakeClient:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def post(self, url: str, **kwargs: Any) -> _FakeResponse:
        self.calls.append({"url": url, **kwargs})
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def get(self, url: str, **kwargs: Any) -> _FakeResponse:
        self.calls.append({"url": url, **kwargs})
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def _request() -> RunRequest:
    return RunRequest(
        submission_id=7,
        source_code="print(1)",
        tests=[ContractTestIn(index=1, expected_stdout="1")],
    )


def _ok_payload(submission_id: int = 7) -> dict[str, Any]:
    return RunResult(
        submission_id=submission_id,
        verdict=ContractVerdict.OK,
        total_time_ms=1,
    ).model_dump(mode="json")


def test_run_in_runner_sends_token_and_payload(
    monkeypatch: pytest.MonkeyPatch,
    settings: Any,
) -> None:
    settings.RUNNER_URL = "http://runner:8001/"
    settings.RUNNER_API_TOKEN = "secret-token"
    fake = _FakeClient(_FakeResponse(200, _ok_payload()))
    monkeypatch.setattr(httpx, "Client", lambda **_: fake)

    result = runner_client.run_in_runner(_request())

    assert result.verdict == ContractVerdict.OK
    call = fake.calls[0]
    assert call["url"] == "http://runner:8001/v1/run"
    assert call["headers"]["x-runner-token"] == "secret-token"
    assert call["json"]["submission_id"] == 7


def test_run_in_runner_omits_token_when_unset(
    monkeypatch: pytest.MonkeyPatch,
    settings: Any,
) -> None:
    settings.RUNNER_API_TOKEN = ""
    fake = _FakeClient(_FakeResponse(200, _ok_payload()))
    monkeypatch.setattr(httpx, "Client", lambda **_: fake)

    runner_client.run_in_runner(_request())

    assert "x-runner-token" not in fake.calls[0]["headers"]


def test_run_in_runner_maps_network_error(
    monkeypatch: pytest.MonkeyPatch,
    settings: Any,
) -> None:
    settings.RUNNER_API_TOKEN = ""
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **_: _FakeClient(httpx.ConnectError("connection refused")),
    )

    with pytest.raises(RunnerUnavailableError):
        runner_client.run_in_runner(_request())


def test_run_in_runner_rejects_bad_status(
    monkeypatch: pytest.MonkeyPatch,
    settings: Any,
) -> None:
    settings.RUNNER_API_TOKEN = ""
    monkeypatch.setattr(httpx, "Client", lambda **_: _FakeClient(_FakeResponse(503)))

    with pytest.raises(RunnerUnavailableError, match="503"):
        runner_client.run_in_runner(_request())


def test_run_in_runner_rejects_malformed_body(
    monkeypatch: pytest.MonkeyPatch,
    settings: Any,
) -> None:
    settings.RUNNER_API_TOKEN = ""
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **_: _FakeClient(_FakeResponse(200, {"unexpected": True})),
    )

    with pytest.raises(RunnerUnavailableError, match="некорректный"):
        runner_client.run_in_runner(_request())


def test_run_in_runner_rejects_contract_mismatch(
    monkeypatch: pytest.MonkeyPatch,
    settings: Any,
) -> None:
    settings.RUNNER_API_TOKEN = ""
    payload = _ok_payload()
    payload["contract_version"] = "999"
    monkeypatch.setattr(httpx, "Client", lambda **_: _FakeClient(_FakeResponse(200, payload)))

    with pytest.raises(RunnerUnavailableError, match="версия контракта"):
        runner_client.run_in_runner(_request())


def test_health_reports_ok(monkeypatch: pytest.MonkeyPatch, settings: Any) -> None:
    settings.RUNNER_URL = "http://runner:8001"
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **_: _FakeClient(_FakeResponse(200, {"status": "ok"})),
    )

    report = runner_client.health()

    assert report["ok"] is True
    assert report["status"] == 200


def test_health_reports_failure(monkeypatch: pytest.MonkeyPatch, settings: Any) -> None:
    settings.RUNNER_URL = "http://runner:8001"
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **_: _FakeClient(httpx.ConnectError("down")),
    )

    report = runner_client.health()

    assert report["ok"] is False
    assert "down" in report["error"]
