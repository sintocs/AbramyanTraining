"""Карта сайта: разделы каталога и опубликованные задачи."""

from __future__ import annotations

from datetime import datetime

from content.models import Task
from django.contrib.sitemaps import Sitemap


class TaskSitemap(Sitemap[Task]):
    changefreq = "weekly"
    priority = 0.7

    def items(self) -> list[Task]:
        return list(Task.objects.published().select_related("section"))

    def lastmod(self, obj: Task) -> datetime:
        return obj.updated_at
