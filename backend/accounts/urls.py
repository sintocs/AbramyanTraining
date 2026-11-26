from __future__ import annotations

from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.TrainerLoginView.as_view(), name="login"),
    path("logout/", views.TrainerLogoutView.as_view(), name="logout"),
    path("register/", views.register, name="register"),
    path("oauth/<str:provider>/start/", views.oauth_start, name="oauth_start"),
    path("oauth/<str:provider>/callback/", views.oauth_callback, name="oauth_callback"),
]
