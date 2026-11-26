"""HTTP-сервис раннера (FastAPI).

Эндпоинты:
  GET  /healthz  — статус и режим песочницы;
  POST /v1/run   — проверка решения (токен в заголовке `x-runner-token`).

Сервис не хранит состояние и не имеет доступа к БД: только исполняет код.
"""

from __future__ import annotations

import os

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from shared.contract import CONTRACT_VERSION, RunRequest, RunResult

from runner.execute import SANDBOX_ENABLED, execute, resolve_sandbox

API_TOKEN = os.getenv("RUNNER_API_TOKEN", "")

app = FastAPI(title="Abramyan Runner", version=CONTRACT_VERSION, docs_url=None, redoc_url=None)


async def require_token(request: Request) -> None:
    if not API_TOKEN:
        return
    provided = request.headers.get("x-runner-token", "")
    if provided != API_TOKEN:
        raise HTTPException(status_code=401, detail="неверный токен")


@app.exception_handler(HTTPException)
async def _http_error(_request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/healthz")
def healthz() -> dict[str, object]:
    sandbox = resolve_sandbox()
    return {
        "status": "ok",
        "sandbox": sandbox.name,
        "isolated": sandbox.isolated,
        "sandbox_enabled": SANDBOX_ENABLED,
    }


@app.post("/v1/run", response_model=RunResult, dependencies=[Depends(require_token)])
def run(req: RunRequest) -> RunResult:
    if SANDBOX_ENABLED:
        sandbox = resolve_sandbox()
        # В продакшене не принимаем никакой режим, кроме изолированного.
        if not sandbox.isolated:  # pragma: no cover
            raise HTTPException(status_code=503, detail="песочница недоступна")
    return execute(req)


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run("runner.server:app", host="0.0.0.0", port=int(os.getenv("PORT", "8001")))
