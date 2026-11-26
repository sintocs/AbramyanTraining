"""Попытки, прогресс, черновики, активность, достижения, группы (v2)."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone


class Verdict(models.TextChoices):
    OK = "OK", "Принято"
    WRONG_ANSWER = "WA", "Неверный ответ"
    RUNTIME_ERROR = "RE", "Ошибка выполнения"
    TIME_LIMIT = "TLE", "Превышено время"
    MEMORY_LIMIT = "MLE", "Превышена память"
    OUTPUT_LIMIT = "OLE", "Слишком большой вывод"
    COMPILATION_ERROR = "CE", "Ошибка компиляции"
    INTERNAL_ERROR = "IE", "Внутренняя ошибка"


class Submission(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "В очереди"
        RUNNING = "running", "Проверяется"
        FINISHED = "finished", "Завершена"
        FAILED = "failed", "Сбой проверки"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="submissions",
    )
    task = models.ForeignKey("content.Task", on_delete=models.CASCADE, related_name="submissions")
    language = models.CharField(max_length=16, default="python")
    source_code = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED)
    verdict = models.CharField(max_length=8, choices=Verdict.choices, blank=True)
    attempt_number = models.PositiveIntegerField(default=1)
    time_ms = models.PositiveIntegerField(default=0)
    memory_kb = models.PositiveIntegerField(default=0)
    client_token = models.UUIDField(null=True, blank=True, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "task", "-created_at"], name="sub_user_task_idx"),
            models.Index(fields=["status", "created_at"], name="sub_status_created_idx"),
            models.Index(fields=["task", "verdict"], name="sub_task_verdict_idx"),
        ]
        verbose_name = "попытка"
        verbose_name_plural = "попытки"

    def __str__(self) -> str:
        return f"#{self.pk} {self.task_id} [{self.verdict or self.status}]"

    @property
    def is_finished(self) -> bool:
        return self.status in {self.Status.FINISHED, self.Status.FAILED}

    @property
    def is_accepted(self) -> bool:
        return self.verdict == Verdict.OK


class SubmissionResult(models.Model):
    submission = models.ForeignKey(
        Submission,
        on_delete=models.CASCADE,
        related_name="results",
    )
    test_index = models.PositiveSmallIntegerField()
    verdict = models.CharField(max_length=8, choices=Verdict.choices)
    time_ms = models.PositiveIntegerField(default=0)
    memory_kb = models.PositiveIntegerField(default=0)
    stdout = models.TextField(blank=True)
    stderr = models.TextField(blank=True)
    message = models.TextField(blank=True)
    output_truncated = models.BooleanField(default=False)

    class Meta:
        ordering = ["submission", "test_index"]
        constraints = [
            models.UniqueConstraint(
                fields=["submission", "test_index"],
                name="uniq_result_submission_test",
            ),
        ]
        verbose_name = "результат теста"
        verbose_name_plural = "результаты тестов"

    def __str__(self) -> str:
        return f"{self.submission_id} / тест {self.test_index}: {self.verdict}"


class Progress(models.Model):
    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Не начата"
        IN_PROGRESS = "in_progress", "В процессе"
        SOLVED = "solved", "Решена"
        REVIEW = "review", "На повторении"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="progress",
    )
    task = models.ForeignKey("content.Task", on_delete=models.CASCADE, related_name="progress")
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.IN_PROGRESS,
        db_index=True,
    )
    attempts = models.PositiveIntegerField(default=0)
    best_verdict = models.CharField(max_length=8, choices=Verdict.choices, blank=True)
    first_seen_at = models.DateTimeField(auto_now_add=True)
    solved_at = models.DateTimeField(null=True, blank=True)
    last_submitted_at = models.DateTimeField(null=True, blank=True)
    # SM-2 (v2), поля уже в схеме
    review_due_at = models.DateTimeField(null=True, blank=True)
    ease_factor = models.FloatField(default=2.5)
    interval_days = models.PositiveIntegerField(default=0)
    repetitions = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "task"], name="uniq_progress_user_task"),
        ]
        indexes = [
            models.Index(fields=["user", "status"], name="progress_user_status_idx"),
            models.Index(fields=["user", "-last_submitted_at"], name="progress_user_recent_idx"),
        ]
        verbose_name = "прогресс"
        verbose_name_plural = "прогресс"

    def __str__(self) -> str:
        return f"{self.user_id}:{self.task_id} = {self.status}"


class Draft(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="drafts",
    )
    task = models.ForeignKey("content.Task", on_delete=models.CASCADE, related_name="drafts")
    language = models.CharField(max_length=16, default="python")
    code = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "task"], name="uniq_draft_user_task"),
        ]
        verbose_name = "черновик"
        verbose_name_plural = "черновики"

    def __str__(self) -> str:
        return f"draft {self.user_id}:{self.task_id}"


class ActivityDay(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="activity",
    )
    date = models.DateField(db_index=True)
    submissions = models.PositiveIntegerField(default=0)
    solved = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "date"], name="uniq_activity_user_date"),
        ]
        ordering = ["-date"]
        verbose_name = "день активности"
        verbose_name_plural = "активность"

    def __str__(self) -> str:
        return f"{self.user_id} {self.date}"


class Streak(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="streak",
    )
    current = models.PositiveIntegerField(default=0)
    best = models.PositiveIntegerField(default=0)
    last_active_date = models.DateField(null=True, blank=True)

    def __str__(self) -> str:
        return f"streak {self.user_id}: {self.current}/{self.best}"


class Achievement(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="achievements",
    )
    code = models.CharField(max_length=64)
    title = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)
    unlocked_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "code"], name="uniq_achievement_user_code"),
        ]
        ordering = ["-unlocked_at"]
        verbose_name = "достижение"
        verbose_name_plural = "достижения"

    def __str__(self) -> str:
        return f"{self.user_id}:{self.code}"


# --- v2: группы преподавателей (схема готова, UI — итерация 3) ---------------


class Group(models.Model):
    name = models.CharField(max_length=160)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_groups",
    )
    invite_code = models.CharField(max_length=32, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.name


class GroupMember(models.Model):
    class Role(models.TextChoices):
        TEACHER = "teacher", "Преподаватель"
        STUDENT = "student", "Студент"

    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.STUDENT)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["group", "user"], name="uniq_group_member"),
        ]

    def __str__(self) -> str:
        return f"{self.group_id}:{self.user_id}"


class Assignment(models.Model):
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="assignments")
    task = models.ForeignKey("content.Task", on_delete=models.CASCADE)
    due_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["group", "task"], name="uniq_assignment_group_task"),
        ]

    def __str__(self) -> str:
        return f"{self.group_id}:{self.task_id}"
