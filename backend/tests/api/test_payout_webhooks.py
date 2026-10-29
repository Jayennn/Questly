"""Payout callbacks: what the gateway says about money leaving the platform.

The mirror of the payment suite, and deliberately its own module: a payout is the
direction where a wrong answer costs real money twice, once if we do not send it
and once if we send it twice. The cases that matter here — an accepted payout, a
refused one, a redelivery, and a callback that contradicts the local state — are
different questions from the ones a top-up raises, and keeping them apart is what
lets each suite be read on its own terms.

These tests post the same signed bodies a provider sends, through the same webhook
endpoint a deployment serves.
"""

from __future__ import annotations

import uuid

import pytest
from django.test import Client

from apps.accounts.models import User
from apps.audit.models import AuditAction, AuditLog
from apps.wallet.ledger import (
    account_balance,
    user_available_account,
)
from apps.wallet.models import (
    WebhookDisposition,
    WebhookEvent,
    Withdrawal,
    WithdrawalStatus,
)
from apps.wallet.withdrawals import (
    Destination,
    PayoutResult,
    request_withdrawal,
    submit,
)
from apps.wallet.withdrawals import (
    PayoutOutcome as SubmissionOutcome,
)
from tests.escrow.ledger_assertions import assert_money_is_conserved
from tests.factories import fund, make_user
from tests.webhook_delivery import post_signed

PAYOUT_URL = "/api/payments/payout-webhook"

DESTINATION = Destination(
    bank_code="BCA",
    account_number="1234567890123",
    account_holder_name="Rani Puspita",
)

#: The gateway's own payout identifier, which the live submission path stores in
#: `Withdrawal.provider_reference` and which a real disbursement callback
#: therefore carries in `id`.
GATEWAY_PAYOUT_ID = "6ae3cc96c1b996df4d49d71f"


# --- Payout webhook callbacks ------------------------------------------------


def _withdrawal(user: User, amount: int = 45_000) -> Withdrawal:
    """Fund the user and create a reserved withdrawal request."""
    fund(user, amount, key=f"top_up:wd:{uuid.uuid4()}")
    return request_withdrawal(
        user=user,
        amount=amount,
        destination=DESTINATION,
        idempotency_key=f"wd:{uuid.uuid4()}",
    )


def _submitted(user: User, amount: int = 45_000) -> Withdrawal:
    """Create a withdrawal and transition it to the submitted state."""
    withdrawal = _withdrawal(user, amount)
    return submit(
        withdrawal,
        PayoutResult(
            outcome=SubmissionOutcome.ACCEPTED,
            provider_reference=f"pout-{uuid.uuid4()}",
        ),
    )


def _payout_payload(withdrawal: Withdrawal, event_type: str, status: str) -> dict[str, object]:
    """Build a payout webhook payload for the given withdrawal and status."""
    return {
        "event_id": f"evt_{uuid.uuid4()}",
        "event_type": event_type,
        "provider_reference": withdrawal.provider_reference,
        "transaction_status": status,
    }


def _submitted_at_gateway(user: User, amount: int = 45_000) -> Withdrawal:
    """Create a withdrawal submitted with the gateway's own payout identifier.

    The live flow stores the gateway's identifier in `provider_reference` when a
    submission is accepted, so that column is the only thing a payout callback
    can be matched against once the money has left.
    """
    withdrawal = _submitted(user, amount)
    Withdrawal.objects.filter(pk=withdrawal.pk).update(provider_reference=GATEWAY_PAYOUT_ID)
    withdrawal.refresh_from_db()
    return withdrawal


def _flat_disbursement_payload(withdrawal: Withdrawal) -> dict[str, object]:
    """Build the flat disbursement callback body the gateway actually sends.

    `id` is the gateway's own payout identifier, which is what the row stores,
    and `external_id` is the reference this platform minted for the payout. The
    two differ, which is exactly the case the old parser could not match.
    """
    return {
        "id": withdrawal.provider_reference,
        "external_id": f"wd:{withdrawal.id}",
        "amount": withdrawal.amount,
        "bank_code": "BCA",
        "account_holder_name": "Rani Puspita",
        "disbursement_description": "Questly withdrawal",
        "status": "COMPLETED",
        "created": "2026-10-29T22:45:42.399Z",
        "updated": "2026-10-29T22:49:49.337Z",
        "is_instant": True,
    }


@pytest.mark.django_db
def test_a_payout_settlement_moves_the_funds_out(client: Client) -> None:
    """Verify that a payout settlement transitions a submitted withdrawal to settled."""
    user = make_user()
    withdrawal = _submitted(user)

    response = post_signed(
        client, PAYOUT_URL, _payout_payload(withdrawal, "payout.settled", "settled")
    )

    assert response.status_code == 200
    assert response.json() == {"status": "applied", "settlement": "settled"}
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.SETTLED
    assert withdrawal.settled_at is not None
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_payout_rejection_returns_the_funds(client: Client) -> None:
    """Verify that a payout rejection marks the withdrawal failed and restores funds."""
    user = make_user()
    withdrawal = _submitted(user)

    response = post_signed(
        client, PAYOUT_URL, _payout_payload(withdrawal, "payout.rejected", "rejected")
    )

    assert response.status_code == 200
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.FAILED
    assert account_balance(user_available_account(user)) == 45_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_duplicate_payout_callback_posts_once(client: Client) -> None:
    """Verify that repeating a settled payout callback returns duplicate."""
    user = make_user()
    withdrawal = _submitted(user)
    payload = _payout_payload(withdrawal, "payout.settled", "settled")

    first = post_signed(client, PAYOUT_URL, payload)
    second = post_signed(client, PAYOUT_URL, payload)

    assert first.json() == {"status": "applied", "settlement": "settled"}
    assert second.json() == {"status": "duplicate", "settlement": "settled"}
    assert WebhookEvent.objects.count() == 1


@pytest.mark.django_db
def test_a_settlement_on_a_failed_withdrawal_is_escalated(client: Client) -> None:
    """Verify that a settlement callback on a failed withdrawal is escalated as 202."""
    user = make_user()
    withdrawal = _submitted(user)
    post_signed(client, PAYOUT_URL, _payout_payload(withdrawal, "payout.rejected", "rejected"))

    response = post_signed(
        client, PAYOUT_URL, _payout_payload(withdrawal, "payout.settled", "settled")
    )

    assert response.status_code == 202
    assert response.json()["reason"] == "settled_after_failure"
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.FAILED
    assert WebhookEvent.objects.filter(
        disposition=WebhookDisposition.SETTLED_AFTER_FAILURE
    ).exists()


@pytest.mark.django_db
def test_a_failure_on_a_settled_withdrawal_is_escalated(client: Client) -> None:
    """Verify that a failure callback on a settled withdrawal is escalated as 202."""
    user = make_user()
    withdrawal = _submitted(user)
    post_signed(client, PAYOUT_URL, _payout_payload(withdrawal, "payout.settled", "settled"))

    response = post_signed(
        client, PAYOUT_URL, _payout_payload(withdrawal, "payout.failed", "failed")
    )

    assert response.status_code == 202
    assert response.json()["reason"] == "failure_after_settlement"
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.SETTLED


@pytest.mark.django_db
def test_an_unknown_payout_reference_is_queued(client: Client) -> None:
    """Verify that a payout callback with an unknown provider reference is queued."""
    payload = {
        "event_id": f"evt_{uuid.uuid4()}",
        "event_type": "payout.settled",
        "provider_reference": f"pout-{uuid.uuid4()}",
        "transaction_status": "settled",
    }

    response = post_signed(client, PAYOUT_URL, payload)

    assert response.status_code == 202
    assert response.json()["reason"] == "unknown_reference"
    assert WebhookEvent.objects.get().disposition == WebhookDisposition.UNKNOWN_REFERENCE


@pytest.mark.django_db
def test_a_payout_callback_for_a_reserved_row_resolves_it(client: Client) -> None:
    """A payout callback can only arrive after submission.

    A `reserved` row with a provider reference means the submission was recorded
    but the process died before the state moved; the honest state is `unknown`,
    which the callback then resolves.
    """
    user = make_user()
    withdrawal = _withdrawal(user)
    Withdrawal.objects.filter(pk=withdrawal.pk).update(
        status=WithdrawalStatus.RESERVED, provider_reference="pout-stranded"
    )
    withdrawal.refresh_from_db()

    response = post_signed(
        client, PAYOUT_URL, _payout_payload(withdrawal, "payout.settled", "settled")
    )

    assert response.status_code == 200
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.SETTLED
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_real_flat_disbursement_callback_settles_the_withdrawal(client: Client) -> None:
    """A flat payout callback anchors on the gateway's identifier, not on ours.

    A submission stores the gateway's own identifier, while the callback also
    echoes the reference this platform minted in `external_id`. Anchoring on
    `external_id` searched the column for the wrong string, so every real payout
    was answered `unknown_reference` and a withdrawal the bank had already paid
    stayed `submitted` forever.
    """
    user = make_user()
    withdrawal = _submitted_at_gateway(user)
    payload = _flat_disbursement_payload(withdrawal)

    response = post_signed(client, PAYOUT_URL, payload)

    assert response.status_code == 200
    assert response.json() == {"status": "applied", "settlement": "settled"}
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.SETTLED
    assert withdrawal.settled_at is not None
    assert_money_is_conserved()

    event = WebhookEvent.objects.get()
    assert event.reference == GATEWAY_PAYOUT_ID
    # The platform's own reference is still recorded, for reconciliation and audit.
    assert event.payload["caller_reference"] == f"wd:{withdrawal.id}"


@pytest.mark.django_db
def test_a_repeated_flat_disbursement_callback_is_a_duplicate(client: Client) -> None:
    """The gateway's identifier is also the event id, so a redelivery is a duplicate.

    Two deliveries of the same payout must settle once: the second is recognised
    by its event id and answered `duplicate`, never credited or settled again.
    """
    user = make_user()
    withdrawal = _submitted_at_gateway(user)
    payload = _flat_disbursement_payload(withdrawal)

    first = post_signed(client, PAYOUT_URL, payload)
    second = post_signed(client, PAYOUT_URL, payload)

    assert first.json() == {"status": "applied", "settlement": "settled"}
    assert second.status_code == 200
    assert second.json() == {"status": "duplicate", "settlement": "settled"}
    assert WebhookEvent.objects.count() == 1
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.SETTLED
    assert_money_is_conserved()


# --- regressions: the branches a green suite did not cover -------------------


@pytest.mark.django_db
def test_a_rejected_payout_does_not_answer_settled(client: Client) -> None:
    """Verify that a rejected payout returns settlement unsettled, never settled."""
    user = make_user()
    withdrawal = _submitted(user)

    response = post_signed(
        client, PAYOUT_URL, _payout_payload(withdrawal, "payout.rejected", "rejected")
    )

    assert response.status_code == 200
    assert response.json() == {"status": "applied", "settlement": "unsettled"}
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.FAILED
    assert account_balance(user_available_account(user)) == 45_000


@pytest.mark.django_db
def test_a_repeated_rejection_does_not_answer_settled(client: Client) -> None:
    """The same rejection under a new event id, on a row already `failed`.

    Deriving the duplicate's settlement word from the *disposition* rather than
    from a stored-settlement flag is what this pins: the funds are back in the
    customer's balance, so neither delivery may say `settled`.
    """
    user = make_user()
    withdrawal = _submitted(user)
    post_signed(client, PAYOUT_URL, _payout_payload(withdrawal, "payout.rejected", "rejected"))

    second = post_signed(
        client, PAYOUT_URL, _payout_payload(withdrawal, "payout.rejected", "rejected")
    )

    assert second.status_code == 200
    assert second.json() == {"status": "duplicate", "settlement": "unsettled"}
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.FAILED
    assert account_balance(user_available_account(user)) == 45_000


@pytest.mark.django_db
def test_a_replay_of_an_unsettled_event_uses_the_unsettled_arm(client: Client) -> None:
    """`_replay`'s second arm, reached by the *same* event id rather than a new one.

    A rejection whose funds returned is disposed `applied_unsettled`, so a repeat of
    that exact delivery must answer `duplicate`/`unsettled`. Swapping this arm with
    the settled one used to survive the entire suite.
    """
    user = make_user()
    withdrawal = _submitted(user)
    payload = _payout_payload(withdrawal, "payout.rejected", "rejected")

    first = post_signed(client, PAYOUT_URL, payload)
    second = post_signed(client, PAYOUT_URL, payload)

    assert first.json() == {"status": "applied", "settlement": "unsettled"}
    assert second.status_code == 200
    assert second.json() == {"status": "duplicate", "settlement": "unsettled"}
    assert WebhookEvent.objects.count() == 1
    assert account_balance(user_available_account(user)) == 45_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_reserved_withdrawal_resolved_by_callback_audits_the_uncertainty_and_resolution_pair(
    client: Client,
) -> None:
    """A stranded `reserved` withdrawal transitions through `unknown` before settling.

    Both audit entries commit together in chronological order: first the
    uncertainty (`payment_reconciliation_required`), then the resolution
    (`withdrawal_settled`), governed by `withdrawals.apply_payout_callback`.
    """
    from apps.wallet.withdrawals import apply_payout_callback

    assert callable(apply_payout_callback)

    user = make_user()
    withdrawal = _withdrawal(user)
    Withdrawal.objects.filter(pk=withdrawal.pk).update(
        status=WithdrawalStatus.RESERVED, provider_reference="pout-stranded-pair"
    )
    withdrawal.refresh_from_db()

    response = post_signed(
        client, PAYOUT_URL, _payout_payload(withdrawal, "payout.settled", "settled")
    )

    assert response.status_code == 200
    actions = list(
        AuditLog.objects.filter(object_type="withdrawal", object_id=withdrawal.id)
        .order_by("created_at", "id")
        .values_list("action", flat=True)
    )
    assert actions == [
        AuditAction.WITHDRAWAL_RESERVED,
        AuditAction.PAYMENT_RECONCILIATION_REQUIRED,
        AuditAction.WITHDRAWAL_SETTLED,
    ]
