"""Регистрация, вход, выход, OAuth."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView, LogoutView
from django.http import HttpRequest, HttpResponse, HttpResponseBase
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_GET
from web.i18n import tr

from accounts import oauth
from accounts.forms import EmailAuthenticationForm, RegistrationForm
from accounts.services import merge_guest_into


class TrainerLoginView(LoginView):
    """Гость уже аутентифицирован, поэтому не редиректим его с формы входа."""

    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = False

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponseBase:
        if request.user.is_authenticated and not getattr(request.user, "is_guest", False):
            return redirect(self.get_success_url())
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form: Any) -> HttpResponse:
        guest = self.request.user if self.request.user.is_authenticated else None
        if guest is not None and guest.is_guest:
            merge_guest_into(guest, form.get_user())
        return super().form_valid(form)


class TrainerLogoutView(LogoutView):
    next_page = reverse_lazy("web:home")  # type: ignore[assignment]


def register(request: HttpRequest) -> HttpResponse:
    lang = (getattr(request, "LANGUAGE_CODE", None) or "ru")[:2]
    if request.user.is_authenticated and not request.user.is_guest:
        return redirect("web:dashboard")

    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            guest = (
                request.user if request.user.is_authenticated and request.user.is_guest else None
            )
            user = form.save()
            if guest is not None:
                merge_guest_into(guest, user)
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, tr("auth.saved", lang))
            return redirect("web:dashboard")
    else:
        form = RegistrationForm()
    return render(request, "accounts/register.html", {"form": form, "lang": lang})


@require_GET
def oauth_start(request: HttpRequest, provider: str) -> HttpResponse:
    return oauth.start(request, provider)


@require_GET
def oauth_callback(request: HttpRequest, provider: str) -> HttpResponse:
    return oauth.callback(request, provider)
