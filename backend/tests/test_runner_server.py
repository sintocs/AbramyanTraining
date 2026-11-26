"""HTTP-сервис раннера: токен, healthz, валидация контракта."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from runner import server
from shared.contract import RunRequest, RunResult
from shared.contract import Verdict as ContractVerdict


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(server, "API_TOKEN", "")
    monkeypatch.setattr(server, "SANDBOX_ENABLED", False)
    return TestClient(server.app)


def _payload() -> dict[str, Any]:
    return RunRequest(
        submission_id=5,
        source_code="print(1)",
        tests=[],
    ).model_dump(mode="json")


def test_healthz_reports_local_sandbox(client: TestClient) -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["sandbox"] == "local"
    assert body["isolated"] is False


def test_run_requires_token_when_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(server, "API_TOKEN", "secret")
    monkeypatch.setattr(server, "SANDBOX_ENABLED", False)
    client = TestClient(server.app)

    response = client.post("/v1/run", json=_payload())

    assert response.status_code == 401
    assert response.json()["detail"] == "неверный токен"


def test_run_accepts_valid_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(server, "API_TOKEN", "secret")
    monkeypatch.setattr(server, "SANDBOX_ENABLED", False)
    monkeypatch.setattr(
        server,
        "execute",
        lambda request: RunResult(
            submission_id=request.submission_id,
            verdict=ContractVerdict.OK,
        ),
    )
    client = TestClient(server.app)

    response = client.post(
        "/v1/run",
        json=_payload(),
        headers={"x-runner-token": "secret"},
    )

    assert response.status_code == 200
    assert response.json()["verdict"] == "OK"


def test_run_rejects_bad_contract(client: TestClient) -> None:
    payload = _payload()
    payload["language"] = "cpp"

    response = client.post("/v1/run", json=payload)

    assert response.status_code == 422


def test_run_rejects_empty_code(client: TestClient) -> None:
    payload = _payload()
    payload["source_code"] = ""

    response = client.post("/v1/run", json=payload)

    assert response.status_code == 422
