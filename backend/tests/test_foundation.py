"""Django foundation checks for the bounded modules and framework defaults."""

from django.apps import apps
from django.conf import settings
from django.test import Client

EXPECTED_MODULES = (
    "accounts",
    "wallet",
    "escrow",
    "quests",
    "chat",
    "gamification",
    "ratings",
    "reports",
    "notifications",
    "audit",
)


def test_ten_bounded_modules_are_registered() -> None:
    """Each bounded module is installed under its stable namespace."""
    for module in EXPECTED_MODULES:
        assert apps.is_installed(f"apps.{module}")


def test_django_admin_is_not_installed() -> None:
    """The React SPA is the only Admin interface; Django Admin is absent."""
    assert not apps.is_installed("django.contrib.admin")


def test_django_admin_route_is_not_mounted(client: Client) -> None:
    """The former Django Admin path uses the API's JSON 404 envelope."""
    response = client.get("/admin/")

    assert response.status_code == 404
    assert response["Content-Type"].startswith("application/json")
    assert response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_api_uses_jwt_authentication() -> None:
    """Verify DRF uses session-aware JWT authentication on every request."""
    from rest_framework_simplejwt.authentication import JWTAuthentication

    from apps.accounts.permissions import SessionAwareJWTAuthentication

    configured = settings.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"]
    assert configured == ("apps.accounts.permissions.SessionAwareJWTAuthentication",)
    assert issubclass(SessionAwareJWTAuthentication, JWTAuthentication)


def test_database_and_time_handling_match_the_stack() -> None:
    """The default database uses PostGIS and Django handles timezone-aware values."""
    assert settings.DATABASES["default"]["ENGINE"] == "django.contrib.gis.db.backends.postgis"
    assert settings.USE_TZ is True


def test_locked_operational_values_have_approved_defaults() -> None:
    """Verify grace period, auto-release, and KTP retention default settings."""
    assert settings.ASSIGNMENT_START_GRACE_HOURS == 2
    assert settings.AUTO_RELEASE_ENABLED is True
    assert settings.AUTO_RELEASE_HOURS == 24
    assert settings.KTP_RETENTION_POLICY == "retain_after_decision"
