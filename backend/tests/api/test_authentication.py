"""Tests for user registration, login, token refresh, and session logout."""

import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

import bcrypt
import pytest
from django.core.cache import cache
from django.db import IntegrityError, close_old_connections, transaction
from django.test import Client
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.accounts import services
from apps.accounts.models import RotatedRefreshToken, Session, User
from apps.audit.models import AuditLog
from apps.wallet.ledger import AccountType, account_balance
from apps.wallet.models import LedgerAccount, Wallet


def register_payload(**overrides: Any) -> dict[str, Any]:
    """Build a valid registration request payload with optional field overrides."""
    payload: dict[str, Any] = {
        "email": "New.User@example.com",
        "phone_number": "+6281234567890",
        "password": "campus123",
        "full_name": "New User",
    }
    payload.update(overrides)
    return payload


def register(client: Client, **overrides: Any) -> Any:
    """POST a registration payload to the registration endpoint."""
    return client.post(
        "/api/auth/register",
        register_payload(**overrides),
        content_type="application/json",
    )


def detail_fields(body: dict[str, Any]) -> set[str]:
    """Return the set of field names reported in a validation error envelope."""
    return {detail["field"] for detail in body["error"]["details"]}


@pytest.fixture(autouse=True)
def clear_throttle_state() -> None:
    """Clear the cache before each test to reset login rate-limit counters."""
    cache.clear()


@pytest.mark.django_db
def test_registration_returns_account_and_tokens(client: Client) -> None:
    """Verify that registration creates an active unverified user and returns tokens."""
    response = register(client)

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "new.user@example.com"
    assert body["user"]["verification_status"] == "unverified"
    assert body["user"]["account_status"] == "active"
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 3600
    assert "password" not in body["user"]


@pytest.mark.django_db
def test_registration_reports_every_invalid_field_in_one_response(
    client: Client,
) -> None:
    """Verify that registration reports all invalid fields in one error response."""
    response = register(
        client,
        email="not-an-email",
        phone_number="0812345678",
        password="short",
        full_name="   ",
    )

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert {"email", "phone_number", "password", "full_name"} <= detail_fields(body)


@pytest.mark.django_db
def test_registration_enforces_the_password_byte_boundary(client: Client) -> None:
    """Verify that registration rejects passwords exceeding the 72-byte bcrypt limit."""
    multibyte = register(client, password="a1" + "é" * 40)
    too_long = register(client, password="a1" + "x" * 71)

    assert multibyte.status_code == 400
    assert "password" in detail_fields(multibyte.json())
    assert too_long.status_code == 400
    assert "password" in detail_fields(too_long.json())


@pytest.mark.django_db
def test_registration_requires_a_letter_and_a_digit(client: Client) -> None:
    """Verify that registration requires passwords with both a letter and a digit."""
    letters_only = register(client, password="abcdefghij")
    digits_only = register(client, password="1234567890")

    assert letters_only.status_code == 400
    assert "password" in detail_fields(letters_only.json())
    assert digits_only.status_code == 400
    assert "password" in detail_fields(digits_only.json())


@pytest.mark.django_db
def test_registration_rejects_a_duplicate_email_regardless_of_case(
    client: Client,
) -> None:
    """Verify that registration rejects a duplicate email address case-insensitively."""
    assert register(client).status_code == 201

    response = register(client, email="NEW.USER@EXAMPLE.COM", phone_number="+628999999999")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"


@pytest.mark.django_db
def test_registration_rejects_a_duplicate_phone_number(client: Client) -> None:
    """Verify that registration rejects a phone number owned by another user."""
    assert register(client).status_code == 201

    response = register(client, email="other@example.com")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PHONE_ALREADY_REGISTERED"


@pytest.mark.django_db
def test_registration_creates_the_wallet_identity_row_without_a_balance(
    client: Client,
) -> None:
    """Verify that registration creates a wallet row with zero derived balances."""
    response = register(client)

    assert response.status_code == 201
    user = User.objects.get()
    wallet = Wallet.objects.get(user=user)
    assert Session.objects.filter(user=user).count() == 1
    field_names = {field.name for field in Wallet._meta.get_fields()}
    assert "balance" not in field_names
    assert "available_balance" not in field_names

    body = response.json()
    assert body["wallet"]["id"] == str(wallet.id)
    assert body["wallet"]["currency"] == "IDR"
    assert body["wallet"]["available_balance"] == 0
    assert body["wallet"]["held_balance"] == 0
    assert body["wallet"]["ledger_range"] == {
        "from_seq": None,
        "to_seq": None,
        "entry_count": 0,
    }


@pytest.mark.django_db
def test_registration_creates_the_users_available_ledger_account(
    client: Client,
) -> None:
    """Verify that registration creates the user's available ledger account.

    A user whose ledger account is missing cannot be credited by a top-up, so the
    row is part of registration rather than something the first payment creates.
    """
    assert register(client).status_code == 201

    user = User.objects.get()
    account = LedgerAccount.objects.get(code=f"USER_AVAILABLE:{user.id}")

    assert account.account_type == AccountType.USER_AVAILABLE
    assert account.user_id == user.id
    assert account_balance(account) == 0


@pytest.mark.django_db
def test_password_is_stored_with_bcrypt_and_twelve_rounds(client: Client) -> None:
    """Verify that user passwords use bcrypt_sha256 with twelve work rounds."""
    assert register(client).status_code == 201

    stored = User.objects.get().password

    match = re.match(r"^bcrypt_sha256\$\$(2[aby])\$(\d{2})\$", stored)
    assert match is not None, stored[:20]
    assert match.group(2) == "12"


@pytest.mark.django_db
def test_tokens_carry_the_claims_the_contract_names(client: Client) -> None:
    """Verify that access and refresh tokens carry their required JWT claims."""
    body = register(client).json()
    user = User.objects.get()
    session = Session.objects.get(user=user)

    access = AccessToken(body["access_token"])
    assert access["sub"] == str(user.id)
    assert access["sid"] == str(session.id)
    assert access["role"] == "user"
    assert access["account_status"] == "active"
    assert {"iat", "exp", "jti"} <= set(access.payload)

    refresh = RefreshToken(body["refresh_token"])
    assert refresh["sub"] == str(user.id)
    assert refresh["sid"] == str(session.id)
    assert {"exp", "jti"} <= set(refresh.payload)
    assert "account_status" not in refresh.payload
    assert "role" not in refresh.payload


def login(client: Client, email: str = "new.user@example.com", password: str = "campus123") -> Any:
    """POST login credentials to the login endpoint."""
    return client.post(
        "/api/auth/login",
        {"email": email, "password": password},
        content_type="application/json",
    )


@pytest.mark.django_db
def test_login_returns_the_user_variant_with_a_new_session(client: Client) -> None:
    """Verify that user login creates a new session and returns the user payload."""
    assert register(client).status_code == 201

    response = login(client, email="NEW.USER@EXAMPLE.COM")

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == "new.user@example.com"
    assert body["wallet_available_balance"] == 0
    assert body["wallet_ledger_range"] == {
        "from_seq": None,
        "to_seq": None,
        "entry_count": 0,
    }
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 3600
    assert "admin" not in body
    assert Session.objects.count() == 2


@pytest.mark.django_db
def test_login_does_not_reveal_whether_the_email_or_the_password_was_wrong(
    client: Client,
) -> None:
    """Verify that unknown emails and wrong passwords return INVALID_CREDENTIALS."""
    assert register(client).status_code == 201

    unknown = login(client, email="nobody@example.com")
    wrong_password = login(client, password="wrong123")

    assert unknown.status_code == 401
    assert wrong_password.status_code == 401
    assert unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert wrong_password.json()["error"]["code"] == "INVALID_CREDENTIALS"


@pytest.mark.django_db
def test_login_refuses_a_banned_account(client: Client) -> None:
    """Verify that a banned account is refused at login with ACCOUNT_BANNED."""
    assert register(client).status_code == 201
    User.objects.update(account_status="banned")

    response = login(client)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_BANNED"


@pytest.mark.django_db
def test_a_suspended_account_can_still_log_in(client: Client) -> None:
    """Verify that a suspended user can still log in and see their suspended status."""
    assert register(client).status_code == 201
    User.objects.update(account_status="suspended")

    response = login(client)

    assert response.status_code == 200
    assert response.json()["user"]["account_status"] == "suspended"


@pytest.mark.django_db
def test_five_consecutive_failures_rate_limit_the_identifier(client: Client) -> None:
    """Verify that five consecutive failed logins rate-limit the email address."""
    assert register(client).status_code == 201

    for _ in range(5):
        assert login(client, password="wrong123").status_code == 401

    blocked = login(client)

    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert blocked.headers["Retry-After"] == "900"


@pytest.mark.django_db
def test_a_successful_login_resets_the_failure_counter(client: Client) -> None:
    """Verify that a successful login resets the consecutive failure counter."""
    assert register(client).status_code == 201

    for _ in range(4):
        assert login(client, password="wrong123").status_code == 401
    assert login(client).status_code == 200
    for _ in range(4):
        assert login(client, password="wrong123").status_code == 401

    assert login(client).status_code == 200


@pytest.mark.django_db
def test_admin_login_returns_the_distinct_admin_variant(client: Client) -> None:
    """Verify that admin login returns the admin block without user or wallet fields."""
    User.objects.create_user(
        email="admin@example.com",
        phone_number="+6281234501111",
        full_name="Admin Sari",
        password="admin12345",
        role="admin",
    )

    response = login(client, email="admin@example.com", password="admin12345")

    assert response.status_code == 200
    body = response.json()
    assert body["admin"] == {
        "id": str(User.objects.get(email="admin@example.com").id),
        "full_name": "Admin Sari",
        "role": "admin",
    }
    assert "user" not in body
    assert "wallet_available_balance" not in body
    assert body["access_token"]


def refresh(client: Client, refresh_token: str) -> Any:
    """POST a refresh token to the token refresh endpoint."""
    return client.post(
        "/api/auth/refresh",
        {"refresh_token": refresh_token},
        content_type="application/json",
    )


@pytest.mark.django_db
def test_refresh_rotates_the_refresh_token_and_keeps_the_session(
    client: Client,
) -> None:
    """Verify that refresh issues new access and refresh tokens on the same session."""
    body = register(client).json()
    session = Session.objects.get()

    response = refresh(client, body["refresh_token"])

    assert response.status_code == 200
    rotated = response.json()
    assert rotated["refresh_token"] != body["refresh_token"]
    assert rotated["access_token"] != body["access_token"]
    assert rotated["token_type"] == "Bearer"
    assert rotated["expires_in"] == 3600
    assert Session.objects.count() == 1
    session.refresh_from_db()
    assert RefreshToken(rotated["refresh_token"])["sid"] == str(session.id)


@pytest.mark.django_db
def test_replaying_a_rotated_refresh_token_revokes_the_whole_session(
    client: Client,
) -> None:
    """Verify that replaying a rotated refresh token revokes the session and audits."""
    body = register(client).json()
    rotated = refresh(client, body["refresh_token"]).json()

    replay = refresh(client, body["refresh_token"])

    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "REFRESH_REPLAY_DETECTED"
    session = Session.objects.get()
    assert session.revoked_at is not None
    audit = AuditLog.objects.get(action="session.refresh_replay")
    # The audit `object_type` catalogue has no `session` value, so the session id is
    # recorded in metadata rather than in the object slot.
    assert audit.object_type is None
    assert audit.metadata["session_id"] == str(session.id)
    assert audit.actor_id == session.user_id

    after_revocation = refresh(client, rotated["refresh_token"])
    assert after_revocation.status_code == 401
    assert after_revocation.json()["error"]["code"] == "TOKEN_REVOKED"


@pytest.mark.django_db
def test_refresh_refuses_a_revoked_session(client: Client) -> None:
    """Verify that refreshing a token for a revoked session fails with TOKEN_REVOKED."""
    body = register(client).json()
    Session.objects.update(revoked_at=timezone.now())

    response = refresh(client, body["refresh_token"])

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_REVOKED"


@pytest.mark.django_db
def test_refresh_refuses_an_expired_token(client: Client) -> None:
    """Verify that refreshing an expired refresh token fails with TOKEN_EXPIRED."""
    register(client)
    session = Session.objects.get()
    expired = RefreshToken()
    expired["sub"] = str(session.user_id)
    expired["sid"] = str(session.id)
    expired.set_exp(from_time=timezone.now() - timedelta(days=40), lifetime=timedelta(days=1))

    response = refresh(client, str(expired))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"


@pytest.mark.django_db
def test_refresh_refuses_a_banned_account_and_revokes_its_session(
    client: Client,
) -> None:
    """Verify that refreshing a banned user's token revokes the session with 403."""
    body = register(client).json()
    User.objects.update(account_status="banned")

    response = refresh(client, body["refresh_token"])

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_BANNED"
    assert Session.objects.get().revoked_at is not None


@pytest.mark.django_db
def test_refresh_accepts_no_credential_other_than_the_refresh_token(
    client: Client,
) -> None:
    """Verify that refresh rejects an access_token field in the request body."""
    body = register(client).json()

    response = client.post(
        "/api/auth/refresh",
        {"refresh_token": body["refresh_token"], "access_token": body["access_token"]},
        content_type="application/json",
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_refresh_requires_the_token(client: Client) -> None:
    """Verify that calling refresh with an empty body returns VALIDATION_ERROR."""
    response = client.post("/api/auth/refresh", {}, content_type="application/json")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def bearer_post(client: Client, path: str, token: str, data: Any = None) -> Any:
    """Send an authenticated JSON POST request bearing the given access token."""
    return client.post(
        path,
        data or {},
        content_type="application/json",
        headers={"Authorization": f"Bearer {token}"},
    )


@pytest.mark.django_db
def test_logout_deletes_the_session_and_both_of_its_tokens(client: Client) -> None:
    """Verify that logging out deletes the session and invalidates both tokens."""
    body = register(client).json()

    response = bearer_post(client, "/api/auth/logout", body["access_token"])

    assert response.status_code == 204
    assert Session.objects.count() == 0

    again = bearer_post(client, "/api/auth/logout", body["access_token"])
    assert again.status_code == 401
    assert again.json()["error"]["code"] == "TOKEN_REVOKED"

    assert refresh(client, body["refresh_token"]).json()["error"]["code"] == "TOKEN_REVOKED"


@pytest.mark.django_db
def test_logout_all_devices_revokes_every_session(client: Client) -> None:
    """Verify that logging out with all_devices revokes every session for the user."""
    first = register(client).json()
    second = login(client).json()
    assert Session.objects.count() == 2

    response = bearer_post(
        client, "/api/auth/logout", second["access_token"], {"all_devices": True}
    )

    assert response.status_code == 204
    assert Session.objects.count() == 0
    assert bearer_post(client, "/api/auth/logout", first["access_token"]).status_code == 401


@pytest.mark.django_db
def test_logout_requires_an_access_token(client: Client) -> None:
    """Verify that calling logout without a token returns AUTHENTICATION_REQUIRED."""
    response = client.post("/api/auth/logout", {}, content_type="application/json")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


@pytest.mark.django_db
def test_a_suspended_account_can_log_out(client: Client) -> None:
    """Verify that a suspended user can still log out and terminate their session."""
    body = register(client).json()
    User.objects.update(account_status="suspended")

    response = bearer_post(client, "/api/auth/logout", body["access_token"])

    assert response.status_code == 204
    assert Session.objects.count() == 0

    after = client.get("/api/users/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert after.status_code == 401
    assert after.json()["error"]["code"] == "TOKEN_REVOKED"


@pytest.mark.django_db
@pytest.mark.parametrize("token_field", ["access_token", "refresh_token"])
def test_logout_rejects_a_token_in_the_body(client: Client, token_field: str) -> None:
    """Verify that logout rejects access_token and refresh_token fields in the body."""
    body = register(client).json()

    response = bearer_post(
        client,
        "/api/auth/logout",
        body["access_token"],
        {token_field: body[token_field]},
    )

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert token_field in {detail["field"] for detail in error["details"]}
    assert Session.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize("token_field", ["access_token", "refresh_token"])
def test_login_rejects_a_token_in_the_body(client: Client, token_field: str) -> None:
    """Verify that login rejects access_token and refresh_token fields in the body."""
    assert register(client).status_code == 201

    response = client.post(
        "/api/auth/login",
        {
            "email": "new.user@example.com",
            "password": "campus123",
            token_field: "whatever",
        },
        content_type="application/json",
    )

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert token_field in {detail["field"] for detail in error["details"]}
    assert Session.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize("token_field", ["access_token", "refresh_token"])
def test_registration_rejects_a_token_in_the_body(client: Client, token_field: str) -> None:
    """Verify that registration rejects access_token and refresh_token in the body."""
    response = client.post(
        "/api/auth/register",
        {**register_payload(), token_field: "whatever"},
        content_type="application/json",
    )

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert token_field in {detail["field"] for detail in error["details"]}
    assert User.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize("token_field", ["access_token", "refresh_token"])
def test_profile_update_rejects_a_token_in_the_body(client: Client, token_field: str) -> None:
    """Verify that profile update rejects access_token and refresh_token in the body."""
    body = register(client).json()

    response = client.put(
        "/api/users/me",
        {token_field: body[token_field], "full_name": "Changed Name"},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {body['access_token']}",
    )

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert token_field in {detail["field"] for detail in error["details"]}
    assert User.objects.get().full_name == "New User"


@pytest.mark.django_db
def test_the_login_user_variant_carries_the_completion_rate(client: Client) -> None:
    """Verify that login user payload includes completion_rate and completed_quests."""
    assert register(client).status_code == 201

    body = login(client).json()

    assert body["user"]["completion_rate"] == 0.0
    assert body["user"]["completed_quests"] == 0


@pytest.mark.django_db
def test_an_unknown_email_still_pays_one_password_hash(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify that login with an unknown email still performs one bcrypt hash check.

    A missing account must cost the same bcrypt work as a wrong password.
    Counting hashes is deterministic; a wall-clock comparison would be flaky.
    """
    assert register(client).status_code == 201
    hashes: list[bytes] = []
    real_hashpw = bcrypt.hashpw

    def counting_hashpw(password: bytes, salt: bytes) -> bytes:
        """Record each bcrypt hash call and delegate to the real implementation."""
        hashes.append(password)
        return real_hashpw(password, salt)

    monkeypatch.setattr(bcrypt, "hashpw", counting_hashpw)

    unknown = login(client, email="nobody@example.com")
    unknown_path_hashes = len(hashes)
    hashes.clear()
    wrong_password = login(client, password="wrong123")

    assert unknown.status_code == 401
    assert wrong_password.status_code == 401
    assert unknown_path_hashes == 1
    assert len(hashes) == 1


class RecordingCache:
    """A cache that records every whole-key write.

    A read-modify-write (`get` then `set`) loses a concurrent increment; `add`
    seeds and `incr` bumps without ever overwriting the counter.
    """

    def __init__(self) -> None:
        """Initialize an empty in-memory store and overwrite log."""
        self.store: dict[str, int] = {}
        self.overwrites: list[str] = []

    def add(self, key: str, value: int, timeout: int | None = None) -> bool:
        """Insert a key only if it does not already exist in the cache."""
        if key in self.store:
            return False
        self.store[key] = value
        return True

    def incr(self, key: str) -> int:
        """Atomically increment an existing integer key in the cache."""
        if key not in self.store:
            raise ValueError(key)
        self.store[key] += 1
        return self.store[key]

    def get(self, key: str, default: Any = None) -> Any:
        """Retrieve a cached value by key or return the default."""
        return self.store.get(key, default)

    def set(self, key: str, value: int, timeout: int | None = None) -> None:
        """Record a full-key overwrite and store the value."""
        self.overwrites.append(key)
        self.store[key] = value

    def delete(self, key: str) -> None:
        """Remove a key from the cache if present."""
        self.store.pop(key, None)


@pytest.mark.django_db
def test_recording_a_failure_never_overwrites_the_counter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify that login failure tracking increments atomically without overwriting."""
    recording = RecordingCache()
    monkeypatch.setattr(services, "cache", recording)

    for _ in range(3):
        services._record_failure("Counter@Example.com")

    assert recording.overwrites == []
    assert recording.store[services._failure_key("counter@example.com")] == 3


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_refreshes_let_exactly_one_win() -> None:
    """Verify that concurrent refresh requests with the same token let only one win.

    Two requests present the same refresh token at the same instant. Exactly one
    may rotate; the other is a replay and the session is revoked. Without the
    row lock and the jti compare-and-swap both requests read the same
    `refresh_jti`, both write, both return a valid pair, and a stolen token keeps
    working forever while the victim only ever sees TOKEN_REVOKED.
    """
    body = register(Client()).json()
    presented = body["refresh_token"]
    barrier = threading.Barrier(2, timeout=10)

    def attempt() -> tuple[int, str | None]:
        """Synchronize at the barrier and submit the shared refresh token."""
        close_old_connections()
        try:
            barrier.wait()
            response = refresh(Client(), presented)
            try:
                code: str | None = response.json()["error"]["code"]
            except (ValueError, KeyError):
                code = None
            return response.status_code, code
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(attempt) for _ in range(2)]
        outcomes = [future.result(timeout=30) for future in futures]

    assert sorted(status for status, _ in outcomes) == [200, 401], outcomes
    refusals = [code for status, code in outcomes if status == 401]
    assert refusals == ["REFRESH_REPLAY_DETECTED"], outcomes
    assert Session.objects.get().revoked_at is not None


@pytest.mark.django_db
def test_a_rotation_is_recorded_as_one_row_per_retired_jti(client: Client) -> None:
    """Retired jtis are rows with a unique (session, jti) key, not a JSON list.

    The uniqueness is what makes replay detection a database fact instead of a
    scan of a list that grows with every refresh.
    """
    body = register(client).json()
    retired = str(RefreshToken(body["refresh_token"])["jti"])
    session = Session.objects.get()

    assert refresh(client, body["refresh_token"]).status_code == 200

    assert RotatedRefreshToken.objects.filter(session=session, jti=retired).count() == 1
    with pytest.raises(IntegrityError), transaction.atomic():
        RotatedRefreshToken.objects.create(session=session, jti=retired)


@pytest.mark.django_db
def test_rotation_prunes_records_no_token_can_still_name(client: Client) -> None:
    """A retired jti older than the refresh lifetime can never be presented."""
    body = register(client).json()
    session = Session.objects.get()
    stale = RotatedRefreshToken.objects.create(session=session, jti="stale-jti")
    RotatedRefreshToken.objects.filter(id=stale.id).update(
        rotated_at=timezone.now() - timedelta(days=40)
    )

    assert refresh(client, body["refresh_token"]).status_code == 200

    assert not RotatedRefreshToken.objects.filter(id=stale.id).exists()


@pytest.mark.django_db
def test_a_padded_email_is_stored_stripped() -> None:
    """Lowercasing without stripping lets ' a@b.com ' bypass the unique index.

    `create_user` normalises, but a model saved directly (admin, a fixture, an
    import) reaches `save()` with the padding intact.
    """
    user = User(
        email="  Padded@Example.com  ",
        phone_number="+" + "62" + "812" + "345" + "0010",
        full_name="Padded User",
    )
    user.set_password("campus123")

    user.save()

    stored = User.objects.get(id=user.id)

    assert stored.email == "padded@example.com"


@pytest.mark.django_db
def test_a_client_supplied_request_id_is_bounded(client: Client) -> None:
    """Echoing it verbatim lets a caller inject arbitrary text into every log."""
    accepted = client.get("/api/users/me", headers={"X-Request-Id": "abc-123"})
    oversized = client.get("/api/users/me", headers={"X-Request-Id": "x" * 400})
    hostile = client.get("/api/users/me", headers={"X-Request-Id": "a b\nc"})

    assert accepted.json()["error"]["request_id"] == "abc-123"
    replaced = oversized.json()["error"]["request_id"]
    assert replaced != "x" * 400
    assert len(replaced) <= 64
    assert hostile.json()["error"]["request_id"] != "a b\nc"
