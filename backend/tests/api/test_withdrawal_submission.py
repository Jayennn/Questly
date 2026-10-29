"""What the withdrawal endpoint does with the gateway's answer.

The state machine is tested where it lives, by handing it answers directly. These
tests cover the join instead: that requesting a withdrawal actually asks the
gateway, that it asks with the row's own identity, and that the three possible
answers reach the caller as three different outcomes. The gateway here is a stub,
so a failing test is a wiring fault rather than a network one.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from apps.wallet.models import Withdrawal, WithdrawalStatus
from apps.wallet.providers.base import PayoutOutcome, PayoutResult
from tests.escrow.ledger_assertions import assert_money_is_conserved
from tests.factories import auth_headers, fund, make_verified_user

WITHDRAW_URL = "/api/wallet/withdraw"
DESTINATION = {
    "amount": 45_000,
    "bank_code": "BCA",
    "account_number": "1234567890",
    "account_holder_name": "Rani Puspita",
}


class _StubGateway:
    """A gateway that answers whatever the test decided, and records the ask."""

    name = "xendit"

    def __init__(self, result: PayoutResult) -> None:
        self.result = result
        self.asked: list[dict[str, Any]] = []

    def submit_payout(
        self, *, amount: int, destination: Any, reference: str, idempotency_key: str
    ) -> PayoutResult:
        """Record the submission and answer with the prepared result."""
        self.asked.append(
            {
                "amount": amount,
                "bank_code": destination.bank_code,
                "account_number": destination.account_number,
                "reference": reference,
                "idempotency_key": idempotency_key,
            }
        )
        return self.result


def _withdraw(client: Client, gateway: _StubGateway, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Submit one withdrawal with the stub gateway in place of the real adapter."""
    monkeypatch.setattr("apps.wallet.views.default_provider", lambda: gateway)
    user = make_verified_user()
    fund(user, 75_000, key=f"top_up:{user.id}")
    response = client.post(
        WITHDRAW_URL,
        data=DESTINATION,
        content_type="application/json",
        headers=auth_headers(user, idempotency_key="withdraw-key-0001"),
    )
    return user, response


@pytest.mark.django_db
def test_the_endpoint_asks_the_gateway_with_the_rows_own_identity(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The payout the gateway knows and the row we store name the same withdrawal."""
    gateway = _StubGateway(PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="x-1"))

    user, response = _withdraw(client, gateway, monkeypatch)

    assert response.status_code == 202
    withdrawal = Withdrawal.objects.get(wallet__user=user)
    assert gateway.asked == [
        {
            "amount": 45_000,
            "bank_code": "BCA",
            "account_number": "1234567890",
            "reference": f"wd:{withdrawal.id}",
            "idempotency_key": "withdraw-key-0001",
        }
    ]


@pytest.mark.django_db
def test_an_accepted_payout_is_reported_as_submitted(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The gateway has the instruction, the money is still on its way, and both are visible."""
    gateway = _StubGateway(PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="x-2"))

    user, response = _withdraw(client, gateway, monkeypatch)

    body = response.json()
    assert body["withdrawal"]["status"] == WithdrawalStatus.SUBMITTED
    assert body["withdrawal"]["provider_reference"] == "x-2"
    assert body["wallet"]["available_balance"] == 30_000
    assert body["wallet"]["clearing_balance"] == 45_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_refused_payout_returns_the_money(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A definite refusal is the one answer that proves the payout never happened.

    The creation response reports the state and the restored balance; the reason
    lives in the history listing, which is where the documented withdrawal object
    carries it.
    """
    gateway = _StubGateway(
        PayoutResult(
            outcome=PayoutOutcome.REJECTED,
            failure_reason="invalid_destination",
            failure_detail="Account does not exist",
        )
    )

    user, response = _withdraw(client, gateway, monkeypatch)

    body = response.json()
    assert body["withdrawal"]["status"] == WithdrawalStatus.FAILED
    assert body["withdrawal"]["provider_reference"] is None
    assert body["wallet"]["available_balance"] == 75_000
    assert body["wallet"]["clearing_balance"] == 0
    assert Withdrawal.objects.get(wallet__user=user).failure_detail == "Account does not exist"

    history = client.get("/api/wallet/withdrawals", headers=auth_headers(user))
    item = history.json()["results"][0]
    assert item["failure_reason"] == "invalid_destination"
    assert [entry["state"] for entry in item["state_history"]] == [
        WithdrawalStatus.REQUESTED,
        WithdrawalStatus.RESERVED,
        WithdrawalStatus.FAILED,
    ]
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_silent_gateway_leaves_the_money_in_clearing(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No answer is not a refusal, so the funds are held rather than returned.

    Returning them here is the mistake that pays a person twice: the request may
    have been taken, and the platform has no evidence either way.
    """
    gateway = _StubGateway(
        PayoutResult(outcome=PayoutOutcome.UNKNOWN, failure_reason="gateway_unreachable")
    )

    user, response = _withdraw(client, gateway, monkeypatch)

    body = response.json()
    assert body["withdrawal"]["status"] == WithdrawalStatus.UNKNOWN
    assert body["wallet"]["available_balance"] == 30_000
    assert body["wallet"]["clearing_balance"] == 45_000
    assert Withdrawal.objects.get(wallet__user=user).provider_reference is None
    assert_money_is_conserved()
