"""Application registration for the reports bounded module."""

from django.apps import AppConfig


class ReportsConfig(AppConfig):
    """Register reports without importing other bounded modules."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.reports"
