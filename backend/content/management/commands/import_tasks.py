"""Импорт задач из JSON-файлов (идемпотентно)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from content.importer import ContentImportError, import_payload, load_json_file


class Command(BaseCommand):
    help = "Импортирует задачи из JSON. Повторный импорт обновляет, а не дублирует."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("paths", nargs="+", help="Пути к JSON-файлам")
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Проверить файлы и откатить транзакцию",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        dry_run: bool = bool(options["dry_run"])
        failures = 0

        for raw_path in options["paths"]:
            path = Path(raw_path)
            if not path.is_file():
                raise CommandError(f"Файл не найден: {path}")
            try:
                payload = load_json_file(str(path))
                report = import_payload(payload, dry_run=dry_run)
            except ContentImportError as exc:
                raise CommandError(f"{path}: {exc}") from exc

            prefix = "dry-run: " if dry_run else ""
            self.stdout.write(
                f"{path.name}: {prefix}создано {report.created}, "
                f"обновлено {report.updated}, пропущено {report.skipped}",
            )
            for error in report.errors:
                self.stderr.write(f"  ! {error}")
            failures += len(report.errors)

        if failures:
            raise CommandError(f"Импорт завершён с ошибками: {failures}")
