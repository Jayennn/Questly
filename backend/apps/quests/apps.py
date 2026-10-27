"""Application registration for the quests bounded module."""

from django.apps import AppConfig


class QuestsConfig(AppConfig):
    """Register quests without importing other bounded modules."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.quests"
