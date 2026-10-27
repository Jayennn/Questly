"""Application registration for the notifications bounded module."""

from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    """Register notifications without importing other bounded modules."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.notifications"
