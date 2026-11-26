"""HTML-страницы: лендинг, каталог, задача, прогресс, профиль, запуск кода."""

from __future__ import annotations

import logging
from typing import Any

from accounts.users import current_user, optional_user
from content.models import Hint, Solution, Task, TestCase
from content.services import (
    CatalogFilters,
    catalog_queryset,
    neighbors,
    sections_with_stats,
    task_of_the_day,
)
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Prefetch
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import translation
from django.views.decorators.http import require_GET, require_POST
from django_ratelimit.core import is_ratelimited
from practice import services
from practice.models import Progress, Submission, Verdict
from practice.tasks import enqueue_submission

from web.i18n import tr

logger = logging.getLogger("abramyan.web")


def _lang(request: HttpRequest) -> str:
    return (getattr(request, "LANGUAGE_CODE", None) or "ru")[:2]


def _is_htmx(request: HttpRequest) -> bool:
    return request.headers.get("HX-Request") == "true"


# --- Лендинг ----------------------------------------------------------------


@require_GET
def home(request: HttpRequest) -> HttpResponse:
    lang = _lang(request)
    sections = sections_with_stats(optional_user(request))
    for item in sections:
        item["section"].display_title = item["section"].title(lang)
    day_task = task_of_the_day()
    if day_task is not None:
        day_task.display_title = day_task.title(lang)  # type: ignore[attr-defined]
        day_task.section.display_title = day_task.section.title(lang)  # type: ignore[attr-defined]
    context = {
        "sections": sections[:6],
        "total_sections": len(sections),
        "day_task": day_task,
        "day_task_title": day_task.title(lang) if day_task else "",
        "feature_cards": [
            ("Мгновенная проверка", "Вердикт и diff по тесту за секунды"),
            ("Микротеория", "5 минут чтения и 3 примера перед разделом"),
            ("Разбор ошибок", "Гипотеза причины, а не просто WA"),
        ],
    }
    return render(request, "web/home.html", context)


# --- Каталог ----------------------------------------------------------------


@require_GET
def catalog(request: HttpRequest) -> HttpResponse:
    lang = _lang(request)
    filters = CatalogFilters.from_query(request.GET.dict())
    qs = catalog_queryset(optional_user(request), filters)
    paginator = Paginator(qs, 24)
    page = paginator.get_page(request.GET.get("page"))

    for task in page.object_list:
        task.display_title = task.title(lang)  # type: ignore[attr-defined]

    sections = sections_with_stats(optional_user(request))
    for item in sections:
        item["section"].display_title = item["section"].title(lang)
    context: dict[str, Any] = {
        "page": page,
        "tasks": page.object_list,
        "filters": filters,
        "sections": sections,
        "total": paginator.count,
        "lang": lang,
        "statuses": [
            ("", tr("common.all", lang)),
            ("not_started", tr("status.not_started", lang)),
            ("in_progress", tr("status.in_progress", lang)),
            ("solved", tr("status.solved", lang)),
            ("review", tr("status.review", lang)),
        ],
        "sorts": [
            ("number", tr("catalog.sort.number", lang)),
            ("difficulty", tr("catalog.sort.difficulty", lang)),
            ("status", tr("catalog.sort.status", lang)),
            ("newest", tr("catalog.sort.newest", lang)),
        ],
    }
    if _is_htmx(request):
        return render(request, "web/partials/task_list.html", context)
    return render(request, "web/catalog.html", context)


# --- Страница задачи --------------------------------------------------------


def _get_task(slug: str) -> Task:
    task = (
        Task.objects.published()
        .select_related("section", "subtopic")
        .prefetch_related(
            "translations",
            Prefetch("test_cases", queryset=TestCase.objects.order_by("index")),
            Prefetch("hints", queryset=Hint.objects.order_by("level")),
            Prefetch("solutions", queryset=Solution.objects.filter(language="python")),
        )
        .filter(slug=slug)
        .first()
    )
    if task is None:
        raise Http404("task not found")
    return task


def _hints_for(task: Task, lang: str) -> list[dict[str, Any]]:
    hints = [h for h in task.hints.all() if h.language == lang] or [
        h for h in task.hints.all() if h.language == "ru"
    ]
    labels = {
        1: tr("task.hint_idea", lang),
        2: tr("task.hint_algorithm", lang),
        3: tr("task.hint_walkthrough", lang),
    }
    return [
        {"level": h.level, "label": labels.get(h.level, str(h.level)), "text": h.text_md}
        for h in sorted(hints, key=lambda h: h.level)
    ]


def _submission_rows(submission: Submission) -> list[dict[str, Any]]:
    sample_map = {t.index: t for t in submission.task.test_cases.filter(is_sample=True)}
    rows = []
    for result in submission.results.all():
        rows.append(
            {
                "result": result,
                "sample": sample_map.get(result.test_index),
            },
        )
    return rows


def _diagnosis(submission: Submission) -> list[str]:
    failed = next((r for r in submission.results.all() if r.verdict != Verdict.OK), None)
    if failed is None:
        return []
    return services.diagnose(failed.verdict, failed.stderr, failed.stdout)


@require_GET
def task_detail(request: HttpRequest, slug: str) -> HttpResponse:
    lang = _lang(request)
    task = _get_task(slug)
    translation_obj = task.translation(lang)
    prev_task, next_task = neighbors(task)
    task.section.display_title = task.section.title(lang)  # type: ignore[attr-defined]
    for neighbour in (prev_task, next_task):
        if neighbour is not None:
            neighbour.display_title = neighbour.title(lang)  # type: ignore[attr-defined]

    user = optional_user(request)
    progress = Progress.objects.filter(user=user, task=task).first() if user is not None else None
    draft_code = services.get_draft_code(user, task) if user is not None else ""
    last_submission: Submission | None = None
    history: list[Submission] = []
    accepted: Submission | None = None
    if user is not None:
        last_submission = (
            Submission.objects.filter(user=user, task=task)
            .prefetch_related("results")
            .order_by("-created_at")
            .first()
        )
        history = list(
            Submission.objects.filter(user=user, task=task)
            .prefetch_related("results")
            .order_by("-created_at")[:10],
        )
        accepted = (
            Submission.objects.filter(user=user, task=task, verdict=Verdict.OK)
            .order_by("-created_at")
            .first()
        )

    context = {
        "task": task,
        "section": task.section,
        "translation": translation_obj,
        "task_title": task.title(lang),
        "sample_tests": task.sample_tests,
        "hints": _hints_for(task, lang),
        "reference_solutions": list(task.solutions.all()),
        "progress": progress,
        "draft_code": draft_code,
        "history": history,
        "accepted": accepted,
        "prev_task": prev_task,
        "next_task": next_task,
        "lang": lang,
        "last_submission": last_submission,
        "last_rows": _submission_rows(last_submission) if last_submission else [],
        "last_diagnosis": _diagnosis(last_submission) if last_submission else [],
        "theory": task.section.theory(lang),
        "attempts_since_ok": (progress.attempts - progress.repetitions if progress else 0),
    }
    return render(request, "web/task.html", context)


# --- Запуск и черновики -----------------------------------------------------


@require_POST
@login_required
def run_submission(request: HttpRequest, slug: str) -> HttpResponse:
    lang = _lang(request)
    task = _get_task(slug)
    code = request.POST.get("code", "")
    client_token = request.POST.get("client_token") or None

    limited = is_ratelimited(
        request,
        group="submit",
        key="user",
        rate="20/m",
        method="POST",
        increment=True,
    )
    if limited:
        return render(
            request,
            "web/partials/run_error.html",
            {"error": tr("error.rate_limit", lang), "lang": lang},
            status=429,
        )

    if len(code.encode("utf-8")) > settings.RUNNER_MAX_SOURCE_BYTES:
        return render(
            request,
            "web/partials/run_error.html",
            {"error": tr("error.too_long", lang), "lang": lang},
            status=400,
        )

    try:
        submission = services.submit_solution(
            current_user(request),
            task,
            code,
            client_token=client_token,
        )
    except services.SubmissionRejected as exc:
        key = "error.empty_code" if str(exc) == "empty_code" else "error.too_long"
        return render(
            request,
            "web/partials/run_error.html",
            {"error": tr(key, lang), "lang": lang},
            status=400,
        )

    if submission.status == Submission.Status.QUEUED:
        try:
            enqueue_submission(submission.pk)
        except Exception:  # noqa: BLE001 - брокер может быть недоступен
            logger.exception("enqueue_failed", extra={"submission_id": submission.pk})
            services.fail_submission(submission.pk, "enqueue failed")
            submission.refresh_from_db()
            return render(
                request,
                "web/partials/run_error.html",
                {"error": tr("error.runner_unavailable", lang), "lang": lang},
                status=503,
            )

    submission.refresh_from_db()
    context = {
        "submission": submission,
        "rows": _submission_rows(submission),
        "diagnosis": _diagnosis(submission),
        "lang": lang,
        "task": task,
    }
    return render(request, "web/partials/result.html", context)


@require_GET
@login_required
def submission_status(request: HttpRequest, pk: int) -> HttpResponse:
    lang = _lang(request)
    submission = get_object_or_404(
        Submission.objects.select_related("task").prefetch_related("results"),
        pk=pk,
        user=current_user(request),
    )
    context = {
        "submission": submission,
        "rows": _submission_rows(submission),
        "diagnosis": _diagnosis(submission),
        "lang": lang,
        "task": submission.task,
    }
    return render(request, "web/partials/result.html", context)


@require_POST
@login_required
def save_draft(request: HttpRequest, slug: str) -> HttpResponse:
    task = _get_task(slug)
    code = request.POST.get("code", "")
    if len(code.encode("utf-8")) > settings.RUNNER_MAX_SOURCE_BYTES:
        return HttpResponse(status=413)
    services.save_draft(current_user(request), task, code)
    return render(
        request,
        "web/partials/draft_saved.html",
        {"lang": _lang(request)},
    )


# --- Прогресс ---------------------------------------------------------------


@require_GET
@login_required
def dashboard(request: HttpRequest) -> HttpResponse:
    lang = _lang(request)
    user = current_user(request)
    summary = services.progress_summary(user)
    calendar = services.activity_calendar(user, days=91)
    sections = sections_with_stats(user)
    for item in sections:
        item["section"].display_title = item["section"].title(lang)
    recent = services.recent_submissions(user, limit=8)
    for submission in recent:
        submission.task.display_title = submission.task.title(lang)  # type: ignore[attr-defined]
    recommendation = services.next_recommendation(user)
    if recommendation is not None:
        recommendation.display_title = recommendation.title(lang)  # type: ignore[attr-defined]
    achievements = list(user.achievements.all()[:6])

    context = {
        "summary": summary,
        "calendar": calendar,
        "sections": sections,
        "recent": recent,
        "recommendation": recommendation,
        "recommendation_title": recommendation.title(lang) if recommendation else "",
        "achievements": achievements,
        "lang": lang,
    }
    return render(request, "web/dashboard.html", context)


@login_required
def profile(request: HttpRequest) -> HttpResponse:
    lang = _lang(request)
    if request.method == "POST":
        user = current_user(request)
        display_name = request.POST.get("display_name", "").strip()[:120]
        locale = request.POST.get("locale", "ru")
        if locale not in {"ru", "en"}:
            locale = "ru"
        try:
            goal = max(1, min(50, int(request.POST.get("daily_goal", "3"))))
        except ValueError:
            goal = 3
        user.display_name = display_name
        user.locale = locale
        user.daily_goal = goal
        user.save(update_fields=["display_name", "locale", "daily_goal"])
        translation.activate(locale)
        request.session["_language"] = locale
        response = redirect("web:profile")
        response.set_cookie(settings.LANGUAGE_COOKIE_NAME, locale, max_age=365 * 24 * 3600)
        messages.success(request, tr("auth.saved", locale))
        return response

    summary = services.progress_summary(current_user(request))
    return render(
        request,
        "web/profile.html",
        {"summary": summary, "lang": lang},
    )


@require_GET
def offline(request: HttpRequest) -> HttpResponse:
    return render(request, "web/offline.html")


@require_GET
def shortcuts(request: HttpRequest) -> HttpResponse:
    return render(request, "web/partials/shortcuts.html", {"lang": _lang(request)})


@require_GET
def api_health(request: HttpRequest) -> JsonResponse:
    from practice.runner_client import health

    return JsonResponse(health())
