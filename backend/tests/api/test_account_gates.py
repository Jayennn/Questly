"""Tests for the centralized account gate and private/public profile endpoints.

Covers authorization evaluation order, account status and verification capability
enforcement, and profile retrieval and update invariants.
"""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import IntegrityError
from django.test import Client, override_settings
from django.urls import path
from django.utils import timezone
from rest_framework.exceptions import APIException
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.accounts import services
from apps.accounts.exceptions import ApiError
from apps.accounts.models import Session, User
from apps.accounts.permissions import (
    AccountGate,
    Capability,
    capability_for,
    enforce_capability,
)
from tests.factories import make_admin, make_user

MATRIX: list[tuple[str, str, Capability, str | None]] = [
    # account_status, verification_status, capability, expected error code
    ("active", "unverified", Capability.READ, None),
    ("suspended", "verified", Capability.READ, None),
    ("active", "unverified", Capability.SESSION, None),
    ("suspended", "verified", Capability.SESSION, None),
    ("active", "unverified", Capability.PROFILE_WRITE, None),
    ("suspended", "unverified", Capability.PROFILE_WRITE, None),
    ("suspended", "verified", Capability.REPORT, None),
    ("active", "unverified", Capability.WRITE, None),
    ("suspended", "verified", Capability.WRITE, "ACCOUNT_SUSPENDED"),
    ("suspended", "verified", Capability.MONEY, "ACCOUNT_SUSPENDED"),
    ("suspended", "unverified", Capability.WORK, "ACCOUNT_SUSPENDED"),
    ("active", "unverified", Capability.MONEY, "ACCOUNT_NOT_VERIFIED"),
    ("active", "pending_review", Capability.WORK, "ACCOUNT_NOT_VERIFIED"),
    ("active", "rejected", Capability.MONEY, "ACCOUNT_NOT_VERIFIED"),
    ("active", "verified", Capability.MONEY, None),
    ("active", "verified", Capability.WORK, None),
    ("banned", "verified", Capability.READ, "SESSION_TERMINATED"),
]


def register(client: Client, **overrides: Any) -> dict[str, Any]:
    """Register a default test user via HTTP and return the parsed response body."""
    payload: dict[str, Any] = {
        "email": "gate.user@example.com",
        "phone_number": "+628123450002",
        "password": "campus123",
        "full_name": "Gate User",
    }
    payload.update(overrides)
    response = client.post("/api/auth/register", payload, content_type="application/json")
    assert response.status_code == 201
    body: dict[str, Any] = response.json()
    return body


def get_with_token(client: Client, path: str, token: str) -> Any:
    """Send an authenticated GET request bearing the given access token."""
    return client.get(path, headers={"Authorization": f"Bearer {token}"})


def put_with_token(client: Client, path: str, token: str, data: Any) -> Any:
    """Send an authenticated JSON PUT request bearing the given access token."""
    return client.put(
        path,
        data,
        content_type="application/json",
        headers={"Authorization": f"Bearer {token}"},
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("account_status", "verification_status", "capability", "expected_code"), MATRIX
)
def test_the_gate_matrix(
    account_status: str,
    verification_status: str,
    capability: Capability,
    expected_code: str | None,
) -> None:
    """Verify that enforce_capability permits or refuses each status and capability."""
    user = make_user(account_status=account_status, verification_status=verification_status)

    if expected_code is None:
        enforce_capability(user, capability)
        return

    with pytest.raises(APIException) as raised:
        enforce_capability(user, capability)

    error = cast(Any, raised.value)
    assert error.code == expected_code
    assert error.status_code == (401 if expected_code == "SESSION_TERMINATED" else 403)


@pytest.mark.django_db
def test_get_my_profile_returns_the_private_account(client: Client) -> None:
    """Verify that the caller's own profile returns private fields without password."""
    body = register(client)

    response = get_with_token(client, "/api/users/me", body["access_token"])

    assert response.status_code == 200
    profile = response.json()
    assert profile["id"] == body["user"]["id"]
    assert profile["email"] == "gate.user@example.com"
    assert profile["full_name"] == "Gate User"
    assert profile["photo_url"] is None
    assert profile["account_status"] == "active"
    assert profile["verification_status"] == "unverified"
    assert profile["level"] == 1
    assert profile["xp"] == 0
    assert profile["trust_score"] == 0.0
    assert profile["created_at"]
    assert "password" not in profile


@pytest.mark.django_db
def test_update_my_profile_changes_name_and_phone(client: Client) -> None:
    """Verify that updating a profile persists a new full name and phone number."""
    body = register(client)

    response = put_with_token(
        client,
        "/api/users/me",
        body["access_token"],
        {"full_name": "Renamed User", "phone_number": "+628123450003"},
    )

    assert response.status_code == 200
    profile = response.json()
    assert profile["full_name"] == "Renamed User"
    assert profile["phone_number"] == "+628123450003"
    user = User.objects.get(id=body["user"]["id"])
    assert user.full_name == "Renamed User"
    assert user.phone_number == "+628123450003"


@pytest.mark.django_db
def test_email_is_read_only_on_profile_update(client: Client) -> None:
    """Verify that changing email on profile update is rejected as read-only."""
    body = register(client)

    response = put_with_token(
        client, "/api/users/me", body["access_token"], {"email": "moved@example.com"}
    )

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"] == [{"field": "email", "issue": "is read-only"}]


@pytest.mark.django_db
def test_profile_update_rejects_a_phone_number_owned_by_another_account(
    client: Client,
) -> None:
    """Verify that updating a profile to another user's phone number returns 409."""
    body = register(client)
    make_user(email="other@example.com", phone_number="+628123450004")

    response = put_with_token(
        client,
        "/api/users/me",
        body["access_token"],
        {"phone_number": "+628123450004"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PHONE_ALREADY_REGISTERED"


@pytest.mark.django_db
def test_profile_update_validates_the_display_name(client: Client) -> None:
    """Verify that profile updates enforce minimum trimmed length on full_name."""
    body = register(client)

    response = put_with_token(client, "/api/users/me", body["access_token"], {"full_name": " x "})

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "full_name"


@pytest.mark.django_db
def test_public_profile_hides_identifiers_and_status(client: Client) -> None:
    """Verify that another user's public profile omits contact and status fields."""
    body = register(client)
    other = make_user(email="other@example.com", phone_number="+628123450005")

    response = get_with_token(client, f"/api/users/{other.id}", body["access_token"])

    assert response.status_code == 200
    profile = response.json()
    assert profile["id"] == str(other.id)
    assert profile["full_name"] == other.full_name
    assert profile["member_since"] == other.created_at.strftime("%Y-%m-%dT%H:%M:%SZ")
    for hidden in ("email", "phone_number", "account_status", "verification_status"):
        assert hidden not in profile


@pytest.mark.django_db
def test_public_profile_answers_404_for_self_and_for_unknown_ids(
    client: Client,
) -> None:
    """Verify that the public profile route returns 404 for self and unknown UUIDs."""
    body = register(client)

    own = get_with_token(client, f"/api/users/{body['user']['id']}", body["access_token"])
    unknown = get_with_token(
        client,
        "/api/users/0f0f0f0f-0000-4000-8000-000000000000",
        body["access_token"],
    )

    assert own.status_code == 404
    assert own.json()["error"]["code"] == "RESOURCE_NOT_FOUND"
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


@pytest.mark.django_db
def test_a_malformed_profile_id_answers_in_the_error_envelope(client: Client) -> None:
    """Verify that a non-UUID profile path parameter returns a 404 error envelope."""
    body = register(client)

    response = get_with_token(client, "/api/users/not-a-uuid", body["access_token"])

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


@pytest.mark.django_db
def test_a_suspended_account_keeps_reads_and_its_own_profile_writes(
    client: Client,
) -> None:
    """Verify that a suspended user can still read and update their own profile."""
    body = register(client)
    User.objects.update(account_status="suspended")

    read = get_with_token(client, "/api/users/me", body["access_token"])
    write = put_with_token(
        client, "/api/users/me", body["access_token"], {"full_name": "Still Mine"}
    )

    assert read.status_code == 200
    assert read.json()["account_status"] == "suspended"
    assert write.status_code == 200
    assert write.json()["full_name"] == "Still Mine"


@pytest.mark.django_db
def test_a_banned_account_token_is_terminated_at_authentication(
    client: Client,
) -> None:
    """Verify that a banned account's access token fails with SESSION_TERMINATED."""
    body = register(client)
    User.objects.update(account_status="banned")

    response = get_with_token(client, "/api/users/me", body["access_token"])

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "SESSION_TERMINATED"


@pytest.mark.django_db
def test_a_deleted_session_token_is_revoked(client: Client) -> None:
    """Verify that a token whose session row was deleted fails with TOKEN_REVOKED."""
    body = register(client)
    Session.objects.all().delete()

    response = get_with_token(client, "/api/users/me", body["access_token"])

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_REVOKED"


@pytest.mark.django_db
def test_an_expired_access_token_is_reported_as_expired(client: Client) -> None:
    """Verify that an expired access token is rejected with TOKEN_EXPIRED."""
    register(client)
    session = Session.objects.get()
    expired = AccessToken()
    expired["sub"] = str(session.user_id)
    expired["sid"] = str(session.id)
    expired["role"] = "user"
    expired["account_status"] = "active"
    expired.set_exp(from_time=timezone.now() - timedelta(hours=2), lifetime=timedelta(minutes=60))

    response = get_with_token(client, "/api/users/me", str(expired))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"


@pytest.mark.django_db
def test_an_anonymous_caller_is_refused_with_the_contract_code(client: Client) -> None:
    """Verify that an unauthenticated request fails with AUTHENTICATION_REQUIRED."""
    response = client.get("/api/users/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


def test_the_gate_is_the_configured_default_permission_class() -> None:
    """Verify that AccountGate is configured as the default DRF permission class."""
    configured = list(settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"])

    assert configured == ["apps.accounts.permissions.AccountGate"]


def _patterns(urlconf: Any) -> list[Any]:
    """A URLconf module or a resolver, either way its list of patterns."""
    return list(getattr(urlconf, "url_patterns", None) or getattr(urlconf, "urlpatterns", []))


def _api_views(urlconf: Any) -> list[tuple[str, type[APIView]]]:
    """Every gate-protected API view in a URLconf, by route name."""
    found: list[tuple[str, type[APIView]]] = []
    for pattern in _patterns(urlconf):
        if hasattr(pattern, "url_patterns"):
            found.extend(_api_views(pattern))
            continue
        cls = getattr(pattern.callback, "cls", None)
        if cls is None or not issubclass(cls, APIView):
            continue
        if AccountGate not in tuple(cls.permission_classes):
            continue
        found.append((str(pattern.pattern), cls))
    return found


NON_SAFE_METHODS = ("post", "put", "patch", "delete")


def _undeclared_write_views(urlconf: Any) -> list[str]:
    """Routes that accept a write without saying what capability it needs."""
    return [
        name
        for name, cls in _api_views(urlconf)
        if any(hasattr(cls, method) for method in NON_SAFE_METHODS)
        and getattr(cls, "capability", None) is None
        and not callable(getattr(cls, "resolve_capability", None))
    ]


def test_every_non_safe_view_declares_its_capability() -> None:
    """Verify that every gate-protected mutating API view declares its capability."""
    import config.urls as root_urls

    assert _undeclared_write_views(root_urls) == []


def test_the_capability_audit_flags_a_view_that_forgot_to_declare() -> None:
    """The audit itself must fail when a write endpoint forgets, not pass blindly."""

    class ForgotToDeclare(APIView):
        """A synthetic mutating view that omits a capability declaration."""

        def post(self, request: Request) -> Response:
            """Return an empty success payload."""
            return Response({"ok": True})

    urlconf = SimpleNamespace(
        urlpatterns=[path("forgot", ForgotToDeclare.as_view(), name="forgot")]
    )

    assert _undeclared_write_views(urlconf) == ["forgot"]


def test_an_undeclared_write_fails_closed() -> None:
    """Falling back to WRITE would pass the sanction gate and skip verification.

    A future money-moving endpoint that forgot its declaration would then let an
    unverified account move money, so an undeclared write is a developer error.
    """

    class ForgotToDeclare(APIView):
        """A synthetic mutating view that omits a capability declaration."""

        def post(self, request: Request) -> Response:
            """Return an empty success payload."""
            return Response({"ok": True})

    request = SimpleNamespace(method="POST")

    with pytest.raises(ImproperlyConfigured):
        capability_for(request, ForgotToDeclare())


def test_a_read_is_still_the_default_for_a_safe_method() -> None:
    """The fail-closed rule applies to writes only; a GET is a read."""

    class ReadOnly(APIView):
        """A synthetic read-only view with no explicit capability."""

        def get(self, request: Request) -> Response:
            """Return an empty success payload."""
            return Response({"ok": True})

    request = SimpleNamespace(method="GET")

    assert capability_for(request, ReadOnly()) is Capability.READ


@pytest.mark.django_db
@override_settings(ROOT_URLCONF="tests.api.probe_urls")
def test_a_suspended_write_is_refused_end_to_end_by_the_gate(client: Client) -> None:
    """The negative half of the suspended matrix, over HTTP and through the gate.

    `/probe/write` declares no permission class, so only the configured default
    can refuse it. Removing `AccountGate` from `DEFAULT_PERMISSION_CLASSES`
    turns the refusal into a 200 and fails this test.
    """
    body = register(client)

    def write() -> Any:
        """Issue an authenticated POST request to the write probe endpoint."""
        return client.post(
            "/probe/write",
            {},
            content_type="application/json",
            headers={"Authorization": f"Bearer {body['access_token']}"},
        )

    allowed = write()
    User.objects.update(account_status="suspended")
    refused = write()

    assert allowed.status_code == 200
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "ACCOUNT_SUSPENDED"


@pytest.mark.django_db
def test_the_error_envelope_has_exactly_the_contract_keys(client: Client) -> None:
    """Verify that error responses contain only the error object and its four keys."""
    body = register(client)

    response = put_with_token(client, "/api/users/me", body["access_token"], {"full_name": " x "})
    anonymous = client.get("/api/users/me")

    assert response.status_code == 400
    envelope = response.json()
    assert set(envelope) == {"error"}
    error = envelope["error"]
    assert set(error) == {"code", "message", "details", "request_id"}
    assert error["code"] == "VALIDATION_ERROR"
    assert isinstance(error["message"], str) and error["message"].strip()
    assert isinstance(error["details"], list) and error["details"]
    assert isinstance(error["request_id"], str) and error["request_id"].strip()

    assert anonymous.status_code == 401
    assert set(anonymous.json()["error"]) == {
        "code",
        "message",
        "details",
        "request_id",
    }
    assert anonymous.json()["error"]["request_id"].strip()


E11_FIELDS = {
    "id",
    "email",
    "phone_number",
    "full_name",
    "photo_url",
    "account_status",
    "verification_status",
    "level",
    "xp",
    "xp_to_next_level",
    "trust_score",
    "completion_rate",
    "completed_quests",
    "cancelled_after_approval",
    "badges",
    "created_at",
}

E13_FIELDS = {
    "id",
    "full_name",
    "photo_url",
    "level",
    "trust_score",
    "completion_rate",
    "completed_quests",
    "badges",
    "member_since",
}


@pytest.mark.django_db
def test_my_profile_returns_exactly_the_e11_fields(client: Client) -> None:
    """Verify that the private profile endpoint returns the expected fields."""
    body = register(client)

    response = get_with_token(client, "/api/users/me", body["access_token"])

    assert response.status_code == 200
    profile = response.json()
    assert set(profile) == E11_FIELDS
    assert profile["xp_to_next_level"] == 30
    assert profile["completion_rate"] == 0.0
    assert profile["completed_quests"] == 0
    assert profile["cancelled_after_approval"] == 0
    assert profile["badges"] == []


@pytest.mark.django_db
def test_the_public_profile_returns_exactly_the_e13_fields(client: Client) -> None:
    """Verify that the public profile exposes gamification and hides private data."""
    body = register(client)
    other = make_user(email="other@example.com", phone_number="+628123450007")

    response = get_with_token(client, f"/api/users/{other.id}", body["access_token"])

    assert response.status_code == 200
    profile = response.json()
    assert set(profile) == E13_FIELDS
    assert profile["completion_rate"] == 0.0
    assert profile["completed_quests"] == 0
    assert profile["badges"] == []
    for hidden in (
        "email",
        "phone_number",
        "account_status",
        "verification_status",
        "wallet",
        "wallet_available_balance",
        "wallet_ledger_range",
        "location",
        "latitude",
        "longitude",
    ):
        assert hidden not in profile


def login(client: Client, email: str, password: str) -> dict[str, Any]:
    """Log in with the given credentials and return the parsed response body."""
    response = client.post(
        "/api/auth/login",
        {"email": email, "password": password},
        content_type="application/json",
    )
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


@pytest.mark.django_db
def test_an_admin_token_cannot_call_user_endpoints(client: Client) -> None:
    """Verify that an admin token is rejected with FORBIDDEN_ROLE on user endpoints."""
    other = make_user(email="other@example.com", phone_number="+628123450008")
    make_admin()
    admin = login(client, "admin@example.com", "admin12345")
    user = register(client)

    me = get_with_token(client, "/api/users/me", admin["access_token"])
    public = get_with_token(client, f"/api/users/{other.id}", admin["access_token"])
    ordinary = get_with_token(client, "/api/users/me", user["access_token"])

    assert me.status_code == 403
    assert me.json()["error"]["code"] == "FORBIDDEN_ROLE"
    assert public.status_code == 403
    assert public.json()["error"]["code"] == "FORBIDDEN_ROLE"
    assert ordinary.status_code == 200
    assert ordinary.json()["email"] == "gate.user@example.com"


@pytest.mark.django_db
def test_an_admin_token_can_still_log_out(client: Client) -> None:
    """Verify that an admin principal can log out via the session logout endpoint."""
    make_admin()
    admin = login(client, "admin@example.com", "admin12345")

    response = client.post(
        "/api/auth/logout",
        {},
        content_type="application/json",
        headers={"Authorization": f"Bearer {admin['access_token']}"},
    )

    assert response.status_code == 204
    assert Session.objects.count() == 0


@pytest.mark.django_db
def test_profile_update_reports_every_invalid_field_in_one_response(
    client: Client,
) -> None:
    """Verify that profile update reports all invalid fields in a single response."""
    body = register(client)

    response = put_with_token(
        client,
        "/api/users/me",
        body["access_token"],
        {"email": "moved@example.com", "full_name": " x "},
    )

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    fields = {detail["field"] for detail in error["details"]}
    assert {"email", "full_name"} <= fields
    for detail in error["details"]:
        assert set(detail) == {"field", "issue"}
        assert detail["issue"]
    issues = {detail["field"]: detail["issue"] for detail in error["details"]}
    assert issues["email"] == "is read-only"
    assert "2 characters" in issues["full_name"]


@pytest.mark.django_db
def test_a_token_with_a_non_uuid_sid_is_refused_in_the_envelope() -> None:
    """A correctly signed token can still carry a malformed `sid`.

    Passing it straight into `filter(id=...)` raises Django's ValidationError
    out of the view, which answers HTML 500 with no envelope instead of a 401.
    """
    register(Client())
    session = Session.objects.get()
    forged = AccessToken()
    forged["sub"] = str(session.user_id)
    forged["sid"] = "not-a-uuid"
    forged["role"] = "user"
    forged["account_status"] = "active"

    response = Client(raise_request_exception=False).get(
        "/api/users/me", headers={"Authorization": f"Bearer {forged}"}
    )

    assert response.status_code == 401, response.content[:200]
    assert response.json()["error"]["code"] == "TOKEN_REVOKED"


@pytest.mark.django_db
def test_a_refresh_token_with_a_non_uuid_sid_is_refused_in_the_envelope() -> None:
    """The refresh endpoint parses `sid` too, and must not answer 500 either."""
    body = register(Client())
    session = Session.objects.get()
    forged = RefreshToken()
    forged["sub"] = str(session.user_id)
    forged["sid"] = "not-a-uuid"

    response = Client(raise_request_exception=False).post(
        "/api/auth/refresh",
        {"refresh_token": str(forged)},
        content_type="application/json",
    )

    assert response.status_code == 401, response.content[:200]
    assert response.json()["error"]["code"] == "TOKEN_REVOKED"
    assert body["access_token"]


def test_logout_with_a_non_uuid_sid_is_a_contract_error() -> None:
    """The third call site: logout parses `sid` as well."""
    forged = RefreshToken()
    forged["sid"] = "not-a-uuid"

    with pytest.raises(ApiError) as raised:
        services.logout_session(forged)

    assert raised.value.code == "TOKEN_REVOKED"


@pytest.mark.django_db
def test_profile_update_maps_a_phone_clash_on_write_to_a_conflict(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pre-check is not the authority; the unique constraint is.

    A registration that takes the phone number between the check and the write
    must still answer 409 rather than letting IntegrityError become a 500.
    """
    body = register(client)
    other = make_user(email="other@example.com")
    # The pre-check cannot see a registration that lands between check and write.
    monkeypatch.setattr(services, "_phone_taken", lambda *args, **kwargs: False)

    def raising_save(self: User, *args: Any, **kwargs: Any) -> None:
        """Simulate a unique constraint violation on phone_number during save."""
        raise IntegrityError(
            'duplicate key value violates unique constraint "accounts_user_phone_number_key"'
        )

    monkeypatch.setattr(User, "save", raising_save)

    response = put_with_token(
        client,
        "/api/users/me",
        body["access_token"],
        {"phone_number": other.phone_number},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PHONE_ALREADY_REGISTERED"


@pytest.mark.django_db
def test_the_login_wallet_figures_match_the_wallet_object(client: Client) -> None:
    """Verify that login wallet summary fields match the registered wallet object."""
    registered = register(client)

    body = login(client, "gate.user@example.com", "campus123")

    wallet = registered["wallet"]
    assert body["wallet_available_balance"] == wallet["available_balance"]
    assert body["wallet_ledger_range"] == wallet["ledger_range"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("field", "invalid"),
    [("phone_number", "0812345678"), ("full_name", " x ")],
)
def test_the_two_profile_shapes_report_the_same_field_message(
    client: Client, field: str, invalid: str
) -> None:
    """Verify that registration and profile update report identical field errors."""
    registered = register(client)

    created = client.post(
        "/api/auth/register",
        {
            "email": "drift@example.com",
            "phone_number": "+628123457777",
            "password": "campus123",
            "full_name": "Drift User",
            field: invalid,
        },
        content_type="application/json",
    )
    updated = put_with_token(client, "/api/users/me", registered["access_token"], {field: invalid})

    def issue(response: Any) -> str:
        """Extract the validation issue message for the target field."""
        details = response.json()["error"]["details"]
        return str(next(detail["issue"] for detail in details if detail["field"] == field))

    assert created.status_code == 400
    assert updated.status_code == 400
    assert issue(created) == issue(updated)
