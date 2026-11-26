"""Единый контракт обмена между вебом/воркером и раннером (Pydantic).

Один и тот же модуль импортируют Django-воркер и сервис-раннер, поэтому
JSON-схема не может «разъехаться». Версия контракта проверяется обеими
сторонами.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator

CONTRACT_VERSION = "1"


class Verdict(StrEnum):
    OK = "OK"
    WRONG_ANSWER = "WA"
    RUNTIME_ERROR = "RE"
    TIME_LIMIT = "TLE"
    MEMORY_LIMIT = "MLE"
    OUTPUT_LIMIT = "OLE"
    COMPILATION_ERROR = "CE"
    INTERNAL_ERROR = "IE"


class Limits(BaseModel):
    time_ms: int = Field(default=2000, ge=100, le=20_000)
    memory_mb: int = Field(default=256, ge=32, le=2048)
    output_limit_bytes: int = Field(default=64 * 1024, ge=1024, le=1024 * 1024)


class TestIn(BaseModel):
    index: int = Field(ge=1)
    stdin: str = ""
    expected_stdout: str = ""


class RunRequest(BaseModel):
    contract_version: str = CONTRACT_VERSION
    submission_id: int
    language: str = "python"
    source_code: str = Field(min_length=1, max_length=64 * 1024)
    stdin: str = ""
    expected_stdout: str = ""
    limits: Limits = Field(default_factory=Limits)
    tests: list[TestIn] = Field(default_factory=list)

    @field_validator("language")
    @classmethod
    def _language_must_be_python(cls, v: str) -> str:
        if v != "python":
            msg = f"язык не поддерживается: {v}"
            raise ValueError(msg)
        return v


class TestResult(BaseModel):
    index: int
    verdict: Verdict
    time_ms: int = 0
    memory_kb: int = 0
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    message: str = ""
    timed_out: bool = False
    output_truncated: bool = False


class RunResult(BaseModel):
    contract_version: str = CONTRACT_VERSION
    submission_id: int
    verdict: Verdict
    compile_message: str = ""
    tests: list[TestResult] = Field(default_factory=list)
    total_time_ms: int = 0
    first_failure: TestResult | None = None
    runner_error: str = ""


def normalize_whitespace(text: str) -> str:
    """Нормализация сравнения: схлопывает пробелы и переводы строк."""
    return " ".join(text.split())
