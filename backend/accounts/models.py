"""Пользователи: email-вход, гостевой режим, OAuth-аккаунты."""

from __future__ import annotations

import uuid
from typing import ClassVar

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager["User"]):
    use_in_migrations = True

    def create_user(
        self,
        email: str,
        password: str | None = None,
        **extra: object,
    ) -> User:
        if not email:
            msg = "Email обязателен"
            raise ValueError(msg)
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str, **extra: object) -> User:
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("is_active", True)
        if not extra.get("is_staff") or not extra.get("is_superuser"):
            msg = "Суперпользователь должен иметь is_staff и is_superuser"
            raise ValueError(msg)
        return self.create_user(email, password, **extra)

    def create_guest(self) -> User:
        token = uuid.uuid4().hex
        return self.create_user(
            email=f"guest-{token}@guest.invalid",
            display_name="Гость",
            is_guest=True,
        )


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField("email", unique=True)
    display_name = models.CharField("имя", max_length=120, blank=True)
    is_guest = models.BooleanField("гость", default=False)
    is_active = models.BooleanField("активен", default=True)
    is_staff = models.BooleanField("staff", default=False)
    locale = models.CharField(
        "язык",
        max_length=5,
        choices=[("ru", "Русский"), ("en", "English")],
        default="ru",
    )
    daily_goal = models.PositiveSmallIntegerField("дневная цель", default=3)
    avatar_url = models.URLField("аватар", blank=True)
    date_joined = models.DateTimeField("регистрация", default=timezone.now)
    last_seen_at = models.DateTimeField("последняя активность", null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = []

    class Meta:
        verbose_name = "пользователь"
        verbose_name_plural = "пользователи"
        indexes = [
            models.Index(fields=["is_guest", "date_joined"], name="user_guest_joined_idx"),
        ]

    def __str__(self) -> str:
        return self.display_name or self.email

    @property
    def short_name(self) -> str:
        if self.display_name:
            return self.display_name
        if self.is_guest:
            return "Гость"
        return self.email.split("@")[0]

    @property
    def is_real_user(self) -> bool:
        return not self.is_guest


class OAuthIdentity(models.Model):
    """Связь с внешним провайдером (GitHub/Google)."""

    class Provider(models.TextChoices):
        GITHUB = "github", "GitHub"
        GOOGLE = "google", "Google"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="oauth_identities")
    provider = models.CharField(max_length=16, choices=Provider.choices)
    external_id = models.CharField(max_length=191)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "external_id"],
                name="uniq_oauth_provider_external",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider}:{self.external_id}"
