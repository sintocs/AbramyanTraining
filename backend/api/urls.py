from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from api import views

router = DefaultRouter()
router.register("tasks", views.TaskViewSet, basename="task")
router.register("submissions", views.SubmissionViewSet, basename="submission")

urlpatterns = [
    path("", include(router.urls)),
    path("progress/", views.ProgressView.as_view(), name="progress"),
    path("me/", views.MeView.as_view(), name="me"),
]
