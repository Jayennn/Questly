"""Shared test builders.

Several test modules had grown their own copy of "create a user" and their own
fake request object, which is how two helpers with the same name end up with
different contracts. These are the canonical ones; a module that needs a
variant should extend these rather than restate them.

Nothing here asserts. A builder that also checks behaviour hides the assertion
it is standing in for.
"""

from __future__ import annotations

import zlib
from typing import Any

from rest_framework.response import Response

from apps.accounts.idempotency import IDEMPOTENCY_HEADER
from apps.accounts.models import User

# `User.phone_number` is 16 characters, and E.164 allows at most 15 digits
# including the country code, so a builder must fit inside both.
_PHONE_PREFIX = "+6281"


def make_user(
    email: str = "user@example.com",
    *,
    phone_number: str | None = None,
    full_name: str = "Test User",
    password: str = "campus123",
    with_wallet: bool = True,
    **overrides: Any,
) -> User:
    """Create an ordinary user account and pass `overrides` through to `create_user`.

    A wallet and its `USER_AVAILABLE` ledger account are created by default
    because account registration creates both and a user without them cannot be
    paid. `with_wallet=False` exists for tests that need a user row before
    wallet provisioning completes.
    """
    values: dict[str, Any] = {
        "email": email,
        "phone_number": phone_number or _phone_for(email),
        "full_name": full_name,
        "password": password,
    }
    values.update(overrides)
    user = User.objects.create_user(**values)
    if with_wallet:
        # Imported here rather than at module scope: `apps.wallet.ledger` imports
        # `apps.accounts.models`, so a top-level import would close a cycle.
        from apps.wallet.ledger import user_available_account
        from apps.wallet.models import Wallet

        user_available_account(user)
        Wallet.objects.create(user=user)
    return user


def make_admin(
    email: str = "admin@example.com",
    *,
    phone_number: str | None = None,
    full_name: str = "Admin Sari",
    password: str = "admin12345",
    **overrides: Any,
) -> User:
    """Create an Admin principal.

    Only `role` matters: Questly authorization is driven by the JWT role claim,
    and Django's built-in permission tables are absent from the model. An Admin
    has no wallet and no gamification record, so neither is created.
    """
    return make_user(
        email,
        phone_number=phone_number,
        full_name=full_name,
        password=password,
        role="admin",
        with_wallet=False,
        **overrides,
    )


def _phone_for(email: str) -> str:
    """A stable, unique-in-practice E.164 number derived from the email.

    A CRC rather than a slice of the email's characters: two addresses that
    differ only in their last character must not collapse onto one number.
    """
    return f"{_PHONE_PREFIX}{zlib.crc32(email.encode()) % 10**10:010d}"


class FakeRequest:
    """Minimal request double exposing the attributes idempotency reads."""

    def __init__(
        self,
        *,
        key: str | None = None,
        body: Any = None,
        user: Any = None,
    ) -> None:
        """Initialize the fake request with optional key, body, and user."""
        self.headers = {} if key is None else {IDEMPOTENCY_HEADER: key}
        self.data = {} if body is None else body
        self.user = user


def fund(user: User, amount: int, key: str = "top_up:test") -> None:
    """Credit `user` with an available balance via a balanced `top_up` journal.

    A real `top_up` journal is posted because account balances are derived by
    summing ledger entries rather than stored in a column. The idempotency key
    is configurable so a test that funds multiple times does not collide.
    """
    from apps.wallet.ledger import (
        Direction,
        EventType,
        external_gateway_account,
        post_journal,
        user_available_account,
    )

    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key=key,
        entries=[
            (external_gateway_account(), Direction.DEBIT, amount),
            (user_available_account(user), Direction.CREDIT, amount),
        ],
    )


def ok_response(status_code: int = 201, body: Any = None) -> Response:
    """A response body shaped like the contract's, for action fakes."""
    return Response({"ok": True} if body is None else body, status=status_code)


def make_quest(
    giver: User | None = None,
    *,
    title: str = "Collect a package from the Depok campus post office",
    description: str = "Please collect a small parcel and bring it to the library entrance.",
    payment_amount: int = 50_000,
    **overrides: Any,
) -> Any:
    """Create one published quest.

    The escrow hold points at a quest row, so a test that moves quest money needs
    a real quest rather than a bare identifier. Imported inside the function
    because the quest models pull in the GIS field classes, which are heavier
    than the account and wallet models most tests need.
    """
    from datetime import timedelta

    from django.utils import timezone

    from apps.quests.models import Quest, QuestCategory, QuestStatus

    now = timezone.now()
    values: dict[str, Any] = {
        "quest_giver": giver or make_user(),
        "title": title,
        "description": description,
        "category": QuestCategory.DELIVER_OR_COLLECT,
        "payment_amount": payment_amount,
        "minimum_level": 1,
        "status": QuestStatus.OPEN,
        "start_by": now + timedelta(hours=2),
        "expires_at": now + timedelta(days=2),
        "created_at": now,
    }
    values.update(overrides)
    return Quest.objects.create(**values)
