"""Persisted idempotency for retryable mutations.

A retryable mutation has three identities: the client's `Idempotency-Key`, the
provider's event reference, and the ledger's business-event key. This module
owns the first one. It is deliberately endpoint-agnostic: a view wraps its
handler in `@idempotent("wallet.topup")` and the operation string, not the URL,
is what scopes the key.

The record is *claimed* before the operation runs, with an INSERT that races on
the unique constraint. That ordering is the whole point: a check-then-insert
lets two concurrent requests both pass the check, both execute, and both write,
which is the double-post idempotency exists to forbid. When the INSERT loses the
race, the loser reads the winner's row and either replays a completed response
or is told the original is still in progress.
"""

from __future__ import annotations

import functools
import hashlib
import json
import re
from collections.abc import Callable, Mapping
from datetime import timedelta
from typing import Any, cast
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.utils.encoders import JSONEncoder

from apps.accounts.exceptions import ApiError
from apps.accounts.models import IdempotencyRecord, IdempotencyState, User
from config.canonical import canonical_json
from config.error_catalogue import ErrorCode

IDEMPOTENCY_HEADER = "Idempotency-Key"
REPLAY_HEADER = "Idempotent-Replay"
IDEMPOTENCY_MARKER = "_idempotency_required"

# Client keys are opaque strings of 8 to 128 printable ASCII characters.
# Provider references are server-written and prefixed `gw:`; one presented as a
# client key is malformed, not merely a duplicate.
CLIENT_KEY_PATTERN = re.compile(r"^[\x20-\x7e]{8,128}$")
PROVIDER_KEY_PREFIX = "gw:"


def _ttl_hours() -> int:
    """Return the configured lifetime in hours before an idempotency record expires."""
    return int(getattr(settings, "IDEMPOTENCY_TTL_HOURS", 24))


def _malformed_key(issue: str) -> ApiError:
    """Build a validation error for an invalid Idempotency-Key header."""
    return ApiError(
        ErrorCode.VALIDATION_ERROR,
        "The Idempotency-Key header is not valid.",
        details=[{"field": IDEMPOTENCY_HEADER, "issue": issue}],
    )


def validate_client_key(client_key: str) -> None:
    """Refuse a client idempotency key that is malformed or uses a provider prefix."""
    if client_key.startswith(PROVIDER_KEY_PREFIX):
        raise _malformed_key("must be a client-generated key, not a provider reference")
    if not CLIENT_KEY_PATTERN.match(client_key):
        raise _malformed_key("must be 8 to 128 printable characters")


def request_fingerprint(*, operation: str, actor_id: UUID | str, body: Any) -> str:
    """Compute a SHA-256 digest of the operation, actor ID, and canonical JSON body."""
    material = "\n".join([operation, str(actor_id), canonical_json(body)])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def claim_record(
    *,
    actor: User,
    operation: str,
    client_key: str,
    request_fingerprint: str,
) -> IdempotencyRecord:
    """Claim the key, or return the row the winner of the race already wrote.

    The caller reads `state` to tell a completed replay from a fresh claim, so
    there is no second wrapper object restating it.
    """
    validate_client_key(client_key)
    now = timezone.now()

    # An expired record no longer owns its key. Removing it first is not the
    # claim itself: the INSERT below is, and the unique constraint decides which
    # request owns the key when two arrive together.
    IdempotencyRecord.objects.filter(
        actor=actor,
        operation=operation,
        client_key=client_key,
        expires_at__lte=now,
    ).delete()

    try:
        with transaction.atomic():
            return IdempotencyRecord.objects.create(
                actor=actor,
                operation=operation,
                client_key=client_key,
                request_fingerprint=request_fingerprint,
                state=IdempotencyState.IN_PROGRESS,
                created_at=now,
                expires_at=now + timedelta(hours=_ttl_hours()),
            )
    except IntegrityError:
        existing = IdempotencyRecord.objects.get(
            actor=actor, operation=operation, client_key=client_key
        )
        if existing.request_fingerprint != request_fingerprint:
            raise ApiError(
                ErrorCode.IDEMPOTENCY_KEY_REUSED,
                "This Idempotency-Key was already used for a different request.",
            ) from None
        if existing.state != IdempotencyState.COMPLETED:
            raise ApiError(
                ErrorCode.IDEMPOTENCY_IN_PROGRESS,
                "A request with this Idempotency-Key is still in progress.",
                details=[{"retry_after_seconds": 1}],
                headers={"Retry-After": "1"},
            ) from None
        return existing


def _storable(data: Any) -> Any:
    """Normalise a response body to plain JSON so it can be replayed verbatim."""
    return json.loads(json.dumps(data, cls=JSONEncoder))


def complete(record: IdempotencyRecord, response: Response) -> None:
    """Store the committed response so a retry with the same key can replay it."""
    IdempotencyRecord.objects.filter(id=record.id).update(
        state=IdempotencyState.COMPLETED,
        response_status=response.status_code,
        response_body=_storable(response.data),
    )


def execute_idempotent(
    request: Any,
    operation: str,
    action: Callable[[], Response],
    *,
    required: bool = True,
    recheck: Callable[..., None] | None = None,
    view_args: tuple[Any, ...] = (),
    view_kwargs: Mapping[str, Any] | None = None,
) -> Response:
    """Run `action` at most once for one (actor, operation, client key).

    `recheck` is the view's own resource-authorization check, re-run before a
    stored response is returned. It receives the same positional and keyword
    arguments the view got, because a resource check needs the URL identifiers
    (`quest_id`, `application_id`) to look the resource up; a check that cannot
    name its resource cannot authorize it.
    """
    client_key = request.headers.get(IDEMPOTENCY_HEADER)
    if not client_key:
        if not required:
            # When the header is optional, omitting it runs the action unrecorded.
            return action()
        raise _malformed_key("is required")

    actor = getattr(request, "user", None)
    if actor is None or not getattr(actor, "is_authenticated", False):
        raise ApiError(ErrorCode.AUTHENTICATION_REQUIRED, "Authentication is required.")

    user = cast(User, actor)
    record = claim_record(
        actor=user,
        operation=operation,
        client_key=client_key,
        request_fingerprint=request_fingerprint(
            operation=operation, actor_id=user.id, body=request.data
        ),
    )
    if record.state == IdempotencyState.COMPLETED:
        if recheck is not None:
            recheck(request, *view_args, **(view_kwargs or {}))
        response = Response(record.response_body, status=record.response_status)
        response[REPLAY_HEADER] = "true"
        return response

    try:
        response = action()
    except Exception:
        # A failed attempt must not hold the key for 24 hours; the retry
        # re-executes and, state being unchanged, produces the same refusal.
        record.delete()
        raise
    complete(record, response)
    return response


def idempotent(
    operation: str,
    *,
    required: bool = True,
    recheck: Callable[..., None] | None = None,
    resource_scoped: bool = True,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Wrap a DRF view method so retries replay the original committed response.

    The operation is a stable string, so a route rename cannot make an
    in-flight key replay another endpoint's response.

    A replay must never bypass resource authorization, so the caller must either
    supply `recheck` or state that the operation owns no resource. Silence is
    refused at import time, because a forgotten check would widen access only
    for retried requests — the case a test rarely covers and an attacker reaches
    on purpose.
    """
    if resource_scoped and recheck is None:
        raise TypeError(
            f"{operation!r} is resource-scoped, so it must pass recheck=... "
            "(the view's ownership check) or resource_scoped=False when the "
            "operation owns no existing resource"
        )

    def decorator(view_method: Callable[..., Any]) -> Callable[..., Any]:
        """Bind the idempotency execution wrapper around the target view method."""

        @functools.wraps(view_method)
        def wrapper(self: Any, request: Any, *args: Any, **kwargs: Any) -> Any:
            """Execute the view method under the claimed idempotency key."""
            return execute_idempotent(
                request,
                operation,
                lambda: view_method(self, request, *args, **kwargs),
                required=required,
                recheck=recheck,
                view_args=args,
                view_kwargs=kwargs,
            )

        setattr(wrapper, IDEMPOTENCY_MARKER, required)
        return wrapper

    return decorator
