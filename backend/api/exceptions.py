"""Единый формат ошибок API + обработка доменных исключений."""

from __future__ import annotations

from typing import Any

from practice.services import SubmissionRejected
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, SubmissionRejected):
        code = str(exc)
        message = {
            "empty_code": "Введите код решения.",
            "too_long": "Код слишком длинный (максимум 64 КБ).",
            "unsupported_language": "Поддерживается только Python.",
        }.get(code, "Некорректный запрос.")
        return Response(
            {"error": {"code": code, "message": message}},
            status=status.HTTP_400_BAD_REQUEST,
        )

    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(response.data, dict) and "detail" in response.data:
        response.data = {
            "error": {"code": "error", "message": str(response.data["detail"])},
        }
    return response
