"""Раннер: вердикты, лимиты, нормализация вывода, остановка на первом провале.

Тесты идут в LOCAL-режиме (подпроцесс). Docker-изоляция проверяется
отдельно в compose на Linux: локально Docker недоступен.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from runner import execute as sandbox
from shared.contract import Limits, RunRequest, Verdict, normalize_whitespace
from shared.contract import TestIn as ContractTestIn


def _request(
    code: str,
    tests: list[ContractTestIn] | None = None,
    *,
    time_ms: int = 2000,
    memory_mb: int = 256,
    output_limit_bytes: int = 64 * 1024,
    stdin: str = "",
    expected_stdout: str = "",
) -> RunRequest:
    return RunRequest(
        submission_id=42,
        source_code=code,
        tests=tests or [],
        stdin=stdin,
        expected_stdout=expected_stdout,
        limits=Limits(
            time_ms=time_ms,
            memory_mb=memory_mb,
            output_limit_bytes=output_limit_bytes,
        ),
    )


@pytest.fixture(autouse=True)
def _local_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sandbox, "SANDBOX_ENABLED", False)


def test_normalize_whitespace_collapses_all_spaces() -> None:
    assert normalize_whitespace("  1   2 \n 3\t4 \n") == "1 2 3 4"


def test_evaluate_output_accepts_whitespace_differences() -> None:
    verdict, message = sandbox.evaluate_output(b"5   6\n", "5 6")

    assert verdict == Verdict.OK
    assert message == ""


def test_evaluate_output_detects_wrong_answer() -> None:
    verdict, message = sandbox.evaluate_output(b"5", "6")

    assert verdict == Verdict.WRONG_ANSWER
    assert message


def test_build_python_command_isolated() -> None:
    argv = sandbox.build_python_command("/sandbox/main.py", "/sandbox")

    assert argv[:3] == ["python", "-I", "-B"]
    assert argv[-2:] == ["/sandbox/main.py", "/sandbox"]


def test_resolve_sandbox_defaults_to_local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sandbox, "SANDBOX_ENABLED", False)

    resolved = sandbox.resolve_sandbox()

    assert resolved.name == "local"
    assert resolved.isolated is False


def test_resolve_sandbox_fails_loudly_without_docker(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sandbox, "SANDBOX_ENABLED", True)
    monkeypatch.setattr(sandbox, "docker_available", lambda: False)

    with pytest.raises(RuntimeError, match="docker"):
        sandbox.resolve_sandbox()


def test_execute_ok() -> None:
    request = _request(
        "a, b = map(int, input().split())\nprint(a + b)",
        [ContractTestIn(index=1, stdin="2 3\n", expected_stdout="5")],
    )

    result = sandbox.execute(request)

    assert result.verdict == Verdict.OK
    assert result.submission_id == 42
    assert len(result.tests) == 1
    assert result.tests[0].stdout.strip() == "5"
    assert result.first_failure is None


def test_execute_falls_back_to_single_test_from_request() -> None:
    request = _request(
        "print(input().strip())",
        stdin="hello\n",
        expected_stdout="hello",
    )

    result = sandbox.execute(request)

    assert result.verdict == Verdict.OK


def test_execute_wrong_answer() -> None:
    request = _request(
        "print(0)",
        [ContractTestIn(index=1, stdin="2 3\n", expected_stdout="5")],
    )

    result = sandbox.execute(request)

    assert result.verdict == Verdict.WRONG_ANSWER
    assert result.first_failure is not None
    assert result.first_failure.index == 1


def test_execute_runtime_error() -> None:
    request = _request(
        'raise ValueError("boom")',
        [ContractTestIn(index=1, expected_stdout="")],
    )

    result = sandbox.execute(request)

    assert result.verdict == Verdict.RUNTIME_ERROR
    assert "ValueError" in result.tests[0].stderr


def test_execute_compilation_error() -> None:
    request = _request("def broken(:\n    pass", [ContractTestIn(index=1, expected_stdout="")])

    result = sandbox.execute(request)

    assert result.verdict == Verdict.COMPILATION_ERROR
    assert "SyntaxError" in result.tests[0].stderr


def test_execute_time_limit() -> None:
    request = _request(
        "while True:\n    pass",
        [ContractTestIn(index=1, expected_stdout="")],
        time_ms=500,
    )

    result = sandbox.execute(request)

    assert result.verdict == Verdict.TIME_LIMIT
    assert result.tests[0].timed_out is True


def test_execute_output_limit_does_not_buffer_everything() -> None:
    request = _request(
        'print("x" * 200000)',
        [ContractTestIn(index=1, expected_stdout="")],
        output_limit_bytes=1024,
    )

    result = sandbox.execute(request)

    assert result.verdict == Verdict.OUTPUT_LIMIT
    assert result.tests[0].output_truncated is True
    assert len(result.tests[0].stdout) <= 2048


def test_execute_stops_after_first_failure() -> None:
    request = _request(
        'print("no")',
        [
            ContractTestIn(index=1, expected_stdout="yes"),
            ContractTestIn(index=2, expected_stdout="no"),
        ],
    )

    result = sandbox.execute(request)

    assert result.verdict == Verdict.WRONG_ANSWER
    assert [t.index for t in result.tests] == [1]


def test_overall_verdict_internal_error_when_tests_missing() -> None:
    tests = [ContractTestIn(index=1, expected_stdout="5")]

    assert sandbox._overall_verdict([], tests) == Verdict.INTERNAL_ERROR


def test_docker_call_uses_hardened_flags(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_run_bounded(
        argv: list[str],
        stdin: bytes,
        timeout: float,
        limits: Limits,
        **kwargs: object,
    ) -> sandbox._ExecOutcome:
        captured["argv"] = argv
        return sandbox._ExecOutcome(
            stdout=b"5\n",
            stderr=b"",
            returncode=0,
            timed_out=False,
            elapsed_ms=1,
            stdout_truncated=False,
        )

    monkeypatch.setattr(sandbox, "_run_bounded", fake_run_bounded)

    sandbox._docker_call("print(5)", b"", Limits(time_ms=1000, memory_mb=128))

    argv = captured["argv"]
    assert isinstance(argv, list)
    joined = " ".join(str(part) for part in argv)
    assert argv[:2] == ["docker", "run"]
    for flag in ("--network none", "--read-only", "--cap-drop ALL", "--user 65534:65534"):
        assert flag in joined
    assert "--memory 128m" in joined
    assert "--memory-swap 128m" in joined
    assert "--pids-limit 64" in joined
    assert sandbox.RUNNER_IMAGE in argv
    # Исходник передаётся в переменной окружения, а не bind-mount'ом с хоста.
    assert not any(str(tmp_path) in str(part) for part in argv)
    assert any(str(part).startswith("RUNNER_SOURCE_B64=") for part in argv)


@pytest.mark.parametrize(
    ("returncode", "stderr", "expected"),
    [
        (0, "", Verdict.OK),
        (1, "MemoryError", Verdict.MEMORY_LIMIT),
        (137, "Killed", Verdict.MEMORY_LIMIT),
        (1, "ValueError: boom", Verdict.RUNTIME_ERROR),
    ],
)
def test_verdict_from_exit(returncode: int, stderr: str, expected: Verdict) -> None:
    assert sandbox._verdict_from_exit(returncode, stderr) == expected
