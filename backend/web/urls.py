"""Маршруты пользовательского интерфейса."""

from __future__ import annotations

from django.urls import path

from web import views

app_name = "web"

urlpatterns = [
    path("", views.home, name="home"),
    path("catalog/", views.catalog, name="catalog"),
    path("tasks/<slug:slug>/", views.task_detail, name="task"),
    path("tasks/<slug:slug>/run/", views.run_submission, name="run"),
    path("tasks/<slug:slug>/draft/", views.save_draft, name="draft"),
    path("submissions/<int:pk>/", views.submission_status, name="submission_status"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("profile/", views.profile, name="profile"),
    path("offline/", views.offline, name="offline"),
    path("shortcuts/", views.shortcuts, name="shortcuts"),
]
