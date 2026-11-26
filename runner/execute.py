"""Песочница раннера: исполнение кода пользователя.

Код каждого теста выполняется в одноразовом контейнере Docker:

    --network none --read-only --cap-drop ALL --user 65534:65534
    --memory <лимит> --memory-swap <лимит> --cpus 1 --pids-limit 64

Режимы:
  * DOCKER (продакшен): docker CLI доступен и `RUNNER_SANDBOX_ENABLED=1`.
  * LOCAL (только разработка/CI): обычный подпроцесс без изоляции.
    Если `RUNNER_SANDBOX_ENABLED=1`, а docker недоступен — сервис падает,
    а не «тихо» переходит в небезопасный режим.

Результат — JSON по контракту `shared.contract`.
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

try:  # resource есть только на POSIX; на Windows локальный режим без rlimits
    import resource
except ImportError:  # pragma: no cover - Windows
    resource = None  # type: ignore[assignment]

from shared.contract import (
    Limits,
    RunRequest,
    RunResult,
    TestIn,
    TestResult,
    Verdict,
    normalize_whitespace,
)

SANDBOX_ENABLED = os.getenv("RUNNER_SANDBOX_ENABLED", "0") == "1"
RUNNER_IMAGE = os.getenv("RUNNER_IMAGE", "python:3.12-slim")
STDERR_LIMIT = 8 * 1024

# Компиляция и запуск одним шагом: синтаксическая ошибка -> CE, ошибка
# времени выполнения -> RE (с ненулевым кодом возврата).
_LAUNCHER = (
    "import sys;"
    "code=compile(open(sys.argv[1],encoding='utf-8').read(),sys.argv[1],'exec');"
    "sys.path.insert(0,sys.argv[2]);"
    "exec(code,{'__name__':'__main__','__file__':sys.argv[1]})"
)

# Версия для контейнера: исходник приходит в переменной окружения.
_DOCKER_LAUNCHER = (
    "import base64,os,sys;"
    "src=base64.b64decode(os.environ['RUNNER_SOURCE_B64']).decode('utf-8');"
    "code=compile(src,'main.py','exec');"
    "sys.path.insert(0,'/tmp');"
    "exec(code,{'__name__':'__main__','__file__':'main.py'})"
)


def _LAUNCHER_ARGS(script_path: str, workdir: str) -> list[str]:
    """Аргументы интерпретатора для запуска файла в изолированном режиме."""
    return ["-I", "-B", "-c", _LAUNCHER, script_path, workdir]


def build_python_command(script_path: str, workdir: str) -> list[str]:
    """Команда запуска скрипта внутри образа (python -I -B -c ...)."""
    return ["python", *_LAUNCHER_ARGS(script_path, workdir)]


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace")


def evaluate_output(stdout: bytes, expected: str) -> tuple[Verdict, str]:
    got = normalize_whitespace(_decode(stdout))
    want = normalize_whitespace(expected)
    if got == want:
        return Verdict.OK, ""
    return Verdict.WRONG_ANSWER, "вывод отличается от ожидаемого"


def _verdict_from_exit(returncode: int, stderr: str) -> Verdict:
    if returncode == 0:
        return Verdict.OK
    lowered = stderr.lower()
    if "memoryerror" in lowered or "killed" in lowered:
        return Verdict.MEMORY_LIMIT
    return Verdict.RUNTIME_ERROR


@dataclass
class Sandbox:
    name: str

    @property
    def isolated(self) -> bool:
        return self.name == "docker"


def docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        r = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def resolve_sandbox() -> Sandbox:
    if SANDBOX_ENABLED:
        if not docker_available():
            msg = "RUNNER_SANDBOX_ENABLED=1, но docker недоступен. Остановка."
            raise RuntimeError(msg)
        return Sandbox("docker")
    return Sandbox("local")


@dataclass
class _ExecOutcome:
    stdout: bytes
    stderr: bytes
    returncode: int
    timed_out: bool
    elapsed_ms: int
    stdout_truncated: bool


class _StreamReader(threading.Thread):
    """Читает поток, удерживая не больше `cap` байт.

    Программа может печатать бесконечно: без такого ограничения раннер
    накопил бы гигабайты в памяти ещё до вердикта OLE.
    """

    def __init__(self, stream: IO[bytes], cap: int) -> None:
        super().__init__(daemon=True)
        self._stream = stream
        self._cap = cap
        self.data = bytearray()
        self.truncated = False

    def run(self) -> None:
        while True:
            chunk = self._stream.read(8192)
            if not chunk:
                break
            room = self._cap - len(self.data)
            if room > 0:
                self.data.extend(chunk[:room])
            if len(chunk) > max(room, 0):
                self.truncated = True


def _feed_stdin(stream: IO[bytes], payload: bytes) -> None:
    try:
        stream.write(payload)
    except (BrokenPipeError, OSError):
        pass
    finally:
        with contextlib.suppress(OSError):
            stream.close()


def _kill(proc: subprocess.Popen[bytes]) -> None:
    try:
        if sys.platform != "win32":
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        else:
            proc.kill()
    except (ProcessLookupError, PermissionError, OSError):
        with contextlib.suppress(OSError):
            proc.kill()


def _run_bounded(
    argv: list[str],
    stdin_bytes: bytes,
    timeout: float,
    limits: Limits,
    **popen_kwargs: Any,
) -> _ExecOutcome:
    started = time.monotonic()
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **popen_kwargs,
    )
    assert proc.stdin is not None
    assert proc.stdout is not None
    assert proc.stderr is not None

    out_reader = _StreamReader(proc.stdout, limits.output_limit_bytes)
    err_reader = _StreamReader(proc.stderr, STDERR_LIMIT)
    out_reader.start()
    err_reader.start()
    threading.Thread(
        target=_feed_stdin,
        args=(proc.stdin, stdin_bytes),
        daemon=True,
    ).start()

    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill(proc)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=5)
    out_reader.join(timeout=5)
    err_reader.join(timeout=5)
    return _ExecOutcome(
        stdout=bytes(out_reader.data),
        stderr=bytes(err_reader.data),
        returncode=proc.returncode if proc.returncode is not None else -1,
        timed_out=timed_out,
        elapsed_ms=int((time.monotonic() - started) * 1000),
        stdout_truncated=out_reader.truncated,
    )


def _docker_call(
    source_code: str,
    stdin: bytes,
    limits: Limits,
) -> _ExecOutcome:
    """Запуск в одноразовом контейнере.

    Код передаётся переменной окружения (base64), а не bind-mount'ом: раннер
    сам живёт в контейнере, и путь на его файловой системе демону Docker не
    виден. Корневая ФС только для чтения, запись — лишь в tmpfs `/tmp`.
    """
    payload = base64.b64encode(source_code.encode("utf-8")).decode("ascii")
    argv = [
        "docker",
        "run",
        "--rm",
        "--interactive",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        "65534:65534",
        "--memory",
        f"{limits.memory_mb}m",
        "--memory-swap",
        f"{limits.memory_mb}m",
        "--pids-limit",
        "64",
        "--cpus",
        "1",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=16m",
        "--workdir",
        "/tmp",
        "--env",
        f"RUNNER_SOURCE_B64={payload}",
        RUNNER_IMAGE,
        "python",
        "-I",
        "-B",
        "-c",
        _DOCKER_LAUNCHER,
    ]
    timeout = (limits.time_ms / 1000) + 3  # запас на старт контейнера
    return _run_bounded(argv, stdin, timeout, limits)


def _local_call(
    code_dir: Path,
    stdin: bytes,
    limits: Limits,
) -> _ExecOutcome:
    """Уровень изоляции для разработки: подпроцесс с rlimits (только Linux)."""
    env = {"PYTHONIOENCODING": "utf-8", "PATH": os.environ.get("PATH", "")}
    # Тот же лаунчер, что и в контейнере, но текущим интерпретатором.
    argv = [sys.executable, *_LAUNCHER_ARGS(str(code_dir / "main.py"), str(code_dir))]

    def _set_limits() -> None:  # pragma: no cover - только POSIX
        if resource is not None and hasattr(resource, "setrlimit"):
            mem = limits.memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
            resource.setrlimit(resource.RLIMIT_CPU, (limits.time_ms // 1000 + 1,) * 2)

    return _run_bounded(
        argv,
        stdin,
        limits.time_ms / 1000,
        limits,
        cwd=code_dir,
        env=env,
        preexec_fn=_set_limits if sys.platform != "win32" else None,
        start_new_session=sys.platform != "win32",
    )


def run_one_test(
    sandbox: Sandbox,
    code_dir: Path,
    source_code: str,
    test_stdin: str,
    expected: str,
    limits: Limits,
) -> TestResult:
    stdin_bytes = test_stdin.encode("utf-8")
    if sandbox.isolated:
        outcome = _docker_call(source_code, stdin_bytes, limits)
    else:
        outcome = _local_call(code_dir, stdin_bytes, limits)
    stdout, stderr, returncode = outcome.stdout, outcome.stderr, outcome.returncode

    if outcome.timed_out:
        return TestResult(
            index=0,
            verdict=Verdict.TIME_LIMIT,
            time_ms=outcome.elapsed_ms,
            stdout=_decode(stdout),
            stderr="",
            exit_code=None,
            message="превышен лимит времени",
            timed_out=True,
        )

    out_text = _decode(stdout)
    err_text = _decode(stderr)

    if outcome.stdout_truncated:
        return TestResult(
            index=0,
            verdict=Verdict.OUTPUT_LIMIT,
            time_ms=outcome.elapsed_ms,
            stdout=out_text,
            stderr=err_text,
            exit_code=returncode,
            message="вывод превышает допустимый размер",
            output_truncated=True,
        )

    if "syntaxerror" in err_text.lower():
        return TestResult(
            index=0,
            verdict=Verdict.COMPILATION_ERROR,
            time_ms=outcome.elapsed_ms,
            stdout=out_text,
            stderr=err_text,
            exit_code=returncode,
            message="синтаксическая ошибка",
        )

    if returncode != 0:
        verdict = _verdict_from_exit(returncode, err_text)
        return TestResult(
            index=0,
            verdict=verdict,
            time_ms=outcome.elapsed_ms,
            stdout=out_text,
            stderr=err_text,
            exit_code=returncode,
            message="программа завершилась с ненулевым кодом",
        )

    verdict, message = evaluate_output(stdout, expected)
    return TestResult(
        index=0,
        verdict=verdict,
        time_ms=outcome.elapsed_ms,
        stdout=out_text,
        stderr=err_text,
        exit_code=returncode,
        message=message,
    )


def _overall_verdict(results: list[TestResult], tests: list[TestIn]) -> Verdict:
    failed = next((r for r in results if r.verdict != Verdict.OK), None)
    if failed is not None:
        return failed.verdict
    if len(results) != len(tests):
        return Verdict.INTERNAL_ERROR
    return Verdict.OK


def execute(req: RunRequest) -> RunResult:
    sandbox = resolve_sandbox()
    started = time.monotonic()
    tmp = Path(tempfile.mkdtemp(prefix="runner-"))
    try:
        (tmp / "main.py").write_text(req.source_code, encoding="utf-8")
        tests: list[TestIn] = req.tests or [
            TestIn(index=1, stdin=req.stdin, expected_stdout=req.expected_stdout)
        ]
        results: list[TestResult] = []
        first_failure: TestResult | None = None
        for test in tests:
            r = run_one_test(
                sandbox,
                tmp,
                req.source_code,
                test.stdin,
                test.expected_stdout,
                req.limits,
            )
            r.index = test.index
            results.append(r)
            if r.verdict != Verdict.OK:
                first_failure = r
                break
        return RunResult(
            submission_id=req.submission_id,
            verdict=_overall_verdict(results, tests),
            tests=results,
            total_time_ms=int((time.monotonic() - started) * 1000),
            first_failure=first_failure,
        )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _handle_termination(signum: int, _frame: object) -> None:  # pragma: no cover
    raise SystemExit(128 + signum)


if __name__ == "__main__":  # pragma: no cover - CLI для отладки
    signal.signal(signal.SIGTERM, _handle_termination)
    payload = RunRequest.model_validate_json(sys.stdin.read())
    print(json.dumps(execute(payload).model_dump(mode="json"), ensure_ascii=False))
