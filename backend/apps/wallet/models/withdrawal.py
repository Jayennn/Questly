"""Money out: one attempt to move funds from a wallet to a bank account."""

import uuid

from django.db import models
from django.db.models import Q

from apps.users.models import User
from apps.wallet.enums import WithdrawalStatus
from apps.wallet.models.bank_account import BankAccount


class Withdrawal(models.Model):
    """One attempt to move money from a wallet to a bank account.

    The destination is **copied onto the row**, not referenced from a saved
    account. A financial record has to say where the money went at the time it
    went there; a saved account that the user later edits must not rewrite the
    history of a payout that already happened.

    `bank_account` is provenance and nothing else: it names the saved account the
    details were copied from, and it is `SET_NULL` so deleting the saved account
    cannot take the payout history with it. The four copied columns are the
    record; if they and the FK ever disagree, they are right.

    `account_holder_name` is the name that must match the verified identity. The
    service compares it against the approved submission's `legal_name` and
    refuses a mismatch: a payout to a name the platform has not verified is how
    money laundering looks from the outside.

    `amount` is what the user asked to send; `fee` is the platform's charge, taken
    from the same balance in the same posting; `total_debited` is their sum and is
    stored so the ledger legs can be checked against the row rather than
    recomputed from a rate that may since have changed.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="withdrawals",
    )
    bank_account = models.ForeignKey(
        BankAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="withdrawals",
    )

    amount = models.DecimalField(max_digits=14, decimal_places=2)
    fee = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_debited = models.DecimalField(max_digits=14, decimal_places=2)

    bank_code = models.CharField(max_length=16)
    account_number = models.CharField(max_length=32)
    account_holder_name = models.CharField(max_length=150)

    status = models.CharField(
        max_length=16,
        choices=WithdrawalStatus.choices,
        default=WithdrawalStatus.PROCESSING,
    )

    provider = models.CharField(max_length=32, default="xendit")
    provider_ref = models.CharField(max_length=128, unique=True)
    external_id = models.CharField(max_length=128, unique=True)

    failure_code = models.CharField(max_length=64, blank=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    # An Admin resolving a payout the gateway never answered (E-66).
    #
    # Four columns rather than a JSON blob because each is read on its own: the
    # queue shows who decided and when, support searches by the reference the
    # operator copied from the gateway's dashboard, and the note is the reason a
    # human gave — which is the part an audit trail exists to keep.
    #
    # `reconciled_at` is the discriminator: a row with it set was decided by a
    # person, not by a callback, and that is what makes the two traceable to
    # different sources.
    reconciled_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="withdrawals_reconciled",
    )
    reconciled_at = models.DateTimeField(null=True, blank=True)
    # The id the operator read off the provider. Not the gateway's payout id we
    # may already hold: it is the *evidence* for the decision, and it is allowed
    # to be the reference the platform itself sent.
    reconciliation_reference = models.CharField(max_length=128, blank=True)
    reconciliation_note = models.CharField(max_length=500, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="withdrawal_amount_positive",
            ),
            models.CheckConstraint(
                condition=Q(fee__gte=0),
                name="withdrawal_fee_not_negative",
            ),
            # One in-flight withdrawal per identical request.
            #
            # The gateway mints a payout per call and our idempotency key is the
            # withdrawal's own id, so two rows for the same money are two real
            # payouts. A retry that arrives after a slow first request would
            # otherwise create exactly that.
            #
            # Scoped by amount *and* destination, not by user alone: a user with
            # a sufficient balance may legitimately have two different
            # withdrawals in flight, and only an identical one is a retry.
            #
            # Enforced here rather than by a check-then-insert in the service,
            # because that pattern races: two concurrent requests both read "no
            # in-flight row" and both insert.
            models.UniqueConstraint(
                fields=["user", "amount", "bank_code", "account_number"],
                condition=Q(status=WithdrawalStatus.PROCESSING),
                name="withdrawal_one_in_flight_per_request",
            ),
        ]

    def __str__(self) -> str:
        return f"Withdrawal({self.external_id} {self.status} {self.amount})"
