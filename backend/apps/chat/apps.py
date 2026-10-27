"""Application registration for the chat bounded module."""

from django.apps import AppConfig


class ChatConfig(AppConfig):
    """Register chat without importing other bounded modules."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.chat"
