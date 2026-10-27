"""Application registration for the ratings bounded module."""

from django.apps import AppConfig


class RatingsConfig(AppConfig):
    """Register ratings without importing other bounded modules."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.ratings"
