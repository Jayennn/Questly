"""Tests for request idempotency, fingerprinting, replay, and claim concurrency."""

from __future__ import annotations

import threading
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from django.conf import settings
from django.db import IntegrityError, close_old_connections, connection
from django.test import Client, override_settings
from django.utils import timezone
from rest_framework.response import Response

from apps.accounts.exceptions import ApiError
from apps.accounts.idempotency import (
    IDEMPOTENCY_HEADER,
    claim_record,
    execute_idempotent,
    request_fingerprint,
)
from apps.accounts.models import IdempotencyRecord
from tests.factories import FakeRequest, make_user

CONTRACT_PATH = Path(settings.BASE_DIR).parent / "docs" / "api-contract.md"


# ---------------------------------------------------------------------------
# Idempotency invariants
# ---------------------------------------------------------------------------


def counting_action(status_code: int = 201, body: Any = None) -> tuple[Any, list[int]]:
    """Create a callable action that records each invocation and returns a Response."""
    calls: list[int] = []

    def action() -> Response:
        """Record one invocation and return the configured Response."""
        calls.append(1)
        return Response({"ok": True} if body is None else body, status=status_code)

    return action, calls


@pytest.mark.django_db
def test_the_fingerprint_is_stable_across_json_key_order() -> None:
    """Verify that request fingerprints use canonical JSON and ignore key ordering."""
    first = request_fingerprint(
        operation="quest.create",
        actor_id=UUID("0f0f0f0f-0000-4000-8000-000000000001"),
        body={"title": "Move a sofa", "tags": ["a", {"z": 1, "y": 2}]},
    )
    reordered = request_fingerprint(
        operation="quest.create",
        actor_id=UUID("0f0f0f0f-0000-4000-8000-000000000001"),
        body={"tags": ["a", {"y": 2, "z": 1}], "title": "Move a sofa"},
    )
    changed = request_fingerprint(
        operation="quest.create",
        actor_id=UUID("0f0f0f0f-0000-4000-8000-000000000001"),
        body={"title": "Move a sofa ", "tags": ["a", {"z": 1, "y": 2}]},
    )
    other_operation = request_fingerprint(
        operation="quest.apply",
        actor_id=UUID("0f0f0f0f-0000-4000-8000-000000000001"),
        body={"title": "Move a sofa", "tags": ["a", {"z": 1, "y": 2}]},
    )
    other_actor = request_fingerprint(
        operation="quest.create",
        actor_id=UUID("0f0f0f0f-0000-4000-8000-000000000002"),
        body={"title": "Move a sofa", "tags": ["a", {"z": 1, "y": 2}]},
    )

    assert first == reordered
    assert len(first) == 64
    assert changed != first
    assert other_operation != first
    assert other_actor != first


@pytest.mark.django_db
def test_a_repeated_request_replays_the_stored_response() -> None:
    """Verify that repeating an idempotent request replays the stored response."""
    actor = make_user()
    action, calls = counting_action(status_code=201, body={"id": "q-1"})
    request = FakeRequest(key="key-0001", body={"title": "Move a sofa"}, user=actor)

    first = execute_idempotent(request, "quest.create", action)
    second = execute_idempotent(request, "quest.create", action)

    assert first.status_code == 201
    assert first.data == {"id": "q-1"}
    assert "Idempotent-Replay" not in first
    assert second.status_code == 201
    assert second.data == {"id": "q-1"}
    assert second["Idempotent-Replay"] == "true"
    assert len(calls) == 1
    assert IdempotencyRecord.objects.count() == 1


@pytest.mark.django_db
def test_two_principals_using_the_same_key_never_collide() -> None:
    """Verify that idempotency keys are scoped by actor so two users never collide."""
    first_actor = make_user("first@example.com")
    second_actor = make_user("second@example.com")
    action, calls = counting_action()

    execute_idempotent(
        FakeRequest(key="shared-key", body={"a": 1}, user=first_actor),
        "wallet.topup",
        action,
    )
    execute_idempotent(
        FakeRequest(key="shared-key", body={"a": 1}, user=second_actor),
        "wallet.topup",
        action,
    )

    assert len(calls) == 2
    assert IdempotencyRecord.objects.count() == 2


@pytest.mark.django_db
def test_the_same_key_on_a_different_operation_is_a_different_record() -> None:
    """Verify that idempotency keys are scoped by operation name across endpoints."""
    actor = make_user()
    action, calls = counting_action()

    execute_idempotent(
        FakeRequest(key="key-0002", body={"a": 1}, user=actor), "quest.create", action
    )
    execute_idempotent(
        FakeRequest(key="key-0002", body={"a": 1}, user=actor), "quest.apply", action
    )

    assert len(calls) == 2
    assert IdempotencyRecord.objects.count() == 2


@pytest.mark.django_db
def test_a_reused_key_with_a_different_fingerprint_is_refused() -> None:
    """Verify that reusing a key with a different request payload returns 409."""
    actor = make_user()
    action, calls = counting_action()
    execute_idempotent(
        FakeRequest(key="key-0003", body={"amount": 1000}, user=actor),
        "wallet.withdraw",
        action,
    )

    with pytest.raises(ApiError) as raised:
        execute_idempotent(
            FakeRequest(key="key-0003", body={"amount": 2000}, user=actor),
            "wallet.withdraw",
            action,
        )

    assert raised.value.code == "IDEMPOTENCY_KEY_REUSED"
    assert raised.value.status_code == 409
    assert len(calls) == 1


@pytest.mark.django_db
def test_a_claim_that_is_still_running_is_refused_with_retry_after() -> None:
    """Verify that a concurrent retry while a claim is in progress returns 409."""
    actor = make_user()
    body = {"amount": 1000}
    claim_record(
        actor=actor,
        operation="wallet.withdraw",
        client_key="key-0004",
        request_fingerprint=request_fingerprint(
            operation="wallet.withdraw", actor_id=actor.id, body=body
        ),
    )
    action, calls = counting_action()

    with pytest.raises(ApiError) as raised:
        execute_idempotent(
            FakeRequest(key="key-0004", body=body, user=actor),
            "wallet.withdraw",
            action,
        )

    assert raised.value.code == "IDEMPOTENCY_IN_PROGRESS"
    assert raised.value.status_code == 409
    assert raised.value.headers["Retry-After"] == "1"
    assert raised.value.details == [{"retry_after_seconds": 1}]
    assert len(calls) == 0


@pytest.mark.django_db
def test_a_missing_key_is_a_validation_error_when_the_endpoint_requires_it() -> None:
    """Verify that omitting Idempotency-Key on a required endpoint returns 400."""
    actor = make_user()
    action, calls = counting_action()

    with pytest.raises(ApiError) as raised:
        execute_idempotent(FakeRequest(body={"a": 1}, user=actor), "wallet.topup", action)

    assert raised.value.code == "VALIDATION_ERROR"
    assert raised.value.status_code == 400
    assert raised.value.details == [{"field": "Idempotency-Key", "issue": "is required"}]
    assert len(calls) == 0


@pytest.mark.django_db
def test_a_missing_key_means_the_request_is_simply_not_idempotent() -> None:
    """Verify that omitting Idempotency-Key when optional executes every call."""
    actor = make_user()
    action, calls = counting_action()

    first = execute_idempotent(
        FakeRequest(body={"a": 1}, user=actor), "wallet.topup", action, required=False
    )
    second = execute_idempotent(
        FakeRequest(body={"a": 1}, user=actor), "wallet.topup", action, required=False
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert len(calls) == 2
    assert IdempotencyRecord.objects.count() == 0


@pytest.mark.parametrize(
    "key",
    ["gw:pay_123456789", "short", "x" * 129, "bad key\nwith newline"],
)
@pytest.mark.django_db
def test_a_malformed_client_key_is_refused(key: str) -> None:
    """Verify that client keys outside 8-128 printable chars or prefixed gw: fail."""
    actor = make_user()
    action, calls = counting_action()

    with pytest.raises(ApiError) as raised:
        execute_idempotent(FakeRequest(key=key, body={"a": 1}, user=actor), "wallet.topup", action)

    assert raised.value.code == "VALIDATION_ERROR"
    assert raised.value.status_code == 400
    details = raised.value.details
    assert details is not None
    assert details[0]["field"] == "Idempotency-Key"
    assert len(calls) == 0


@pytest.mark.django_db
def test_an_expired_record_starts_a_new_operation() -> None:
    """Verify that an expired idempotency record is replaced by a fresh execution."""
    actor = make_user()
    action, calls = counting_action()
    request = FakeRequest(key="key-0005", body={"a": 1}, user=actor)
    execute_idempotent(request, "wallet.topup", action)
    IdempotencyRecord.objects.update(expires_at=timezone.now() - timedelta(seconds=1))

    replay = execute_idempotent(request, "wallet.topup", action)

    assert len(calls) == 2
    assert "Idempotent-Replay" not in replay
    assert IdempotencyRecord.objects.count() == 1


@pytest.mark.django_db
def test_a_failed_operation_releases_its_claim() -> None:
    """A fault must not poison the key for the whole 24 hour window."""
    actor = make_user()

    def exploding() -> Response:
        """Raise an unexpected error to simulate a downstream failure."""
        raise RuntimeError("downstream failure")

    with pytest.raises(RuntimeError):
        execute_idempotent(
            FakeRequest(key="key-0006", body={"a": 1}, user=actor),
            "wallet.topup",
            exploding,
        )

    assert IdempotencyRecord.objects.count() == 0


@pytest.mark.django_db
def test_a_replay_rechecks_the_gate_before_returning_the_stored_response() -> None:
    """Verify that replaying a stored response still runs the authorization recheck."""
    actor = make_user()
    action, calls = counting_action()
    request = FakeRequest(key="key-0007", body={"a": 1}, user=actor)
    execute_idempotent(request, "quest.apply", action)

    def refuse(_request: Any) -> None:
        """Raise FORBIDDEN_RESOURCE to simulate a revoked resource permission."""
        raise ApiError("FORBIDDEN_RESOURCE", "Not your quest.")

    with pytest.raises(ApiError) as raised:
        execute_idempotent(request, "quest.apply", action, recheck=refuse)

    assert raised.value.code == "FORBIDDEN_RESOURCE"
    assert len(calls) == 1


@pytest.mark.django_db
def test_the_unique_constraint_is_enforced_by_the_database() -> None:
    """Verify database uniqueness on (actor, operation, client_key)."""
    actor = make_user()
    fields: dict[str, Any] = {
        "actor": actor,
        "operation": "wallet.topup",
        "client_key": "key-0008",
        "request_fingerprint": "0" * 64,
        "expires_at": timezone.now() + timedelta(hours=24),
    }
    IdempotencyRecord.objects.create(**fields)

    with pytest.raises(IntegrityError):
        IdempotencyRecord.objects.create(**fields)


@pytest.mark.django_db
def test_the_record_expires_twenty_four_hours_after_it_is_claimed() -> None:
    """Verify that a claimed idempotency record expires after 24 hours."""
    actor = make_user()

    claim = claim_record(
        actor=actor,
        operation="wallet.topup",
        client_key="key-0009",
        request_fingerprint="0" * 64,
    )

    assert settings.IDEMPOTENCY_TTL_HOURS == 24
    assert claim.expires_at - claim.created_at == timedelta(hours=24)


@pytest.mark.django_db(transaction=True)
def test_two_concurrent_identical_requests_cannot_both_proceed() -> None:
    """Verify that two concurrent identical claims race on the unique constraint.

    A check-then-insert lets both threads pass the check and both execute. The
    INSERT is the claim, so exactly one thread wins and the loser reads the
    winner's row and is told the original request is still in progress.
    """
    actor = make_user()
    barrier = threading.Barrier(2)
    outcome: dict[int, str] = {}
    fingerprint = request_fingerprint(
        operation="wallet.topup", actor_id=actor.id, body={"amount": 1000}
    )

    def worker(index: int) -> None:
        """Synchronize at the barrier and attempt to claim the shared key."""
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            try:
                claim = claim_record(
                    actor=actor,
                    operation="wallet.topup",
                    client_key="key-race",
                    request_fingerprint=fingerprint,
                )
                outcome[index] = f"claimed:{claim.id}"
            except ApiError as exc:
                outcome[index] = exc.code
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    results = sorted(value.split(":")[0] for value in outcome.values())
    assert results == ["IDEMPOTENCY_IN_PROGRESS", "claimed"]
    assert IdempotencyRecord.objects.count() == 1


def register_token(client: Client) -> str:
    """Register a unique probe user via HTTP and return their access token."""
    suffix = uuid.uuid4().hex[:8]
    response = client.post(
        "/api/auth/register",
        {
            "email": f"probe-{suffix}@example.com",
            "phone_number": "+62" + str(uuid.uuid4().int)[:10],
            "password": "campus123",
            "full_name": "Probe User",
        },
        content_type="application/json",
    )
    assert response.status_code == 201, response.content[:300]
    token: str = response.json()["access_token"]
    return token


@pytest.mark.django_db
@override_settings(ROOT_URLCONF="tests.api.probe_urls")
def test_the_decorator_makes_a_view_replay_safe_end_to_end(client: Client) -> None:
    """Verify that the decorator makes a mutating view replay-safe end to end."""
    token = register_token(client)
    headers = {"Authorization": f"Bearer {token}", IDEMPOTENCY_HEADER: "probe-key-1"}

    first = client.post("/probe/idempotent", {}, content_type="application/json", headers=headers)
    second = client.post("/probe/idempotent", {}, content_type="application/json", headers=headers)

    assert first.status_code == 201
    assert second.status_code == 201
    assert second["Idempotent-Replay"] == "true"
    assert second.json() == first.json()
    assert IdempotencyRecord.objects.count() == 1


@pytest.mark.django_db
@override_settings(ROOT_URLCONF="tests.api.probe_urls")
def test_the_decorator_refuses_a_reused_key_with_a_different_body(
    client: Client,
) -> None:
    """Verify that the decorator returns 409 when a key is reused with a new body."""
    token = register_token(client)
    headers = {"Authorization": f"Bearer {token}", IDEMPOTENCY_HEADER: "probe-key-2"}

    client.post("/probe/idempotent", {"a": 1}, content_type="application/json", headers=headers)
    reused = client.post(
        "/probe/idempotent", {"a": 2}, content_type="application/json", headers=headers
    )

    assert reused.status_code == 409
    assert reused.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"


@pytest.mark.django_db
@override_settings(ROOT_URLCONF="tests.api.probe_urls")
def test_the_decorator_requires_the_header_on_a_required_endpoint(
    client: Client,
) -> None:
    """Verify that the decorator returns 400 when the required header is missing."""
    token = register_token(client)

    response = client.post(
        "/probe/idempotent",
        {},
        content_type="application/json",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"] == [{"field": "Idempotency-Key", "issue": "is required"}]
