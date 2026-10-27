"""Withdrawal state transitions and reconciliation tests.

The central invariant under test is that an unknown payout outcome is never
treated as a failure: funds remain reserved in the withdrawal clearing account,
nothing is reversed automatically, and only a definite settlement or failure
moves the money.
"""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction

from apps.accounts.exceptions import ApiError
from apps.accounts.models import User
from apps.wallet.ledger import (
    EventType,
    account_balance,
    external_gateway_account,
    user_available_account,
    withdrawal_clearing_account,
)
from apps.wallet.models import (
    MIN_WITHDRAWAL_AMOUNT,
    LedgerTransaction,
    Withdrawal,
    WithdrawalStatus,
)
from apps.wallet.withdrawals import (
    Destination,
    PayoutOutcome,
    PayoutResult,
    fail,
    mark_unknown,
    request_withdrawal,
    settle,
    submit,
)
from tests.escrow.ledger_assertions import assert_money_is_conserved
from tests.factories import fund, make_user

DESTINATION = Destination(
    bank_code="BCA",
    account_number="1234567890123",
    account_holder_name="Rani Puspita",
)


def _reserved(user: User, amount: int = 45_000, key: str = "wd:1") -> Withdrawal:
    """Fund `user` and create a reserved withdrawal for downstream state tests."""
    fund(user, amount, key=f"top_up:{key}")
    return request_withdrawal(
        user=user,
        amount=amount,
        destination=DESTINATION,
        idempotency_key=key,
    )


# --- request and reserve -----------------------------------------------------


@pytest.mark.django_db
def test_a_request_reserves_the_funds_before_the_gateway_is_called() -> None:
    """Verify requesting a withdrawal debits available and credits clearing."""
    user = make_user()

    withdrawal = _reserved(user)

    assert withdrawal.status == WithdrawalStatus.RESERVED
    assert withdrawal.amount == 45_000
    assert withdrawal.provider_reference is None
    assert withdrawal.ledger_transaction is not None
    assert account_balance(user_available_account(user)) == 0
    assert account_balance(withdrawal_clearing_account()) == 45_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_the_full_account_number_is_never_stored() -> None:
    """Only the last four digits are kept; the rest has no reader."""
    user = make_user()

    withdrawal = _reserved(user)

    assert withdrawal.account_number_last4 == "0123"
    stored = {field.name for field in Withdrawal._meta.get_fields()}
    assert "account_number" not in stored
    assert "1234567890123" not in str(withdrawal.__dict__)


@pytest.mark.django_db
def test_a_withdrawal_below_the_minimum_is_refused() -> None:
    """Verify a withdrawal below the minimum allowed amount is rejected with 400."""
    user = make_user()
    fund(user, 50_000)

    with pytest.raises(ApiError) as caught:
        request_withdrawal(
            user=user,
            amount=MIN_WITHDRAWAL_AMOUNT - 1,
            destination=DESTINATION,
            idempotency_key="wd:small",
        )

    assert caught.value.code == "VALIDATION_ERROR"
    assert caught.value.status_code == 400


@pytest.mark.django_db
def test_a_withdrawal_beyond_the_balance_is_refused() -> None:
    """Verify requesting a withdrawal beyond balance fails with 400."""
    user = make_user()
    fund(user, 20_000)

    with pytest.raises(ApiError) as caught:
        request_withdrawal(
            user=user,
            amount=45_000,
            destination=DESTINATION,
            idempotency_key="wd:poor",
        )

    assert caught.value.code == "INSUFFICIENT_BALANCE"
    assert caught.value.status_code == 400
    assert Withdrawal.objects.count() == 0


@pytest.mark.django_db
def test_a_second_withdrawal_in_flight_is_refused() -> None:
    """Verify a user with an in-flight withdrawal cannot start a second one."""
    user = make_user()
    _reserved(user, amount=45_000)

    with pytest.raises(ApiError) as caught:
        request_withdrawal(
            user=user,
            amount=10_000,
            destination=DESTINATION,
            idempotency_key="wd:2",
        )

    assert caught.value.code == "WITHDRAWAL_IN_PROGRESS"
    assert caught.value.status_code == 409


@pytest.mark.django_db
def test_the_same_idempotency_key_returns_the_same_withdrawal() -> None:
    """Verify retrying a withdrawal with the same key returns the existing row."""
    user = make_user()
    first = _reserved(user)

    second = request_withdrawal(
        user=user,
        amount=first.amount,
        destination=DESTINATION,
        idempotency_key="wd:1",
    )

    assert second.pk == first.pk
    assert Withdrawal.objects.count() == 1
    assert account_balance(withdrawal_clearing_account()) == 45_000


@pytest.mark.django_db
def test_the_same_key_with_a_different_amount_is_refused() -> None:
    """A changed request under the same key is a client bug, not a replay."""
    user = make_user()
    fund(user, 90_000)
    request_withdrawal(user=user, amount=45_000, destination=DESTINATION, idempotency_key="wd:1")

    with pytest.raises(ApiError) as caught:
        request_withdrawal(
            user=user, amount=10_000, destination=DESTINATION, idempotency_key="wd:1"
        )

    assert caught.value.code == "IDEMPOTENCY_KEY_REUSED"


# --- gateway outcomes --------------------------------------------------------


@pytest.mark.django_db
def test_an_accepted_submission_stores_the_provider_reference() -> None:
    """Verify an accepted submission moves to `submitted` and stays in clearing."""
    user = make_user()
    withdrawal = _reserved(user)

    submitted = submit(
        withdrawal,
        PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="xendit-abc"),
    )

    assert submitted.status == WithdrawalStatus.SUBMITTED
    assert submitted.provider_reference == "xendit-abc"
    # Funds are still in clearing: acceptance is not settlement.
    assert account_balance(withdrawal_clearing_account()) == 45_000


@pytest.mark.django_db
def test_a_definite_rejection_returns_the_funds() -> None:
    """Verify a definite rejection marks the withdrawal failed and reverses funds."""
    user = make_user()
    withdrawal = _reserved(user)

    failed = submit(
        withdrawal,
        PayoutResult(
            outcome=PayoutOutcome.REJECTED,
            failure_reason="invalid_destination",
            failure_detail="The bank rejected the account number.",
        ),
    )

    assert failed.status == WithdrawalStatus.FAILED
    assert failed.failure_reason == "invalid_destination"
    assert failed.settled_at is not None
    assert account_balance(user_available_account(user)) == 45_000
    assert account_balance(withdrawal_clearing_account()) == 0
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_timeout_is_unknown_and_never_returns_the_funds() -> None:
    """Verify an unknown gateway outcome leaves funds reserved in clearing."""
    user = make_user()
    withdrawal = _reserved(user)

    unknown = submit(withdrawal, PayoutResult(outcome=PayoutOutcome.UNKNOWN))

    assert unknown.status == WithdrawalStatus.UNKNOWN
    assert unknown.settled_at is None
    # The money is still out of reach, and still inside the platform.
    assert account_balance(user_available_account(user)) == 0
    assert account_balance(withdrawal_clearing_account()) == 45_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_an_unknown_withdrawal_blocks_another_request() -> None:
    """Verify an `unknown` withdrawal counts as in-flight and blocks new requests."""
    user = make_user()
    withdrawal = _reserved(user)
    submit(withdrawal, PayoutResult(outcome=PayoutOutcome.UNKNOWN))

    with pytest.raises(ApiError) as caught:
        request_withdrawal(
            user=user,
            amount=10_000,
            destination=DESTINATION,
            idempotency_key="wd:again",
        )

    assert caught.value.code == "WITHDRAWAL_IN_PROGRESS"


# --- settlement and reconciliation -------------------------------------------


@pytest.mark.django_db
def test_settling_moves_the_funds_out_of_the_platform() -> None:
    """Verify settling a withdrawal debits clearing and credits the gateway."""
    user = make_user()
    withdrawal = _reserved(user)
    submit(
        withdrawal,
        PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="xendit-1"),
    )

    settled = settle(Withdrawal.objects.get(pk=withdrawal.pk))

    assert settled.status == WithdrawalStatus.SETTLED
    assert settled.settled_at is not None
    assert account_balance(withdrawal_clearing_account()) == 0
    assert account_balance(external_gateway_account()) == 0
    assert_money_is_conserved()


@pytest.mark.django_db
def test_an_unknown_withdrawal_can_be_settled_by_reconciliation() -> None:
    """Verify an `unknown` withdrawal can transition to `settled` once confirmed."""
    user = make_user()
    withdrawal = _reserved(user)
    submit(withdrawal, PayoutResult(outcome=PayoutOutcome.UNKNOWN))

    settled = settle(Withdrawal.objects.get(pk=withdrawal.pk))

    assert settled.status == WithdrawalStatus.SETTLED
    assert account_balance(withdrawal_clearing_account()) == 0
    assert_money_is_conserved()


@pytest.mark.django_db
def test_an_unknown_withdrawal_can_be_failed_by_reconciliation() -> None:
    """The other resolution: the provider confirms the payout never happened."""
    user = make_user()
    withdrawal = _reserved(user)
    submit(withdrawal, PayoutResult(outcome=PayoutOutcome.UNKNOWN))

    failed = fail(
        Withdrawal.objects.get(pk=withdrawal.pk),
        reason="rejected_by_provider",
        detail="Reconciliation found no payout.",
    )

    assert failed.status == WithdrawalStatus.FAILED
    assert account_balance(user_available_account(user)) == 45_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_settled_withdrawal_settles_idempotently() -> None:
    """Verify calling `settle` on an already settled withdrawal posts nothing new.

    The status is read under a row lock, so a duplicate settlement call sees
    `settled` and returns the row without posting another ledger transaction.
    """
    user = make_user()
    withdrawal = _reserved(user)
    submit(
        withdrawal,
        PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="xendit-1"),
    )
    settle(Withdrawal.objects.get(pk=withdrawal.pk))

    again = settle(Withdrawal.objects.get(pk=withdrawal.pk))

    assert again.status == WithdrawalStatus.SETTLED
    assert LedgerTransaction.objects.filter(event_type=EventType.WITHDRAWAL_SETTLE).count() == 1
    assert account_balance(withdrawal_clearing_account()) == 0


@pytest.mark.django_db
def test_a_failed_withdrawal_does_not_block_the_next_one() -> None:
    """Verify that once a withdrawal is `failed`, the user can request a new one."""
    user = make_user()
    withdrawal = _reserved(user)
    submit(
        withdrawal,
        PayoutResult(outcome=PayoutOutcome.REJECTED, failure_reason="rejected_by_provider"),
    )

    second = request_withdrawal(
        user=user,
        amount=45_000,
        destination=DESTINATION,
        idempotency_key="wd:2",
    )

    assert second.status == WithdrawalStatus.RESERVED
    assert second.pk != withdrawal.pk


@pytest.mark.django_db
def test_the_same_key_reused_by_another_user_does_not_leak_the_first_row() -> None:
    """A globally unique key must not hand B the details of A's withdrawal.

    Before this check, B replaying A's key received A's amount, masked destination
    and status in the response body.
    """
    first_user = make_user(email="first@example.com")
    second_user = make_user(email="second@example.com")
    fund(first_user, 45_000, key="top_up:first")
    fund(second_user, 45_000, key="top_up:second")
    request_withdrawal(
        user=first_user,
        amount=45_000,
        destination=DESTINATION,
        idempotency_key="shared",
    )

    with pytest.raises(ApiError) as caught:
        request_withdrawal(
            user=second_user,
            amount=45_000,
            destination=DESTINATION,
            idempotency_key="shared",
        )

    assert caught.value.code == "IDEMPOTENCY_KEY_REUSED"
    assert caught.value.status_code == 409


@pytest.mark.django_db
def test_the_same_key_with_a_different_holder_name_is_refused() -> None:
    """The holder name is part of the request body, so it is part of the identity."""
    user = make_user()
    fund(user, 45_000)
    request_withdrawal(user=user, amount=45_000, destination=DESTINATION, idempotency_key="wd:1")

    with pytest.raises(ApiError) as caught:
        request_withdrawal(
            user=user,
            amount=45_000,
            destination=Destination(
                bank_code="BCA",
                account_number="1234567890123",
                account_holder_name="Someone Else",
            ),
            idempotency_key="wd:1",
        )

    assert caught.value.code == "IDEMPOTENCY_KEY_REUSED"


@pytest.mark.django_db
def test_a_reserved_withdrawal_cannot_be_failed_without_a_synchronous_answer() -> None:
    """Verify `fail()` refuses a `reserved` withdrawal not yet marked `unknown`.

    A reconciler inspecting a `reserved` row with no provider reference cannot
    tell whether the gateway rejected the request or the worker crashed after
    dispatching it, so direct failure without transitioning through `unknown`
    is refused.
    """
    user = make_user()
    withdrawal = _reserved(user)

    with pytest.raises(ApiError) as caught:
        fail(withdrawal, reason="rejected_by_provider")

    assert caught.value.code == "WITHDRAWAL_NOT_RECONCILABLE"
    assert account_balance(withdrawal_clearing_account()) == 45_000


@pytest.mark.django_db
def test_a_synchronous_rejection_does_reverse_a_reserved_withdrawal() -> None:
    """The same transition is allowed when it comes from the submission call."""
    user = make_user()
    withdrawal = _reserved(user)

    failed = submit(
        withdrawal,
        PayoutResult(outcome=PayoutOutcome.REJECTED, failure_reason="invalid_destination"),
    )

    assert failed.status == WithdrawalStatus.FAILED
    assert account_balance(user_available_account(user)) == 45_000


@pytest.mark.django_db(transaction=True)
def test_a_lost_race_on_the_in_flight_index_is_a_409_not_a_500(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify a race on the in-flight index raises 409 WITHDRAWAL_IN_PROGRESS.

    Two concurrent requests with different idempotency keys can both pass the
    application-level `.exists()` pre-check, leaving the database partial
    unique index to stop the second insert. The constraint handler translates
    that `IntegrityError` into `409 WITHDRAWAL_IN_PROGRESS` rather than an
    unhandled 500.

    The pre-check is disabled here so the insert genuinely reaches the index.
    """
    from apps.wallet import withdrawals as module

    monkeypatch.setattr(module, "IN_FLIGHT_STATUSES", ())

    user = make_user()
    fund(user, 90_000, key="top_up:race")
    request_withdrawal(user=user, amount=45_000, destination=DESTINATION, idempotency_key="race:1")

    with pytest.raises(ApiError) as caught:
        request_withdrawal(
            user=user,
            amount=45_000,
            destination=DESTINATION,
            idempotency_key="race:2",
        )

    assert caught.value.code == "WITHDRAWAL_IN_PROGRESS"
    assert caught.value.status_code == 409
    assert Withdrawal.objects.count() == 1
    assert_money_is_conserved()


@pytest.mark.django_db
def test_an_acceptance_after_a_timeout_keeps_the_original_reference() -> None:
    """Verify an existing `provider_reference` is never overwritten later.

    `accepted(ref-1) → unknown → accepted(ref-2)` must keep `ref-1`: once a
    provider reference is recorded on the row, a late callback carrying a
    different identifier must not overwrite the reconciliation anchor.
    """
    user = make_user()
    withdrawal = _reserved(user)
    submit(
        withdrawal,
        PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="ref-1"),
    )
    submit(
        Withdrawal.objects.get(pk=withdrawal.pk),
        PayoutResult(outcome=PayoutOutcome.UNKNOWN),
    )

    submit(
        Withdrawal.objects.get(pk=withdrawal.pk),
        PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="ref-2"),
    )

    row = Withdrawal.objects.get(pk=withdrawal.pk)
    assert row.provider_reference == "ref-1"
    assert row.status == WithdrawalStatus.SUBMITTED


@pytest.mark.django_db
def test_a_reconciler_can_resolve_a_stranded_reserved_withdrawal() -> None:
    """The honest exit for `reserved` with no reference: mark unknown, then decide.

    Before `mark_unknown` was public, a reconciler had to fabricate a gateway
    answer to reach this state.
    """
    user = make_user()
    withdrawal = _reserved(user)

    stranded = mark_unknown(withdrawal, reason="gateway_dispatched_process_died")
    assert stranded.status == WithdrawalStatus.UNKNOWN
    # Funds stay put; nothing is reversed on an unknown outcome.
    assert account_balance(withdrawal_clearing_account()) == 45_000

    resolved = settle(Withdrawal.objects.get(pk=withdrawal.pk))

    assert resolved.status == WithdrawalStatus.SETTLED
    assert account_balance(withdrawal_clearing_account()) == 0
    assert_money_is_conserved()


@pytest.mark.django_db
def test_an_acceptance_without_a_reference_is_unknown_not_submitted() -> None:
    """Verify an `ACCEPTED` result missing a provider reference becomes `unknown`.

    A submitted withdrawal must carry a unique provider reference for
    reconciliation. An acceptance with no identifier cannot be matched by later
    callbacks, so it is routed to `unknown` for manual or scheduled
    reconciliation.
    """
    user = make_user()
    withdrawal = _reserved(user)

    result = submit(withdrawal, PayoutResult(outcome=PayoutOutcome.ACCEPTED))

    assert result.status == WithdrawalStatus.UNKNOWN
    assert result.provider_reference is None
    assert account_balance(withdrawal_clearing_account()) == 45_000


@pytest.mark.django_db
def test_the_reconciliation_audit_names_why_a_row_needs_attention() -> None:
    """The audit row is what an operator reads to know a withdrawal is stuck."""
    from apps.audit.models import AuditAction, AuditLog

    user = make_user()
    withdrawal = _reserved(user)

    mark_unknown(withdrawal, reason="gateway_dispatched_process_died")

    # When a withdrawal enters `unknown`, `withdrawal_submitted` is not written
    # and `payment_reconciliation_required` is recorded as the operator
    # escalation signal.
    entry = AuditLog.objects.get(
        action=AuditAction.PAYMENT_RECONCILIATION_REQUIRED,
        object_id=withdrawal.id,
    )
    assert entry.metadata["reason"] == "gateway_dispatched_process_died"
    assert entry.metadata["amount"] == 45_000


@pytest.mark.django_db
def test_a_reference_conflict_is_escalated_with_both_identifiers() -> None:
    """A second, different reference on an `unknown` row is a contradiction.

    The original is kept because it is the reconciliation anchor, and the
    disagreement is audited so a human can resolve it.
    """
    from apps.audit.models import AuditAction, AuditLog

    user = make_user()
    withdrawal = _reserved(user)
    submit(
        withdrawal,
        PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="ref-1"),
    )
    mark_unknown(Withdrawal.objects.get(pk=withdrawal.pk))
    submit(
        Withdrawal.objects.get(pk=withdrawal.pk),
        PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="ref-2"),
    )

    conflict = AuditLog.objects.get(
        action=AuditAction.PAYMENT_RECONCILIATION_REQUIRED,
        object_id=withdrawal.id,
        metadata__reason="provider_reference_conflict",
    )
    assert conflict.metadata["kept"] == "ref-1"
    assert conflict.metadata["received"] == "ref-2"


@pytest.mark.django_db
def test_the_withdrawal_lifecycle_audits_every_transition() -> None:
    """Verify reserving, submitting, and settling a withdrawal writes audit rows."""
    from apps.audit.models import AuditAction, AuditLog

    user = make_user()
    withdrawal = _reserved(user)
    submit(
        withdrawal,
        PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="ref-1"),
    )
    settle(Withdrawal.objects.get(pk=withdrawal.pk))

    actions = set(AuditLog.objects.filter(object_id=withdrawal.id).values_list("action", flat=True))
    assert actions == {
        AuditAction.WITHDRAWAL_RESERVED,
        AuditAction.WITHDRAWAL_SUBMITTED,
        AuditAction.WITHDRAWAL_SETTLED,
    }


# --- database invariants -----------------------------------------------------


@pytest.mark.django_db
def test_a_terminal_withdrawal_must_carry_its_timestamp() -> None:
    """Verify the database rejects a terminal withdrawal with a null `settled_at`."""
    user = make_user()
    withdrawal = _reserved(user)

    with pytest.raises(IntegrityError), transaction.atomic():
        Withdrawal.objects.filter(pk=withdrawal.pk).update(status=WithdrawalStatus.SETTLED)


@pytest.mark.django_db
def test_a_failure_reason_belongs_only_to_a_failure() -> None:
    """Verify the database rejects `failure_reason` on a non-failed withdrawal."""
    user = make_user()
    withdrawal = _reserved(user)

    with pytest.raises(IntegrityError), transaction.atomic():
        Withdrawal.objects.filter(pk=withdrawal.pk).update(failure_reason="oops")


@pytest.mark.django_db
def test_two_withdrawals_cannot_share_a_provider_reference() -> None:
    """Verify the database enforces uniqueness on `provider_reference` values."""
    first_user = make_user(email="first@example.com")
    second_user = make_user(email="second@example.com")
    first = _reserved(first_user, key="wd:a")
    submit(
        first,
        PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="same-ref"),
    )

    second = _reserved(second_user, key="wd:b")
    with pytest.raises(IntegrityError), transaction.atomic():
        submit(
            second,
            PayoutResult(outcome=PayoutOutcome.ACCEPTED, provider_reference="same-ref"),
        )


@pytest.mark.django_db
def test_a_gateway_timeout_still_raises_the_mandated_escalation() -> None:
    """Verify a timeout during `submit()` audits `payment_reconciliation_required`.

    When a payout call times out, the withdrawal enters `unknown` without
    writing `withdrawal_submitted` and instead logs
    `payment_reconciliation_required` so operators can query and reconcile
    stuck payouts.
    """
    from apps.audit.models import AuditAction, AuditLog

    withdrawal = submit(
        _reserved(make_user()),
        PayoutResult(outcome=PayoutOutcome.UNKNOWN),
    )

    assert withdrawal.status == WithdrawalStatus.UNKNOWN
    assert AuditLog.objects.filter(
        action=AuditAction.PAYMENT_RECONCILIATION_REQUIRED,
        object_id=withdrawal.id,
    ).exists()
    # `withdrawal_submitted` is not written for an unknown outcome.
    assert not AuditLog.objects.filter(
        action=AuditAction.WITHDRAWAL_SUBMITTED,
        object_id=withdrawal.id,
    ).exists()


@pytest.mark.django_db
def test_every_audit_action_written_is_in_the_catalogue() -> None:
    """Verify `AuditAction` contains the exact closed vocabulary of action strings."""
    from apps.audit.models import AuditAction

    documented = {
        "quest_deleted",
        "quest_delete_refused",
        "user_suspended",
        "user_banned",
        "sanction_lifted",
        "report_forwarded",
        "report_resolved",
        "report_rejected",
        "message_deleted",
        "verification_approved",
        "verification_rejected",
        "escrow_held",
        "escrow_released",
        "escrow_refunded",
        "payment_top_up_applied",
        "payment_reconciliation_required",
        "withdrawal_reserved",
        "withdrawal_submitted",
        "withdrawal_settled",
        "withdrawal_failed",
        "withdrawal_reconciled",
        "assignment_cancelled",
        "ktp_document_viewed",
        "ktp_document_purged",
        "session.refresh_replay",
        "verification_review_claimed",
    }

    assert set(AuditAction.values) == documented
