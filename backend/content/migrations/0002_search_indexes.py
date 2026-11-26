"""Индексы поиска для PostgreSQL: pg_trgm + GIN.

На SQLite миграция — no-op: локальный поиск идёт через `icontains`/LIKE,
а триграммных индексов там нет. В продакшене (PostgreSQL 16) индексы
ускоряют нечёткий поиск по заголовкам/условиям и фильтр по тегам.
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

FORWARD: tuple[str, ...] = (
    "CREATE EXTENSION IF NOT EXISTS pg_trgm",
    # Поиск по названию задачи (ILIKE '%...%').
    "CREATE INDEX IF NOT EXISTS content_tasktranslation_title_trgm "
    "ON content_tasktranslation USING gin (title gin_trgm_ops)",
    # Поиск по тексту условия.
    "CREATE INDEX IF NOT EXISTS content_tasktranslation_statement_trgm "
    "ON content_tasktranslation USING gin (statement_md gin_trgm_ops)",
    # Фильтр по тегам (JSONB-массив).
    "CREATE INDEX IF NOT EXISTS content_task_tags_gin "
    "ON content_task USING gin (tags)",
    # Сортировка/фильтр каталога по разделу и номеру.
    "CREATE INDEX IF NOT EXISTS content_task_section_number_idx "
    "ON content_task (section_id, number)",
)

BACKWARD: tuple[str, ...] = (
    "DROP INDEX IF EXISTS content_task_section_number_idx",
    "DROP INDEX IF EXISTS content_task_tags_gin",
    "DROP INDEX IF EXISTS content_tasktranslation_statement_trgm",
    "DROP INDEX IF EXISTS content_tasktranslation_title_trgm",
)


def _is_postgres(schema_editor: Any) -> bool:
    return bool(schema_editor.connection.vendor == "postgresql")


def apply_indexes(apps: Any, schema_editor: Any) -> None:
    if not _is_postgres(schema_editor):
        return
    for statement in FORWARD:
        schema_editor.execute(statement)


def drop_indexes(apps: Any, schema_editor: Any) -> None:
    if not _is_postgres(schema_editor):
        return
    for statement in BACKWARD:
        schema_editor.execute(statement)


class Migration(migrations.Migration):
    dependencies = [("content", "0001_initial")]

    operations = [
        migrations.RunPython(apply_indexes, drop_indexes),
    ]
