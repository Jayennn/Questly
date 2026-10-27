"""Application registration for the wallet bounded module."""

from django.apps import AppConfig


class WalletConfig(AppConfig):
    """Register wallet without importing other bounded modules."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.wallet"
