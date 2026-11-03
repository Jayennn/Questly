"""Application registration for the accounts bounded module."""

from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Register accounts without importing other bounded modules."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"

    def ready(self) -> None:
        """Register OpenAPI documentation extensions for accounts endpoints."""
        import apps.accounts.openapi  # noqa: F401
