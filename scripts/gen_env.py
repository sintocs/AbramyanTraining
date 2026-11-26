"""Генерация `.env` из `.env.example` со случайными секретами.

Запуск: `make env` (или `uv run --no-project python scripts/gen_env.py`).
Venv не нужен: используется только стандартная библиотека.
"""

from __future__ import annotations

import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / ".env.example"
TARGET = ROOT / ".env"

SECRET_PLACEHOLDER = "SECRET_KEY=dev-insecure-change-me"
TOKEN_PLACEHOLDER = "RUNNER_API_TOKEN="


def build(template: str) -> str:
    secret = secrets.token_urlsafe(50)
    token = secrets.token_urlsafe(32)
    if SECRET_PLACEHOLDER not in template:
        msg = f"В {TEMPLATE.name} нет строки {SECRET_PLACEHOLDER!r}"
        raise SystemExit(msg)
    result = template.replace(SECRET_PLACEHOLDER, f"SECRET_KEY={secret}")
    # Заменяем только первое пустое вхождение — это строка раннера.
    return result.replace(TOKEN_PLACEHOLDER, f"RUNNER_API_TOKEN={token}", 1)


def main() -> int:
    if not TEMPLATE.exists():
        msg = f"Не найден шаблон {TEMPLATE}"
        raise SystemExit(msg)

    if TARGET.exists():
        print(".env уже существует — оставляю как есть.")
        print("Удалите файл и запустите снова, если нужны новые секреты.")
        return 0

    TARGET.write_text(build(TEMPLATE.read_text(encoding="utf-8")), encoding="utf-8")
    print(f".env создан: {TARGET}")
    print("Секреты сгенерированы. Файл в .gitignore — не коммитьте его.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
