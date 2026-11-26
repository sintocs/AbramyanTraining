"""Формы аккаунта."""

from __future__ import annotations

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from web.i18n import tr

from accounts.models import User


class EmailAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(
        label=tr("auth.email", "ru"),
        widget=forms.EmailInput(
            attrs={"autocomplete": "email", "autofocus": True, "class": "input"},
        ),
    )
    password = forms.CharField(
        label=tr("auth.password", "ru"),
        strip=False,
        widget=forms.PasswordInput(
            attrs={"autocomplete": "current-password", "class": "input"},
        ),
    )


class RegistrationForm(forms.ModelForm[User]):
    password1 = forms.CharField(
        label=tr("auth.password", "ru"),
        strip=False,
        widget=forms.PasswordInput(
            attrs={"autocomplete": "new-password", "class": "input"},
        ),
        help_text=tr("auth.password_hint", "ru"),
    )
    password2 = forms.CharField(
        label=tr("auth.password_repeat", "ru"),
        strip=False,
        widget=forms.PasswordInput(
            attrs={"autocomplete": "new-password", "class": "input"},
        ),
    )

    class Meta:
        model = User
        fields = ["email", "display_name"]
        widgets = {
            "email": forms.EmailInput(
                attrs={"autocomplete": "email", "autofocus": True, "class": "input"},
            ),
            "display_name": forms.TextInput(
                attrs={"autocomplete": "nickname", "class": "input"},
            ),
        }

    def clean_email(self) -> str:
        email = str(self.cleaned_data["email"]).lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(tr("auth.email_taken", "ru"))
        return email

    def clean(self) -> dict[str, object]:
        cleaned = super().clean() or {}
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", tr("auth.password_mismatch", "ru"))
        return cleaned

    def save(self, commit: bool = True) -> User:
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user
