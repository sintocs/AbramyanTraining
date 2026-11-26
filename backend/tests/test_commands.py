"""Management-команды: импорт файлов и демо-контент."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from accounts.models import User
from content.models import Section, Task
from django.core.management import CommandError, call_command

pytestmark = pytest.mark.django_db


def _write_payload(tmp_path: Path, number: int = 1) -> Path:
    payload = {
        "version": 1,
        "section": {
            "code": "begin",
            "slug": "begin",
            "order": 1,
            "title_ru": "Begin",
            "title_en": "Begin",
            "theory_ru": "Теория",
        },
        "tasks": [
            {
                "number": number,
                "slug": f"begin-{number}",
                "difficulty": 1,
                "translations": {"ru": {"title": "Задача", "statement_md": "Условие"}},
                "tests": [{"index": 1, "stdin": "1\n", "expected_stdout": "1"}],
            },
        ],
    }
    path = tmp_path / f"seed_{number}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def test_import_tasks_creates_and_reports(tmp_path: Path, capsys: Any) -> None:
    path = _write_payload(tmp_path)

    call_command("import_tasks", str(path))

    assert Task.objects.filter(slug="begin-1").exists()
    assert "создано 1" in capsys.readouterr().out


def test_import_tasks_dry_run_rolls_back(tmp_path: Path) -> None:
    path = _write_payload(tmp_path)

    call_command("import_tasks", str(path), "--dry-run")

    assert Task.objects.count() == 0
    assert Section.objects.count() == 0


def test_import_tasks_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(CommandError, match="не найден"):
        call_command("import_tasks", str(tmp_path / "nope.json"))


def test_import_tasks_invalid_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(CommandError):
        call_command("import_tasks", str(path))


def test_import_tasks_reports_skipped_task(tmp_path: Path, capsys: Any) -> None:
    payload = json.loads(_write_payload(tmp_path).read_text(encoding="utf-8"))
    payload["tasks"][0]["tests"] = [{"index": 1, "expected_stdout": 42}]
    path = tmp_path / "broken.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(CommandError, match="с ошибками"):
        call_command("import_tasks", str(path))

    assert "пропущено 1" in capsys.readouterr().out
    assert Task.objects.count() == 0


def test_seed_demo_creates_content_and_user(capsys: Any) -> None:
    call_command("seed_demo")

    assert Task.objects.count() >= 10
    user = User.objects.get(email="demo@example.com")
    assert user.check_password("demo12345")
    assert "Создан демо-пользователь" in capsys.readouterr().out


def test_seed_demo_is_idempotent(capsys: Any) -> None:
    call_command("seed_demo")
    call_command("seed_demo")

    assert User.objects.filter(email="demo@example.com").count() == 1
    assert "уже существует" in capsys.readouterr().out


def test_seed_demo_no_user_flag() -> None:
    call_command("seed_demo", "--no-user")

    assert Task.objects.exists()
    assert not User.objects.filter(email="demo@example.com").exists()
