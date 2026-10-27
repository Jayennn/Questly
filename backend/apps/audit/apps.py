"""Application registration for the audit bounded module."""

from django.apps import AppConfig


class AuditConfig(AppConfig):
    """Register audit without importing other bounded modules."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.audit"
