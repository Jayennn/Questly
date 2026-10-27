"""Application registration for the gamification bounded module."""

from django.apps import AppConfig


class GamificationConfig(AppConfig):
    """Register gamification without importing other bounded modules."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.gamification"
