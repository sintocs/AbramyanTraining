"""REST API: каталог, задачи, отправка решений, прогресс."""

from __future__ import annotations

import logging
from typing import Any

from accounts.users import current_user, optional_user
from content.models import Task
from content.services import CatalogFilters, catalog_queryset, sections_with_stats
from django.db.models import QuerySet
from drf_spectacular.utils import OpenApiParameter, extend_schema
from practice import services
from practice.models import Progress, Submission
from practice.tasks import enqueue_submission
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from api.serializers import (
    ProgressRowSerializer,
    SubmissionSerializer,
    SubmitSerializer,
    TaskDetailSerializer,
    TaskListSerializer,
)

logger = logging.getLogger("abramyan.api")


def _lang(request: Request) -> str:
    explicit = request.query_params.get("lang")
    if explicit in {"ru", "en"}:
        return explicit
    header = request.headers.get("Accept-Language", "ru")
    return "en" if header.lower().startswith("en") else "ru"


class TaskViewSet(viewsets.ReadOnlyModelViewSet[Task]):
    permission_classes = [IsAuthenticatedOrReadOnly]
    lookup_field = "slug"
    throttle_scope = "read"

    def get_serializer_class(self) -> type[Any]:
        if self.action == "retrieve":
            return TaskDetailSerializer
        return TaskListSerializer

    def get_serializer_context(self) -> dict[str, Any]:
        context = dict(super().get_serializer_context())
        context["lang"] = _lang(self.request)
        return context

    @extend_schema(
        parameters=[
            OpenApiParameter("q", str, description="Поиск по номеру/названию/тексту"),
            OpenApiParameter("section", str, description="slug раздела"),
            OpenApiParameter("subtopic", str),
            OpenApiParameter("difficulty", int, description="1..5"),
            OpenApiParameter(
                "status",
                str,
                enum=["not_started", "in_progress", "solved", "review"],
            ),
            OpenApiParameter(
                "sort",
                str,
                enum=["number", "difficulty", "status", "newest"],
            ),
        ],
    )
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().list(request, *args, **kwargs)

    def get_queryset(self) -> Any:
        if self.action == "list":
            filters = CatalogFilters.from_query(dict(self.request.query_params))
            return catalog_queryset(optional_user(self.request), filters)

        base: QuerySet[Task] = Task.objects.for_catalog().prefetch_related("test_cases", "hints")
        user = optional_user(self.request)
        if user is not None:
            from content.services import annotate_user_progress

            return annotate_user_progress(base, user)
        return base

    @extend_schema(responses=SubmissionSerializer)
    @action(
        detail=True,
        methods=["get"],
        url_path="my-submissions",
        permission_classes=[IsAuthenticated],
    )
    def my_submissions(self, request: Request, slug: str | None = None) -> Response:
        task = self.get_object()
        qs = (
            Submission.objects.filter(user=current_user(request), task=task)
            .prefetch_related("results")
            .order_by("-created_at")[:20]
        )
        return Response(SubmissionSerializer(qs, many=True).data)


class SubmissionViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet[Submission],
):
    permission_classes = [IsAuthenticated]
    serializer_class = SubmissionSerializer

    def get_queryset(self) -> Any:
        return (
            Submission.objects.filter(user=current_user(self.request))
            .select_related("task")
            .prefetch_related("results")
            .order_by("-created_at")
        )

    def get_throttles(self) -> list[Any]:
        self.throttle_scope = "submit" if self.action == "create" else "read"
        return super().get_throttles()

    @extend_schema(request=SubmitSerializer, responses={201: SubmissionSerializer})
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        payload = SubmitSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data

        submission = services.submit_solution(
            current_user(request),
            data["task"],
            data["code"],
            language=data["language"],
            client_token=str(data["client_token"]) if data.get("client_token") else None,
        )

        if submission.status == Submission.Status.QUEUED:
            try:
                enqueue_submission(submission.pk)
            except Exception:  # noqa: BLE001
                logger.exception("enqueue_failed_api", extra={"submission_id": submission.pk})
                services.fail_submission(submission.pk, "enqueue failed")
                return Response(
                    {
                        "error": {
                            "code": "runner_unavailable",
                            "message": "Проверяющая система недоступна.",
                        }
                    },
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )

        submission.refresh_from_db()
        return Response(
            SubmissionSerializer(submission).data,
            status=status.HTTP_201_CREATED,
        )


class ProgressView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        user = current_user(request)
        summary = services.progress_summary(user)
        sections = sections_with_stats(user)
        rows = Progress.objects.filter(user=user).select_related("task")
        return Response(
            {
                "summary": summary,
                "sections": [
                    {
                        "code": item["section"].code,
                        "slug": item["section"].slug,
                        "title": item["section"].title(_lang(request)),
                        "total": item["total"],
                        "solved": item["solved"],
                        "in_progress": item["in_progress"],
                    }
                    for item in sections
                ],
                "rows": ProgressRowSerializer(rows, many=True).data,
            },
        )


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        user = current_user(request)
        return Response(
            {
                "email": user.email,
                "display_name": user.display_name,
                "is_guest": user.is_guest,
                "locale": user.locale,
                "daily_goal": user.daily_goal,
            },
        )
