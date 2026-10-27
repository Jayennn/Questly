"""Application registration for the escrow bounded module."""

from django.apps import AppConfig


class EscrowConfig(AppConfig):
    """Register escrow without importing other bounded modules."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.escrow"
