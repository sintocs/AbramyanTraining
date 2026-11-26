"""Админка попыток и прогресса (только чтение для истории)."""

from __future__ import annotations

from django.contrib import admin

from practice.models import (
    Achievement,
    ActivityDay,
    Assignment,
    Draft,
    Group,
    GroupMember,
    Progress,
    Streak,
    Submission,
    SubmissionResult,
)


class SubmissionResultInline(admin.TabularInline[SubmissionResult, Submission]):
    model = SubmissionResult
    extra = 0
    can_delete = False
    readonly_fields = (
        "test_index",
        "verdict",
        "time_ms",
        "memory_kb",
        "message",
        "output_truncated",
    )

    def has_add_permission(self, request: object, obj: object | None = None) -> bool:
        return False


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin[Submission]):
    list_display = (
        "id",
        "user",
        "task",
        "verdict",
        "status",
        "attempt_number",
        "created_at",
    )
    list_filter = ("verdict", "status", "language")
    search_fields = ("user__email", "task__slug", "task__translations__title")
    autocomplete_fields = ("user", "task")
    readonly_fields = (
        "user",
        "task",
        "language",
        "source_code",
        "status",
        "verdict",
        "attempt_number",
        "time_ms",
        "memory_kb",
        "created_at",
        "started_at",
        "finished_at",
    )
    inlines = [SubmissionResultInline]
    date_hierarchy = "created_at"

    def has_add_permission(self, request: object) -> bool:
        return False


@admin.register(Progress)
class ProgressAdmin(admin.ModelAdmin[Progress]):
    list_display = ("user", "task", "status", "attempts", "best_verdict", "solved_at")
    list_filter = ("status", "best_verdict")
    search_fields = ("user__email", "task__slug")
    autocomplete_fields = ("user", "task")


@admin.register(Streak)
class StreakAdmin(admin.ModelAdmin[Streak]):
    list_display = ("user", "current", "best", "last_active_date")
    search_fields = ("user__email",)


@admin.register(ActivityDay)
class ActivityDayAdmin(admin.ModelAdmin[ActivityDay]):
    list_display = ("user", "date", "submissions", "solved")
    list_filter = ("date",)
    search_fields = ("user__email",)


@admin.register(Draft)
class DraftAdmin(admin.ModelAdmin[Draft]):
    list_display = ("user", "task", "updated_at")
    search_fields = ("user__email", "task__slug")


@admin.register(Achievement)
class AchievementAdmin(admin.ModelAdmin[Achievement]):
    list_display = ("user", "code", "title", "unlocked_at")
    list_filter = ("code",)
    search_fields = ("user__email",)


admin.site.register(Group)
admin.site.register(GroupMember)
admin.site.register(Assignment)
