"""Сериализаторы API. Скрытые тесты наружу не отдаются никогда."""

from __future__ import annotations

from typing import Any

from content.models import Hint, Section, Subtopic, Task, TestCase
from practice.models import Progress, Submission, SubmissionResult
from rest_framework import serializers


class SectionBriefSerializer(serializers.ModelSerializer[Section]):
    title = serializers.SerializerMethodField()

    class Meta:
        model = Section
        fields = ("code", "slug", "title", "order")

    def get_title(self, obj: Section) -> str:
        return obj.title(self.context.get("lang", "ru"))


class SubtopicBriefSerializer(serializers.ModelSerializer[Subtopic]):
    title = serializers.SerializerMethodField()

    class Meta:
        model = Subtopic
        fields = ("slug", "title")

    def get_title(self, obj: Subtopic) -> str:
        return obj.title(self.context.get("lang", "ru"))


class SampleTestSerializer(serializers.ModelSerializer[TestCase]):
    class Meta:
        model = TestCase
        fields = ("index", "stdin", "expected_stdout")


class HintSerializer(serializers.ModelSerializer[Hint]):
    class Meta:
        model = Hint
        fields = ("level", "language", "text_md")


class TaskListSerializer(serializers.ModelSerializer[Task]):
    title = serializers.SerializerMethodField()
    section = SectionBriefSerializer(read_only=True)
    subtopic = SubtopicBriefSerializer(read_only=True)
    status = serializers.SerializerMethodField()
    attempts = serializers.SerializerMethodField()
    solved = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields: tuple[str, ...] = (
            "id",
            "slug",
            "number",
            "title",
            "difficulty",
            "tags",
            "section",
            "subtopic",
            "status",
            "attempts",
            "solved",
        )

    def get_title(self, obj: Task) -> str:
        return obj.title(self.context.get("lang", "ru"))

    def get_status(self, obj: Task) -> str:
        return getattr(obj, "user_status", None) or Progress.Status.NOT_STARTED

    def get_attempts(self, obj: Task) -> int:
        return int(getattr(obj, "user_attempts", None) or 0)

    def get_solved(self, obj: Task) -> bool:
        return self.get_status(obj) == Progress.Status.SOLVED


class TaskDetailSerializer(TaskListSerializer):
    statement = serializers.SerializerMethodField()
    input_spec = serializers.SerializerMethodField()
    output_spec = serializers.SerializerMethodField()
    constraints = serializers.SerializerMethodField()
    notes = serializers.SerializerMethodField()
    sample_tests = serializers.SerializerMethodField()
    hints = serializers.SerializerMethodField()
    time_limit_ms = serializers.IntegerField(read_only=True)
    memory_mb = serializers.IntegerField(read_only=True)

    class Meta(TaskListSerializer.Meta):
        fields = TaskListSerializer.Meta.fields + (
            "statement",
            "input_spec",
            "output_spec",
            "constraints",
            "notes",
            "sample_tests",
            "hints",
            "time_limit_ms",
            "memory_mb",
        )

    def _tr(self, obj: Task) -> Any:
        return obj.translation(self.context.get("lang", "ru"))

    def get_statement(self, obj: Task) -> str:
        tr = self._tr(obj)
        return tr.statement_md if tr else ""

    def get_input_spec(self, obj: Task) -> str:
        tr = self._tr(obj)
        return tr.input_spec if tr else ""

    def get_output_spec(self, obj: Task) -> str:
        tr = self._tr(obj)
        return tr.output_spec if tr else ""

    def get_constraints(self, obj: Task) -> str:
        tr = self._tr(obj)
        return tr.constraints if tr else ""

    def get_notes(self, obj: Task) -> str:
        tr = self._tr(obj)
        return tr.notes if tr else ""

    def get_sample_tests(self, obj: Task) -> list[dict[str, Any]]:
        samples = [t for t in obj.test_cases.all() if t.is_sample]
        return [SampleTestSerializer(sample).data for sample in samples]

    def get_hints(self, obj: Task) -> list[dict[str, Any]]:
        lang = self.context.get("lang", "ru")
        hints = [h for h in obj.hints.all() if h.language == lang]
        if not hints:
            hints = [h for h in obj.hints.all() if h.language == "ru"]
        return [HintSerializer(hint).data for hint in hints]


class SubmissionResultSerializer(serializers.ModelSerializer[SubmissionResult]):
    class Meta:
        model = SubmissionResult
        fields = (
            "test_index",
            "verdict",
            "time_ms",
            "memory_kb",
            "stdout",
            "stderr",
            "message",
            "output_truncated",
        )


class SubmissionSerializer(serializers.ModelSerializer[Submission]):
    results = SubmissionResultSerializer(many=True, read_only=True)
    task_slug = serializers.CharField(source="task.slug", read_only=True)

    class Meta:
        model = Submission
        fields = (
            "id",
            "task_slug",
            "language",
            "status",
            "verdict",
            "attempt_number",
            "time_ms",
            "memory_kb",
            "created_at",
            "started_at",
            "finished_at",
            "results",
        )


class SubmitSerializer(serializers.Serializer[Any]):
    task = serializers.SlugRelatedField(
        slug_field="slug",
        queryset=Task.objects.published(),
    )
    code = serializers.CharField(allow_blank=False, trim_whitespace=False)
    language = serializers.ChoiceField(choices=["python"], default="python")
    client_token = serializers.UUIDField(required=False, allow_null=True)


class ProgressRowSerializer(serializers.ModelSerializer[Progress]):
    task_slug = serializers.CharField(source="task.slug", read_only=True)

    class Meta:
        model = Progress
        fields = ("task_slug", "status", "attempts", "best_verdict", "solved_at")
