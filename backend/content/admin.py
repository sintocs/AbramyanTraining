"""Админка контента: CRUD задач/тестов/подсказок + импорт/экспорт JSON."""

from __future__ import annotations

import json

from django import forms
from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import path, reverse
from django.urls.resolvers import URLPattern
from django.utils.html import format_html

from content.importer import ContentImportError, export_section, import_payload
from content.models import (
    Hint,
    Section,
    Solution,
    Subtopic,
    Task,
    TaskTranslation,
    TestCase,
)


class ImportForm(forms.Form):
    payload_file = forms.FileField(label="JSON-файл", required=False)
    payload_text = forms.CharField(
        label="…или вставьте JSON",
        required=False,
        widget=forms.Textarea(attrs={"rows": 18, "class": "vLargeTextField"}),
    )
    dry_run = forms.BooleanField(label="Только проверить (dry run)", required=False)

    def clean(self) -> dict[str, object]:
        cleaned = super().clean() or {}
        if not cleaned.get("payload_file") and not (cleaned.get("payload_text") or "").strip():
            raise forms.ValidationError("Загрузите файл или вставьте JSON.")
        return cleaned


class SubtopicInline(admin.TabularInline[Subtopic, Section]):
    model = Subtopic
    extra = 0
    fields = ("order", "slug", "title_ru", "title_en")


@admin.register(Section)
class SectionAdmin(admin.ModelAdmin[Section]):
    list_display = ("code", "title_ru", "order", "tasks_count", "is_active")
    list_editable = ("order", "is_active")
    search_fields = ("code", "title_ru", "title_en")
    prepopulated_fields = {"slug": ("code",)}
    inlines = [SubtopicInline]
    change_list_template = "admin/content/section/change_list.html"

    def get_urls(self) -> list[URLPattern]:
        urls = super().get_urls()
        custom = [
            path(
                "import/",
                self.admin_site.admin_view(self.import_view),
                name="content_section_import",
            ),
            path(
                "<int:section_id>/export/",
                self.admin_site.admin_view(self.export_view),
                name="content_section_export",
            ),
        ]
        return custom + urls

    def tasks_count(self, obj: Section) -> int:
        return obj.tasks.count()

    tasks_count.short_description = "задач"  # type: ignore[attr-defined]

    def import_view(self, request: HttpRequest) -> HttpResponse:
        if request.method == "POST":
            form = ImportForm(request.POST, request.FILES)
            if form.is_valid():
                raw = form.cleaned_data.get("payload_file")
                text = raw.read().decode("utf-8") if raw else form.cleaned_data["payload_text"]
                try:
                    payload = json.loads(text)
                    report = import_payload(
                        payload,
                        dry_run=form.cleaned_data.get("dry_run", False),
                    )
                except (json.JSONDecodeError, ContentImportError, ValueError) as exc:
                    messages.error(request, f"Ошибка импорта: {exc}")
                else:
                    level = messages.WARNING if report.errors else messages.SUCCESS
                    prefix = "Dry run: " if form.cleaned_data.get("dry_run") else ""
                    messages.add_message(
                        request,
                        level,
                        f"{prefix}создано {report.created}, обновлено {report.updated}, "
                        f"пропущено {report.skipped}.",
                    )
                    for error in report.errors[:20]:
                        messages.warning(request, error)
                    if not form.cleaned_data.get("dry_run"):
                        return HttpResponseRedirect(
                            reverse("admin:content_section_changelist"),
                        )
        else:
            form = ImportForm()
        context = {
            **self.admin_site.each_context(request),
            "form": form,
            "title": "Импорт задач из JSON",
            "opts": self.model._meta,
        }
        return render(request, "admin/content/import.html", context)

    def export_view(self, request: HttpRequest, section_id: int) -> HttpResponse:
        section = Section.objects.get(pk=section_id)
        payload = export_section(section)
        response = HttpResponse(
            json.dumps(payload, ensure_ascii=False, indent=2),
            content_type="application/json; charset=utf-8",
        )
        response["Content-Disposition"] = f'attachment; filename="{section.slug}.json"'
        return response

    def export_link(self, obj: Section) -> str:
        url = reverse("admin:content_section_export", args=[obj.pk])
        return format_html('<a class="button" href="{}">Экспорт JSON</a>', url)

    export_link.short_description = "экспорт"  # type: ignore[attr-defined]


@admin.register(Subtopic)
class SubtopicAdmin(admin.ModelAdmin[Subtopic]):
    list_display = ("section", "order", "title_ru", "slug")
    list_filter = ("section",)
    search_fields = ("title_ru", "title_en", "slug")


class TaskTranslationInline(admin.StackedInline[TaskTranslation, Task]):
    model = TaskTranslation
    extra = 0
    fields = (
        "language",
        "title",
        "statement_md",
        "input_spec",
        "output_spec",
        "constraints",
        "notes",
    )


class TestCaseInline(admin.TabularInline[TestCase, Task]):
    model = TestCase
    extra = 1
    fields = ("index", "stdin", "expected_stdout", "is_sample", "weight")


class HintInline(admin.TabularInline[Hint, Task]):
    model = Hint
    extra = 0
    fields = ("level", "language", "text_md")


class SolutionInline(admin.StackedInline[Solution, Task]):
    model = Solution
    extra = 0
    fields = ("language", "code", "explanation_md", "is_reference")


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin[Task]):
    list_display = (
        "number",
        "section",
        "title_ru",
        "difficulty",
        "tests_count",
        "is_published",
    )
    list_filter = ("section", "difficulty", "is_published")
    search_fields = ("slug", "translations__title", "number")
    autocomplete_fields = ("section", "subtopic")
    inlines = [
        TaskTranslationInline,
        TestCaseInline,
        HintInline,
        SolutionInline,
    ]
    fieldsets = (
        ("Идентификация", {"fields": ("section", "subtopic", "number", "slug", "order")}),
        ("Свойства", {"fields": ("difficulty", "tags", "is_published")}),
        ("Лимиты", {"fields": ("time_limit_ms", "memory_mb")}),
        ("Источник", {"fields": ("source", "attribution")}),
    )

    def get_queryset(self, request: HttpRequest) -> QuerySet[Task]:
        return (
            super()
            .get_queryset(request)
            .select_related("section")
            .prefetch_related(
                "translations",
                "test_cases",
            )
        )

    def title_ru(self, obj: Task) -> str:
        tr = obj.translation("ru")
        return tr.title if tr else "—"

    title_ru.short_description = "название"  # type: ignore[attr-defined]

    def tests_count(self, obj: Task) -> int:
        return len(obj.test_cases.all())

    tests_count.short_description = "тестов"  # type: ignore[attr-defined]


@admin.register(TestCase)
class TestCaseAdmin(admin.ModelAdmin[TestCase]):
    list_display = ("task", "index", "is_sample", "weight")
    list_filter = ("is_sample",)
    search_fields = ("task__slug",)


@admin.register(Hint)
class HintAdmin(admin.ModelAdmin[Hint]):
    list_display = ("task", "level", "language")
    list_filter = ("level", "language")
    search_fields = ("task__slug",)
