"""Tests for the wallet summary, ledger history, top-up, and withdrawal HTTP endpoints.

Exercises the wallet read and mutation endpoints over HTTP, verifying derived
balances, ledger sequence ranges, idempotency replay, verification and account
status gates, cursor pagination, and ownership checks.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.test import Client

from apps.accounts.models import AccountStatus, Session, User, VerificationStatus
from apps.accounts.services import issue_tokens
from apps.escrow.services import hold as hold_escrow
from apps.wallet.models import PaymentStatus, Withdrawal, WithdrawalStatus
from tests.escrow.ledger_assertions import assert_money_is_conserved
from tests.factories import fund, make_quest, make_user


def _auth_headers(user: User, *, idempotency_key: str | None = None) -> dict[str, str]:
    """Return Bearer authorization headers (and optional Idempotency-Key) for `user`."""
    session = Session.objects.create(user=user)
    tokens = issue_tokens(user, session)
    headers = {"Authorization": f"Bearer {tokens.access_token}"}
    if idempotency_key is not None:
        headers["Idempotency-Key"] = idempotency_key
    return headers


def _verified_user(email: str | None = None) -> User:
    """Create an active, identity-verified user with a wallet and ledger account."""
    return make_user(
        email or f"verified-{uuid.uuid4().hex[:8]}@example.com",
        account_status=AccountStatus.ACTIVE,
        verification_status=VerificationStatus.VERIFIED,
    )


@pytest.mark.django_db
def test_wallet_summary_endpoint_returns_derived_balances_and_breakdown(
    client: Client,
) -> None:
    """The wallet endpoint derives available, held, total, and clearing balances."""
    user = _verified_user()
    fund(user, 100_000, key="top_up:wallet_read_1")
    quest_id = make_quest(giver=user).id
    hold_escrow(quest_id=quest_id, giver=user, amount=40_000)

    response = client.get("/api/wallet", headers=_auth_headers(user))

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(user.wallet.id)
    assert body["currency"] == "IDR"
    assert body["available_balance"] == 60_000
    assert body["held_balance"] == 40_000
    assert body["total_balance"] == 100_000
    assert body["clearing_balance"] == 0
    assert body["available_ledger_range"]["entry_count"] == 2
    assert body["held_ledger_range"]["entry_count"] == 1
    assert body["held_breakdown_truncated"] is False
    assert len(body["held_breakdown"]) == 1
    assert body["held_breakdown"][0]["quest_id"] == str(quest_id)
    assert body["held_breakdown"][0]["amount"] == 40_000
    assert body["held_breakdown"][0]["escrow_status"] == "held"


@pytest.mark.django_db
def test_suspended_user_can_still_read_wallet_summary(client: Client) -> None:
    """Suspended accounts retain read access to their own wallet summary."""
    user = make_user(
        account_status=AccountStatus.SUSPENDED,
        verification_status=VerificationStatus.VERIFIED,
    )
    fund(user, 25_000, key="top_up:suspended_read")

    response = client.get("/api/wallet", headers=_auth_headers(user))

    assert response.status_code == 200
    assert response.json()["available_balance"] == 25_000


@pytest.mark.django_db
def test_wallet_ledger_endpoint_returns_entries_with_running_balance_and_filters(
    client: Client,
) -> None:
    """The ledger endpoint lists caller entries newest-first with running balances."""
    user = _verified_user()
    fund(user, 80_000, key="top_up:ledger_1")
    quest_id = make_quest(giver=user).id
    hold_escrow(quest_id=quest_id, giver=user, amount=30_000)

    response = client.get(
        f"/api/wallet/transactions?account_code=USER_AVAILABLE:{user.id}",
        headers=_auth_headers(user),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["has_more"] is False
    results: list[dict[str, Any]] = body["results"]
    assert len(results) == 2
    # Newest first: the escrow hold debit of 30_000 leaves 50_000; the top-up had 80_000.
    assert results[0]["event_type"] == "escrow_hold"
    assert results[0]["direction"] == "debit"
    assert results[0]["amount"] == 30_000
    assert results[0]["balance_after"] == 50_000
    assert results[0]["quest_id"] == str(quest_id)
    assert results[1]["event_type"] == "top_up"
    assert results[1]["direction"] == "credit"
    assert results[1]["amount"] == 80_000
    assert results[1]["balance_after"] == 80_000


@pytest.mark.django_db
def test_wallet_ledger_refuses_foreign_account_code(client: Client) -> None:
    """Querying an `account_code` that does not belong to the caller returns 403."""
    user = _verified_user()
    other = _verified_user()

    response = client.get(
        f"/api/wallet/transactions?account_code=USER_AVAILABLE:{other.id}",
        headers=_auth_headers(user),
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN_RESOURCE"


@pytest.mark.django_db
def test_top_up_endpoint_creates_pending_instruction_and_replays_idempotently(
    client: Client,
) -> None:
    """Requesting a top-up returns 201 with payment instructions and replays on retry."""
    user = _verified_user()
    headers = _auth_headers(user, idempotency_key="topup-key-0001")
    payload = {"amount": 50_000, "payment_method": "qris"}

    first = client.post(
        "/api/wallet/topup",
        data=payload,
        content_type="application/json",
        headers=headers,
    )
    second = client.post(
        "/api/wallet/topup",
        data=payload,
        content_type="application/json",
        headers=headers,
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.headers.get("Idempotent-Replay") == "true"
    body = first.json()
    assert body == second.json()
    assert body["payment"]["status"] == PaymentStatus.PENDING
    assert body["payment"]["amount"] == 50_000
    assert body["payment"]["gateway_reference"].startswith("gw:")
    assert body["payment_instructions"]["type"] == "qris"


@pytest.mark.django_db
def test_top_up_detail_endpoint_reports_settlement_and_refuses_other_user(
    client: Client,
) -> None:
    """Reading a top-up payment returns its polling state to the owner and 404 to others."""
    user = _verified_user()
    other = _verified_user()
    created = client.post(
        "/api/wallet/topup",
        data={"amount": 50_000, "payment_method": "qris"},
        content_type="application/json",
        headers=_auth_headers(user, idempotency_key="topup-key-0002"),
    ).json()["payment"]

    own_read = client.get(f"/api/wallet/topup/{created['id']}", headers=_auth_headers(user))
    foreign_read = client.get(f"/api/wallet/topup/{created['id']}", headers=_auth_headers(other))

    assert own_read.status_code == 200
    detail = own_read.json()
    assert detail["id"] == created["id"]
    assert detail["settlement_state"] == "unsettled"
    assert detail["paid_at"] is None
    assert detail["event_seq"] == 0
    assert foreign_read.status_code == 404
    assert foreign_read.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


@pytest.mark.django_db
def test_withdrawal_endpoint_reserves_funds_and_lists_in_history(
    client: Client,
) -> None:
    """Requesting a withdrawal returns 202, moves funds to clearing, and appears in history."""
    user = _verified_user()
    fund(user, 75_000, key="top_up:withdraw_http_1")

    response = client.post(
        "/api/wallet/withdraw",
        data={
            "amount": 45_000,
            "bank_code": "BCA",
            "account_number": "1234567890",
            "account_holder_name": "Rani Puspita",
        },
        content_type="application/json",
        headers=_auth_headers(user, idempotency_key="withdraw-key-0001"),
    )

    assert response.status_code == 202
    body = response.json()
    assert body["withdrawal"]["amount"] == 45_000
    assert body["withdrawal"]["status"] in (
        WithdrawalStatus.RESERVED,
        WithdrawalStatus.SUBMITTED,
    )
    assert body["withdrawal"]["destination"]["account_number"].endswith("7890")
    assert "123456" not in body["withdrawal"]["destination"]["account_number"]
    assert body["wallet"]["available_balance"] == 30_000
    assert body["wallet"]["clearing_balance"] == 45_000
    assert_money_is_conserved()

    history = client.get("/api/wallet/withdrawals", headers=_auth_headers(user))
    assert history.status_code == 200
    items = history.json()["results"]
    assert len(items) == 1
    assert items[0]["id"] == body["withdrawal"]["id"]
    assert len(items[0]["state_history"]) >= 2


@pytest.mark.django_db
def test_unverified_user_cannot_top_up_or_withdraw(client: Client) -> None:
    """Unverified accounts are refused with 403 ACCOUNT_NOT_VERIFIED on money mutations."""
    user = make_user(
        account_status=AccountStatus.ACTIVE,
        verification_status=VerificationStatus.UNVERIFIED,
    )
    topup = client.post(
        "/api/wallet/topup",
        data={"amount": 50_000, "payment_method": "qris"},
        content_type="application/json",
        headers=_auth_headers(user, idempotency_key="unverified-topup-1"),
    )
    withdraw = client.post(
        "/api/wallet/withdraw",
        data={
            "amount": 20_000,
            "bank_code": "BCA",
            "account_number": "1234567890",
            "account_holder_name": "Rani Puspita",
        },
        content_type="application/json",
        headers=_auth_headers(user, idempotency_key="unverified-wd-1"),
    )

    assert topup.status_code == 403
    assert topup.json()["error"]["code"] == "ACCOUNT_NOT_VERIFIED"
    assert withdraw.status_code == 403
    assert withdraw.json()["error"]["code"] == "ACCOUNT_NOT_VERIFIED"
    assert Withdrawal.objects.count() == 0
