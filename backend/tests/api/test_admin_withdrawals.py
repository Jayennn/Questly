"""The operator path for a withdrawal whose outcome the platform cannot know.

Money that left the platform without a confirmation is the one state nothing else
can resolve. A callback resolves it when one arrives; when none does, an Admin has
to decide, and that decision has to be evidence-backed or it is a guess about
someone's money. These tests pin the queue an operator reads and the decision they
take, including the two ways the platform refuses to let them guess.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.models import AuditAction, AuditLog
from apps.wallet.ledger import account_balance, user_available_account
from apps.wallet.models import LedgerTransaction, Withdrawal, WithdrawalStatus
from apps.wallet.withdrawals import (
    Destination,
    PayoutOutcome,
    PayoutResult,
    mark_unknown,
    request_withdrawal,
    settle,
    submit,
)
from tests.escrow.ledger_assertions import assert_money_is_conserved
from tests.factories import auth_headers, fund, make_admin, make_verified_user

QUEUE_URL = "/api/admin/withdrawals"


def _destination() -> Destination:
    """Return the bank destination these withdrawals were sent to."""
    return Destination(
        bank_code="BCA",
        account_number="1234567890",
        account_holder_name="Rani Puspita",
    )


def _unknown(user: User, amount: int = 45_000) -> Withdrawal:
    """Reserve a withdrawal and record that its outcome is not known."""
    withdrawal = request_withdrawal(
        user=user,
        amount=amount,
        destination=_destination(),
        idempotency_key=f"wd:{uuid.uuid4()}",
    )
    return mark_unknown(withdrawal)


def _submitted(user: User, amount: int = 45_000) -> Withdrawal:
    """Reserve a withdrawal and submit it, so the row carries the gateway's identifier."""
    withdrawal = request_withdrawal(
        user=user,
        amount=amount,
        destination=_destination(),
        idempotency_key=f"wd:{uuid.uuid4()}",
    )
    return submit(
        withdrawal,
        PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="gw-PAYOUT-1"),
    )


def _reconcile(client: Client, admin: User, withdrawal_id: object, **body: object) -> Any:
    """Post one reconciliation decision as the given Admin."""
    return client.post(
        f"{QUEUE_URL}/{withdrawal_id}/reconcile",
        data=body,
        content_type="application/json",
        headers=auth_headers(admin),
    )


@pytest.mark.django_db
def test_the_queue_shows_only_what_an_operator_must_act_on(client: Client) -> None:
    """The default view is the work queue, not a history of every withdrawal.

    A settled payout needs no operator, and mixing it into the list is how a queue
    stops being read.
    """
    admin = make_admin()
    owner = make_verified_user()
    other = make_verified_user()
    fund(owner, 200_000, key="top_up:queue_1")
    fund(other, 200_000, key="top_up:queue_1_other")
    waiting = _unknown(owner)
    done = _submitted(other)
    settle(done)

    response = client.get(QUEUE_URL, headers=auth_headers(admin))

    assert response.status_code == 200
    body = response.json()
    assert [row["id"] for row in body["results"]] == [str(waiting.id)]
    assert body["count"] == 1


@pytest.mark.django_db
def test_a_queue_row_carries_what_the_decision_needs(client: Client) -> None:
    """The row states the age, the attempts, the window, and who is waiting.

    The window is what makes the decision time-bound: past it the platform requires
    a terminal answer rather than another attempt.
    """
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 200_000, key="top_up:queue_2")
    withdrawal = _unknown(owner, amount=45_000)

    response = client.get(QUEUE_URL, headers=auth_headers(admin))

    assert response.status_code == 200
    row = response.json()["results"][0]
    assert row["amount"] == 45_000
    assert row["status"] == WithdrawalStatus.UNKNOWN
    assert row["provider_reference"] is None
    assert row["owner"]["full_name"] == owner.full_name
    assert row["ledger_transaction_id"] == str(withdrawal.ledger_transaction_id)
    assert isinstance(row["age_minutes"], int)
    reconciliation = row["reconciliation"]
    assert reconciliation["attempts"] == 0
    expected_window = withdrawal.requested_at + timedelta(hours=72)
    assert reconciliation["window_expires_at"] == expected_window.strftime("%Y-%m-%dT%H:%M:%SZ")
    assert "1234567890" not in response.content.decode()


@pytest.mark.django_db
def test_the_queue_filters_by_status_and_refuses_a_status_it_does_not_know(
    client: Client,
) -> None:
    """An operator can ask for a different state, but not for a state that is not one."""
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 200_000, key="top_up:queue_3")
    waiting = _submitted(owner)

    ok = client.get(QUEUE_URL, {"status": "submitted"}, headers=auth_headers(admin))
    bad = client.get(QUEUE_URL, {"status": "somewhere"}, headers=auth_headers(admin))

    assert ok.status_code == 200
    assert [row["id"] for row in ok.json()["results"]] == [str(waiting.id)]
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_the_queue_is_closed_to_everyone_but_an_admin(client: Client) -> None:
    """A work queue of other people's withdrawals is not a user's screen."""
    user = make_verified_user()

    anonymous = client.get(QUEUE_URL)
    ordinary = client.get(QUEUE_URL, headers=auth_headers(user))

    assert anonymous.status_code == 401
    assert ordinary.status_code == 403
    assert ordinary.json()["error"]["code"] == "FORBIDDEN_ROLE"


@pytest.mark.django_db
def test_a_settled_decision_pays_the_gateway_boundary_once(client: Client) -> None:
    """Evidence that the payout happened settles it, and the clearing account empties.

    The journal is the same one a callback posts, because the outcome is the same
    outcome; only the actor who established it is different.
    """
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 100_000, key="top_up:reconcile_settle")
    withdrawal = _unknown(owner, amount=45_000)

    response = _reconcile(
        client,
        admin,
        withdrawal.id,
        outcome="settled",
        provider_evidence_reference="BCA-STMT-20261030-114",
        note="Statement line shows the transfer left the bank",
    )

    assert response.status_code == 200
    body = response.json()
    assert body["withdrawal"]["status"] == WithdrawalStatus.SETTLED
    assert body["withdrawal"]["settled_at"]
    assert body["reconciliation"]["outcome"] == "settled"
    assert body["reconciliation"]["evidence_reference"] == "BCA-STMT-20261030-114"

    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.SETTLED
    journal = LedgerTransaction.objects.filter(
        reference_id=withdrawal.id, event_type="withdrawal_settle"
    )
    assert journal.count() == 1
    assert account_balance(user_available_account(owner)) == 55_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_failed_decision_returns_the_money_to_its_owner(client: Client) -> None:
    """Evidence that the payout never arrived is the only ground for a refund."""
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 100_000, key="top_up:reconcile_fail")
    withdrawal = _unknown(owner, amount=45_000)

    response = _reconcile(
        client,
        admin,
        withdrawal.id,
        outcome="failed",
        provider_evidence_reference="BCA-STMT-20261030-201",
        note="No transfer for this reference on the statement",
    )

    assert response.status_code == 200
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.FAILED
    assert (
        LedgerTransaction.objects.filter(
            reference_id=withdrawal.id, event_type="withdrawal_reversal"
        ).count()
        == 1
    )
    assert account_balance(user_available_account(owner)) == 100_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_reconciled_failure_stays_inside_the_declared_reasons(client: Client) -> None:
    """A human deciding does not invent a reason a client has to learn.

    The failure reason is part of the closed set the withdrawal history promises,
    so a reconciliation states the one that means the money never moved and puts
    the operator's explanation where an explanation belongs.
    """
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 100_000, key="top_up:reconcile_vocabulary")
    withdrawal = _unknown(owner, amount=45_000)
    note = "Statement shows no transfer for this reference"

    response = _reconcile(
        client,
        admin,
        withdrawal.id,
        outcome="failed",
        provider_evidence_reference="BCA-STMT-77",
        note=note,
    )

    assert response.status_code == 200
    withdrawal.refresh_from_db()
    assert withdrawal.failure_reason == "rejected_by_provider"
    assert withdrawal.failure_detail == note


@pytest.mark.django_db
def test_a_long_note_is_accepted_and_kept_where_it_fits(client: Client) -> None:
    """The operator may explain at length; the row keeps what its column holds.

    A note at the documented limit must not fail: the decision is the important
    part, and the full text is in the audit trail either way.
    """
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 100_000, key="top_up:reconcile_long_note")
    withdrawal = _unknown(owner, amount=45_000)
    note = "x" * 500

    response = _reconcile(
        client,
        admin,
        withdrawal.id,
        outcome="failed",
        provider_evidence_reference="BCA-STMT-78",
        note=note,
    )

    assert response.status_code == 200
    withdrawal.refresh_from_db()
    assert len(withdrawal.failure_detail) == 255


@pytest.mark.django_db
def test_a_decision_without_evidence_is_refused(client: Client) -> None:
    """A guess about money is not a reconciliation.

    The `unknown` state exists because no local signal is good enough, so a
    terminal decision that names no evidence is refused before anything moves.
    """
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 100_000, key="top_up:reconcile_no_evidence")
    withdrawal = _unknown(owner, amount=45_000)

    response = _reconcile(
        client,
        admin,
        withdrawal.id,
        outcome="settled",
        note="I think it went through",
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.UNKNOWN
    assert account_balance(user_available_account(owner)) == 55_000


@pytest.mark.django_db
def test_a_decision_without_a_note_is_refused(client: Client) -> None:
    """The note is what a later reader has instead of the operator's memory."""
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 100_000, key="top_up:reconcile_no_note")
    withdrawal = _unknown(owner, amount=45_000)

    response = _reconcile(
        client,
        admin,
        withdrawal.id,
        outcome="settled",
        provider_evidence_reference="BCA-STMT-1",
        note="short",
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_another_attempt_moves_nothing_and_is_counted(client: Client) -> None:
    """`still_unknown` is an honest answer, and it is recorded as one.

    It posts no journal and returns no funds: the platform knows no more than it
    did, and pretending otherwise is how a payout gets refunded twice.
    """
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 100_000, key="top_up:reconcile_still_unknown")
    withdrawal = _unknown(owner, amount=45_000)

    response = _reconcile(
        client,
        admin,
        withdrawal.id,
        outcome="still_unknown",
        note="Statement is not published yet, retrying tomorrow",
    )

    assert response.status_code == 200
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.UNKNOWN
    assert LedgerTransaction.objects.filter(reference_id=withdrawal.id).count() == 1
    assert account_balance(user_available_account(owner)) == 55_000
    attempts = client.get(QUEUE_URL, headers=auth_headers(admin)).json()["results"][0]
    assert attempts["reconciliation"]["attempts"] == 1
    assert (
        AuditLog.objects.filter(
            action=AuditAction.WITHDRAWAL_RECONCILED, object_id=withdrawal.id
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_a_terminal_withdrawal_is_never_rewritten(client: Client) -> None:
    """A second decision on a settled payout would be a second payout."""
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 100_000, key="top_up:reconcile_terminal")
    withdrawal = _unknown(owner, amount=45_000)
    first = _reconcile(
        client,
        admin,
        withdrawal.id,
        outcome="settled",
        provider_evidence_reference="BCA-STMT-1",
        note="Statement line confirms the transfer",
    )
    assert first.status_code == 200

    second = _reconcile(
        client,
        admin,
        withdrawal.id,
        outcome="failed",
        provider_evidence_reference="BCA-STMT-2",
        note="Trying to change my mind about this one",
    )

    assert second.status_code == 409
    assert second.json()["error"]["code"] == "WITHDRAWAL_NOT_RECONCILABLE"
    assert_money_is_conserved()


@pytest.mark.django_db
def test_the_window_closes_and_then_only_a_terminal_answer_is_accepted(client: Client) -> None:
    """After seventy-two hours the platform stops accepting another attempt.

    The window is the difference between an operator still gathering evidence and an
    operator avoiding the decision.
    """
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 100_000, key="top_up:reconcile_window")
    withdrawal = _unknown(owner, amount=45_000)
    Withdrawal.objects.filter(pk=withdrawal.pk).update(
        requested_at=timezone.now() - timedelta(hours=73)
    )

    response = _reconcile(
        client,
        admin,
        withdrawal.id,
        outcome="still_unknown",
        note="Still waiting for the statement to publish",
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "RECONCILIATION_WINDOW_EXPIRED"
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.UNKNOWN


@pytest.mark.django_db
def test_five_inconclusive_attempts_exhaust_the_window(client: Client) -> None:
    """Five attempts is the documented limit, whatever the clock says.

    An attempt that produces nothing is evidence of its own: repeating it does not
    make the answer more likely, only later.
    """
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 100_000, key="top_up:reconcile_attempts")
    withdrawal = _unknown(owner, amount=45_000)
    for index in range(5):
        attempt = _reconcile(
            client,
            admin,
            withdrawal.id,
            outcome="still_unknown",
            note=f"Attempt {index + 1}: statement still not available",
        )
        assert attempt.status_code == 200

    refused = _reconcile(
        client,
        admin,
        withdrawal.id,
        outcome="still_unknown",
        note="Attempt six: trying once more anyway",
    )

    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "RECONCILIATION_WINDOW_EXPIRED"


@pytest.mark.django_db
def test_reconciling_a_withdrawal_that_does_not_exist_is_not_found(client: Client) -> None:
    """An identifier that matches nothing is a 404, not a silent success."""
    admin = make_admin()

    response = _reconcile(
        client,
        admin,
        uuid.uuid4(),
        outcome="settled",
        provider_evidence_reference="BCA-STMT-1",
        note="Statement line confirms the transfer",
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


@pytest.mark.django_db
def test_reconciling_is_closed_to_everyone_but_an_admin(client: Client) -> None:
    """This endpoint is the only path that can return money from `unknown`."""
    owner = make_verified_user()
    fund(owner, 100_000, key="top_up:reconcile_gate")
    withdrawal = _unknown(owner, amount=45_000)

    response = _reconcile(
        client,
        owner,
        withdrawal.id,
        outcome="failed",
        provider_evidence_reference="BCA-STMT-9",
        note="A user cannot decide their own refund",
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN_ROLE"
    withdrawal.refresh_from_db()
    assert withdrawal.status == WithdrawalStatus.UNKNOWN


@pytest.mark.django_db
def test_the_queue_shows_a_submitted_payout_the_gateway_never_reported_on(
    client: Client,
) -> None:
    """A payout accepted long ago with no callback is work, even though nothing marked it.

    Nothing escalates such a row: the platform accepted the instruction and then
    stopped hearing about it. Waiting for a human to notice is not a control, so the
    queue includes it once its reconciliation window has passed.
    """
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 200_000, key="top_up:queue_stranded")
    stranded = _submitted(owner, amount=30_000)
    Withdrawal.objects.filter(pk=stranded.pk).update(
        requested_at=timezone.now() - timedelta(hours=80)
    )

    response = client.get(QUEUE_URL, headers=auth_headers(admin))

    assert response.status_code == 200
    rows = response.json()["results"]
    assert [row["id"] for row in rows] == [str(stranded.id)]
    assert rows[0]["status"] == WithdrawalStatus.SUBMITTED
    assert rows[0]["age_minutes"] >= 79 * 60


@pytest.mark.django_db
def test_the_queue_hides_a_submitted_payout_that_is_still_within_its_window(
    client: Client,
) -> None:
    """A payout submitted minutes ago is not a problem; it is a payout in progress."""
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 200_000, key="top_up:queue_recent")
    _submitted(owner, amount=30_000)

    response = client.get(QUEUE_URL, headers=auth_headers(admin))

    assert response.status_code == 200
    assert response.json()["results"] == []


@pytest.mark.django_db
def test_a_stranded_submitted_payout_can_be_decided(client: Client) -> None:
    """An overdue submission is escalated and decided in one call, once.

    The escalation is the transition the platform already owns, and it is recorded
    where every escalation is recorded; the decision then runs the ordinary path. A
    queue that lists work an operator cannot act on would be worse than no queue.
    """
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 200_000, key="top_up:decide_stranded")
    stranded = _submitted(owner, amount=30_000)
    Withdrawal.objects.filter(pk=stranded.pk).update(
        requested_at=timezone.now() - timedelta(hours=80)
    )

    response = _reconcile(
        client,
        admin,
        stranded.id,
        outcome="settled",
        provider_evidence_reference="BCA-STMT-20261030-301",
        note="Statement shows the transfer left the bank on the same day",
    )

    assert response.status_code == 200
    stranded.refresh_from_db()
    assert stranded.status == WithdrawalStatus.SETTLED
    assert (
        LedgerTransaction.objects.filter(
            reference_id=stranded.id, event_type="withdrawal_settle"
        ).count()
        == 1
    )
    assert (
        AuditLog.objects.filter(
            action=AuditAction.PAYMENT_RECONCILIATION_REQUIRED, object_id=stranded.id
        ).count()
        == 1
    )
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_submitted_payout_inside_its_window_cannot_be_decided(client: Client) -> None:
    """A recent submission is not reconciled; it is expected to report for itself."""
    admin = make_admin()
    owner = make_verified_user()
    fund(owner, 200_000, key="top_up:decide_recent")
    recent = _submitted(owner, amount=30_000)

    response = _reconcile(
        client,
        admin,
        recent.id,
        outcome="failed",
        provider_evidence_reference="BCA-STMT-20261030-302",
        note="Deciding a payout that was just submitted",
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "WITHDRAWAL_NOT_RECONCILABLE"
    recent.refresh_from_db()
    assert recent.status == WithdrawalStatus.SUBMITTED
