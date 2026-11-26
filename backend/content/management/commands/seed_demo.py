"""Демо-контент и демо-пользователь для локального запуска.

Команда идемпотентна: повторный запуск не создаёт дубликатов.
Демо-пароль печатается в stdout и предназначен только для разработки.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from accounts.models import User
from django.core.management.base import BaseCommand

from content.importer import import_payload, load_json_file

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "demo12345"


class Command(BaseCommand):
    help = "Загружает демо-разделы Begin и Integer и создаёт demo@example.com."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--no-user",
            action="store_true",
            help="Не создавать демо-пользователя",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        files = sorted(FIXTURES.glob("seed_*.json"))
        if not files:
            self.stderr.write(f"Не найдено seed-файлов в {FIXTURES}")
            return

        for path in files:
            report = import_payload(load_json_file(str(path)))
            self.stdout.write(
                f"{path.name}: создано {report.created}, обновлено {report.updated}, "
                f"пропущено {report.skipped}",
            )

        if options["no_user"]:
            return

        user, created = User.objects.get_or_create(
            email=DEMO_EMAIL,
            defaults={"display_name": "Демо-студент", "daily_goal": 3},
        )
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save(update_fields=["password"])
            self.stdout.write(
                self.style.SUCCESS(
                    f"Создан демо-пользователь {DEMO_EMAIL} / {DEMO_PASSWORD}",
                ),
            )
        else:
            self.stdout.write(f"Демо-пользователь уже существует: {DEMO_EMAIL}")
