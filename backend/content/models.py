"""Контент задач: разделы, подтемы, задачи, тесты, подсказки, решения.

Задачи НЕ хардкодятся в шаблонах: всё приходит из БД, наполняется через
админку/импорт (JSON). Тексты — собственные переформулировки или контент,
загруженный пользователем; поле source/attribution хранит происхождение.
"""

from __future__ import annotations

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils.text import slugify


class Section(models.Model):
    code = models.CharField("код", max_length=32, unique=True)
    slug = models.SlugField("slug", max_length=64, unique=True)
    order = models.PositiveSmallIntegerField("порядок", default=0)
    title_ru = models.CharField("название (ru)", max_length=120)
    title_en = models.CharField("название (en)", max_length=120, blank=True)
    theory_ru = models.TextField("микротеория (ru)", blank=True)
    theory_en = models.TextField("микротеория (en)", blank=True)
    is_active = models.BooleanField("активна", default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "раздел"
        verbose_name_plural = "разделы"

    def __str__(self) -> str:
        return self.title_ru

    def get_absolute_url(self) -> str:
        return f"{reverse('web:catalog')}?section={self.slug}"

    def title(self, lang: str = "ru") -> str:
        return self.title_en if lang.startswith("en") and self.title_en else self.title_ru

    def theory(self, lang: str = "ru") -> str:
        return self.theory_en if lang.startswith("en") and self.theory_en else self.theory_ru


class Subtopic(models.Model):
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="subtopics")
    slug = models.SlugField("slug", max_length=80)
    order = models.PositiveSmallIntegerField("порядок", default=0)
    title_ru = models.CharField("название (ru)", max_length=160)
    title_en = models.CharField("название (en)", max_length=160, blank=True)

    class Meta:
        ordering = ["section__order", "order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["section", "slug"], name="uniq_subtopic_section_slug"),
        ]
        verbose_name = "подтема"
        verbose_name_plural = "подтемы"

    def __str__(self) -> str:
        return f"{self.section.code} / {self.title_ru}"

    def title(self, lang: str = "ru") -> str:
        return self.title_en if lang.startswith("en") and self.title_en else self.title_ru


class TaskQuerySet(models.QuerySet["Task"]):
    def published(self) -> TaskQuerySet:
        return self.filter(is_published=True, section__is_active=True)

    def for_catalog(self) -> TaskQuerySet:
        return (
            self.published()
            .select_related("section", "subtopic")
            .prefetch_related(
                "translations",
            )
        )

    def search(self, term: str) -> TaskQuerySet:
        term = term.strip()
        if not term:
            return self
        if term.isdigit():
            return self.filter(Q(number=int(term)) | Q(slug__icontains=term))
        return self.filter(
            Q(translations__title__icontains=term)
            | Q(translations__statement_md__icontains=term)
            | Q(tags__icontains=term)
            | Q(slug__icontains=term),
        ).distinct()


class Task(models.Model):
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="tasks")
    subtopic = models.ForeignKey(
        Subtopic,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tasks",
    )
    slug = models.SlugField("slug", max_length=80, unique=True)
    number = models.PositiveIntegerField("номер", db_index=True)
    difficulty = models.PositiveSmallIntegerField(
        "сложность",
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    tags = models.JSONField("теги", default=list, blank=True)
    time_limit_ms = models.PositiveIntegerField("лимит времени, мс", default=2000)
    memory_mb = models.PositiveIntegerField("лимит памяти, МБ", default=256)
    is_published = models.BooleanField("опубликована", default=True)
    source = models.CharField("источник", max_length=200, blank=True)
    attribution = models.TextField("атрибуция", blank=True)
    order = models.PositiveIntegerField("порядок", default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TaskQuerySet.as_manager()

    class Meta:
        ordering = ["section__order", "number", "id"]
        constraints = [
            models.UniqueConstraint(fields=["section", "number"], name="uniq_task_section_number"),
        ]
        indexes = [
            models.Index(fields=["section", "difficulty"], name="task_section_diff_idx"),
            models.Index(fields=["is_published", "difficulty"], name="task_pub_diff_idx"),
        ]
        verbose_name = "задача"
        verbose_name_plural = "задачи"

    def __str__(self) -> str:
        return f"{self.section.code}{self.number} — {self.title('ru')}"

    def get_absolute_url(self) -> str:
        return reverse("web:task", kwargs={"slug": self.slug})

    def title(self, lang: str = "ru") -> str:
        tr = self.translation(lang)
        if tr:
            return tr.title
        fallback = self.translation("ru")
        return fallback.title if fallback else self.slug

    def translation(self, lang: str = "ru") -> TaskTranslation | None:
        cached = getattr(self, "_translation_cache", None)
        if cached is None:
            cached = {t.language: t for t in self.translations.all()}
            self._translation_cache = cached
        return cached.get(lang) or cached.get("ru")

    @property
    def sample_tests(self) -> list[TestCase]:
        return [t for t in self.test_cases.all() if t.is_sample]

    @property
    def hidden_tests(self) -> list[TestCase]:
        return [t for t in self.test_cases.all() if not t.is_sample]


class TaskTranslation(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="translations")
    language = models.CharField("язык", max_length=5, default="ru")
    title = models.CharField("название", max_length=200)
    statement_md = models.TextField("условие (markdown)")
    input_spec = models.TextField("входные данные", blank=True)
    output_spec = models.TextField("выходные данные", blank=True)
    constraints = models.TextField("ограничения", blank=True)
    notes = models.TextField("примечания", blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["task", "language"], name="uniq_task_translation_lang"),
        ]
        verbose_name = "перевод задачи"
        verbose_name_plural = "переводы задач"

    def __str__(self) -> str:
        return f"{self.task.slug} [{self.language}]"


class TestCase(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="test_cases")
    index = models.PositiveSmallIntegerField("номер теста")
    stdin = models.TextField("stdin", blank=True)
    expected_stdout = models.TextField("ожидаемый stdout")
    is_sample = models.BooleanField("пример из условия", default=False)
    weight = models.PositiveSmallIntegerField("вес", default=1)

    class Meta:
        ordering = ["task", "index"]
        constraints = [
            models.UniqueConstraint(fields=["task", "index"], name="uniq_test_task_index"),
        ]
        verbose_name = "тест"
        verbose_name_plural = "тесты"

    def __str__(self) -> str:
        return f"{self.task.slug} #{self.index}"


class Hint(models.Model):
    class Level(models.IntegerChoices):
        IDEA = 1, "Идея"
        ALGORITHM = 2, "Алгоритм"
        PSEUDOCODE = 3, "Псевдокод"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="hints")
    level = models.PositiveSmallIntegerField("уровень", choices=Level.choices)
    language = models.CharField("язык", max_length=5, default="ru")
    text_md = models.TextField("текст (markdown)")

    class Meta:
        ordering = ["task", "level"]
        constraints = [
            models.UniqueConstraint(
                fields=["task", "level", "language"],
                name="uniq_hint_task_level_lang",
            ),
        ]
        verbose_name = "подсказка"
        verbose_name_plural = "подсказки"

    def __str__(self) -> str:
        return f"{self.task.slug} / {self.get_level_display()}"


class Solution(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="solutions")
    language = models.CharField("язык", max_length=16, default="python")
    code = models.TextField("код")
    explanation_md = models.TextField("объяснение", blank=True)
    is_reference = models.BooleanField("эталонное", default=True)

    class Meta:
        ordering = ["task", "language"]
        verbose_name = "решение"
        verbose_name_plural = "решения"

    def __str__(self) -> str:
        return f"{self.task.slug} ({self.language})"


def unique_slug(model: type[Task], base: str, field: str = "slug") -> str:
    candidate = slugify(base)[:70] or "task"
    original = candidate
    counter = 2
    while model.objects.filter(**{field: candidate}).exists():
        candidate = f"{original}-{counter}"
        counter += 1
    return candidate
