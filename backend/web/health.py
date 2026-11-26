"""Health-check: БД, кэш, длина очереди, (опционально) раннер."""

from __future__ import annotations

import os

from django.core.cache import cache
from django.db import connection
from django.http import HttpRequest, JsonResponse


def _db_ok() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            row = cursor.fetchone()
            return row is not None and int(row[0]) == 1
    except Exception:  # noqa: BLE001
        return False


def _queue_depth() -> int | None:
    broker = os.getenv("CELERY_BROKER_URL") or os.getenv("REDIS_URL")
    if not broker or not broker.startswith("redis"):
        return None
    try:
        import redis

        client = redis.Redis.from_url(broker)
        return int(client.llen("judge"))
    except Exception:  # noqa: BLE001
        return None


def healthz(request: HttpRequest) -> JsonResponse:
    db_ok = _db_ok()
    cache_ok = True
    try:
        cache.set("healthz", "1", 5)
        cache_ok = cache.get("healthz") == "1"
    except Exception:  # noqa: BLE001
        cache_ok = False

    payload: dict[str, object] = {
        "status": "ok" if db_ok else "degraded",
        "db": db_ok,
        "cache": cache_ok,
        "queue": _queue_depth(),
    }
    if request.GET.get("deep") == "1":
        from practice.runner_client import health

        payload["runner"] = health()
    return JsonResponse(payload, status=200 if db_ok else 503)
