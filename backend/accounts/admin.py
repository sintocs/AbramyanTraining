from __future__ import annotations

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from accounts.models import OAuthIdentity, User


@admin.register(User)
class UserAdmin(BaseUserAdmin[User]):
    ordering = ("-date_joined",)
    list_display = ("email", "display_name", "is_guest", "is_staff", "date_joined")
    list_filter = ("is_guest", "is_staff", "is_superuser", "is_active")
    search_fields = ("email", "display_name")
    readonly_fields = ("date_joined", "last_login")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Профиль", {"fields": ("display_name", "locale", "daily_goal", "avatar_url")}),
        ("Права", {"fields": ("is_active", "is_staff", "is_superuser", "is_guest")}),
        ("Даты", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "display_name", "password1", "password2"),
            },
        ),
    )


@admin.register(OAuthIdentity)
class OAuthIdentityAdmin(admin.ModelAdmin[OAuthIdentity]):
    list_display = ("user", "provider", "external_id", "created_at")
    list_filter = ("provider",)
    search_fields = ("user__email", "external_id")
