"""Wallet identity records and the double-entry ledger.

`Wallet` is an identity row with no balance column: every figure is derived from
`LedgerEntry`. The ledger is split across three tables so that conservation of
funds holds by construction:

* `LedgerAccount` is an account in the accounting sense — a named pot whose
  balance is the sum of its entries. It is created once per code.
* `LedgerTransaction` is the journal header: one business event and one
  idempotency key, unique at the database level so a retried gateway callback
  cannot post the same movement twice.
* `LedgerEntry` is one line of that event, a debit or a credit of one amount
  against one account.

Nothing here sums a balance. `apps.wallet.ledger.SIGNED_AMOUNT` is the single
expression of the sign rule, and `account_balance` plus `apps.wallet.services`
both derive their figures from it.
"""

from __future__ import annotations

import uuid

from django.core.exceptions import ImproperlyConfigured
from django.db import models
from django.db.models.functions import Cast, Concat
from django.utils import timezone


class Wallet(models.Model):
    """One wallet per account, created exactly once at registration."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField("accounts.User", on_delete=models.CASCADE, related_name="wallet")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        """Return a human-readable identifier for the wallet."""
        return f"wallet {self.id} for {self.user_id}"


class AccountType(models.TextChoices):
    """The five ledger account categories, by their wire values."""

    USER_AVAILABLE = "user_available", "User available"
    USER_ESCROW = "user_escrow", "User escrow"
    PLATFORM_COMMISSION = "platform_commission", "Platform commission"
    WITHDRAWAL_CLEARING = "withdrawal_clearing", "Withdrawal clearing"
    EXTERNAL_GATEWAY = "external_gateway", "External gateway"


class EventType(models.TextChoices):
    """Ledger journal event types, lowercase to match their wire values."""

    TOP_UP = "top_up", "Top-up"
    ESCROW_HOLD = "escrow_hold", "Escrow hold"
    ESCROW_RELEASE = "escrow_release", "Escrow release"
    COMMISSION = "commission", "Commission"
    ESCROW_REFUND = "escrow_refund", "Escrow refund"
    WITHDRAWAL_RESERVE = "withdrawal_reserve", "Withdrawal reserve"
    WITHDRAWAL_SETTLE = "withdrawal_settle", "Withdrawal settle"
    WITHDRAWAL_REVERSAL = "withdrawal_reversal", "Withdrawal reversal"


class Direction(models.TextChoices):
    """Which side of the journal a line sits on.

    Credit increases a balance and debit decreases it, matching the rule that
    `available_balance` is total credits minus total debits. Keeping explicit
    debit and credit names rather than `+`/`-` makes double-entry postings
    unambiguous to check against the accounting rules they implement.
    """

    DEBIT = "debit", "Debit"
    CREDIT = "credit", "Credit"


class ReferenceType(models.TextChoices):
    """What a journal refers to, allowing direct filtering without joins.

    A closed vocabulary for the same reason `event_type` is one: the ledger
    history `quest_id` filter reads this column, so a typo would silently
    return no rows instead of failing.
    """

    QUEST = "quest", "Quest"
    PAYMENT_TRANSACTION = "payment_transaction", "Payment transaction"
    WITHDRAWAL = "withdrawal", "Withdrawal"


class LedgerAccount(models.Model):
    """A named pot whose balance is the sum of its entries."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # The identity an operator reads in a statement: `USER_AVAILABLE:<uuid>`,
    # `USER_ESCROW:<uuid>`, or one of the three bare system codes.
    code = models.CharField(max_length=96, unique=True)
    account_type = models.CharField(max_length=32, choices=AccountType.choices)
    user = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="ledger_accounts",
    )
    # A plain column until `apps.quests.Quest` is defined; once `Quest` exists, a
    # migration adds the foreign-key constraint without moving data, because the
    # values already match.
    quest_id = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Database ordering and integrity constraints for ledger accounts."""

        ordering = ["code"]
        constraints = [
            # The code prefix and `account_type` state the same fact, so a row
            # that disagrees with itself is refused rather than trusted. This is
            # the constraint that stops `USER_AVAILABLE:<id>` being typed as a
            # platform account, which would move a user's money into revenue.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        account_type=AccountType.USER_AVAILABLE,
                        code__startswith="USER_AVAILABLE:",
                    )
                    | models.Q(
                        account_type=AccountType.USER_ESCROW,
                        code__startswith="USER_ESCROW:",
                    )
                    | models.Q(
                        account_type__in=[
                            AccountType.PLATFORM_COMMISSION,
                            AccountType.WITHDRAWAL_CLEARING,
                            AccountType.EXTERNAL_GATEWAY,
                        ],
                        code__in=[
                            "PLATFORM_COMMISSION",
                            "WITHDRAWAL_CLEARING",
                            "EXTERNAL_GATEWAY",
                        ],
                    )
                ),
                name="ledger_account_code_matches_its_type",
            ),
            # An escrow account names both its quest and the Quest Giver who
            # funded it: the wallet summary attributes `held_balance` to that
            # caller, so an escrow with no owner is money reported as nobody's.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        account_type=AccountType.USER_AVAILABLE,
                        user__isnull=False,
                    )
                    | models.Q(
                        account_type=AccountType.USER_ESCROW,
                        quest_id__isnull=False,
                        user__isnull=False,
                    )
                    | models.Q(
                        account_type__in=[
                            AccountType.PLATFORM_COMMISSION,
                            AccountType.WITHDRAWAL_CLEARING,
                            AccountType.EXTERNAL_GATEWAY,
                        ],
                        user__isnull=True,
                        quest_id__isnull=True,
                    )
                ),
                name="ledger_account_owner_matches_its_type",
            ),
            # The prefix constraint above proves the code and the type agree. This
            # proves the suffix names the row's own owner, so a statement cannot
            # read `USER_AVAILABLE:<A>` on a row that pays B. Without it the only
            # guard is `_account`, which is a Python convention rather than a
            # database fact.
            models.CheckConstraint(
                condition=(
                    ~models.Q(account_type=AccountType.USER_AVAILABLE)
                    | models.Q(
                        code=Concat(
                            models.Value("USER_AVAILABLE:"),
                            Cast("user_id", output_field=models.CharField()),
                        )
                    )
                ),
                name="ledger_account_code_names_its_user",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(account_type=AccountType.USER_ESCROW)
                    | models.Q(
                        code=Concat(
                            models.Value("USER_ESCROW:"),
                            Cast("quest_id", output_field=models.CharField()),
                        )
                    )
                ),
                name="ledger_account_code_names_its_quest",
            ),
        ]

    def __str__(self) -> str:
        """Return the unique account code."""
        return self.code


class LedgerTransaction(models.Model):
    """The journal header: one business event, one idempotency key."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_type = models.CharField(max_length=32, choices=EventType.choices)
    # What the event is about, so ledger history queries can filter by quest
    # without joining the quest tables: `quest`, `payment_transaction`,
    # `withdrawal`, or empty.
    reference_type = models.CharField(
        max_length=32, blank=True, default="", choices=ReferenceType.choices
    )
    reference_id = models.UUIDField(null=True, blank=True, db_index=True)
    # The guarantee, not a convention: a retried callback that reuses its key
    # hits this index instead of posting a second movement.
    idempotency_key = models.CharField(max_length=128, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Database ordering, indexes, and constraints for ledger journals."""

        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["event_type", "-created_at"], name="journal_event_idx"),
            models.Index(fields=["reference_type", "reference_id"], name="journal_reference_idx"),
        ]
        constraints = [
            # `choices` guards the API; this guards every other write path.
            # Ledger history queries filter on `event_type`, so a value outside
            # the enum produces a row those queries can never return.
            models.CheckConstraint(
                condition=models.Q(event_type__in=EventType.values),
                name="journal_event_type_is_from_the_catalogue",
            ),
            # Same argument as `event_type`: the ledger history `quest_id`
            # filter reads this column, so a typo would return no rows instead
            # of failing.
            models.CheckConstraint(
                condition=models.Q(reference_type="")
                | models.Q(reference_type__in=ReferenceType.values),
                name="journal_reference_type_is_from_the_catalogue",
            ),
            # A reference id without a type cannot be filtered on, and a type
            # without an id names nothing.
            models.CheckConstraint(
                condition=(
                    models.Q(reference_type="", reference_id__isnull=True)
                    | models.Q(reference_id__isnull=False) & ~models.Q(reference_type="")
                ),
                name="journal_reference_is_named_in_full_or_not_at_all",
            ),
        ]

    def __str__(self) -> str:
        """Return the event type and idempotency key for the journal."""
        return f"{self.event_type} {self.idempotency_key}"


class LedgerEntry(models.Model):
    """One line of a journal: a direction, an amount, and the account it hits."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transaction = models.ForeignKey(
        LedgerTransaction, on_delete=models.CASCADE, related_name="entries"
    )
    account = models.ForeignKey(LedgerAccount, on_delete=models.PROTECT, related_name="entries")
    direction = models.CharField(max_length=8, choices=Direction.choices)
    # Whole rupiah, so an integer is exact. A decimal would invite a rounding
    # rule into a system whose first invariant is that value is conserved.
    amount = models.BigIntegerField()
    # Allocated from a PostgreSQL sequence by `post_journal`, so the order is
    # total and monotonic across concurrent writers. Wallet summaries build
    # `ledger_range` from the lowest and highest `seq`, and history queries
    # paginate on it.
    seq = models.BigIntegerField(unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Database ordering, indexes, and constraints for ledger entries."""

        ordering = ["seq"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="ledger_entry_amount_is_positive",
            ),
            # A balance is `credits - debits`, so an unknown direction silently
            # contributes to neither and a mistyped line vanishes from every
            # total while still balancing the journal.
            models.CheckConstraint(
                condition=models.Q(direction__in=Direction.values),
                name="ledger_entry_direction_is_known",
            ),
        ]
        indexes = [
            models.Index(fields=["account", "seq"], name="entry_account_seq_idx"),
        ]

    def __str__(self) -> str:
        """Return a summary of the entry direction, amount, and account."""
        return f"{self.direction} {self.amount} {self.account_id}"


class PaymentStatus(models.TextChoices):
    """Lifecycle states of a top-up payment instruction."""

    PENDING = "pending", "Pending"
    PAID = "paid", "Paid"
    FAILED = "failed", "Failed"
    EXPIRED = "expired", "Expired"


class SettlementState(models.TextChoices):
    """Gateway settlement state, kept separate from the local payment status.

    This stops a client equating "our record says paid" with "the gateway says
    settled". `LATE_SETTLED` is a success that arrived after the local
    instruction expired — real money, honoured rather than discarded.
    """

    UNSETTLED = "unsettled", "Unsettled"
    SETTLED = "settled", "Settled"
    LATE_SETTLED = "late_settled", "Late settled"
    RECONCILING = "reconciling", "Reconciling"


class PaymentMethod(models.TextChoices):
    """Supported sandbox payment channels for top-up requests."""

    QRIS = "qris", "QRIS"
    BANK_TRANSFER = "bank_transfer", "Bank transfer"
    EWALLET = "ewallet", "E-wallet"


#: Allowed top-up amount bounds, whole rupiah only.
MIN_TOP_UP_AMOUNT = 10_000
MAX_TOP_UP_AMOUNT = 10_000_000


class PaymentTransaction(models.Model):
    """One top-up instruction and what the gateway said about it.

    The wallet balance is not touched by the request that creates this row: money
    moves only when the gateway confirms settlement. That separation is what
    makes "balance increases after payment succeeds" and "not twice" both true.

    `gateway_reference` is unique so a second callback for the same instruction
    resolves to this row rather than creating another. `event_seq` is the polling
    watermark handed to a client, `0` before any event.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name="payments")
    # Set when the settlement posts, so the payment and its money are linked.
    ledger_transaction = models.ForeignKey(
        LedgerTransaction,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    gateway = models.CharField(max_length=32)
    gateway_reference = models.CharField(max_length=128, unique=True)
    amount = models.BigIntegerField()
    currency = models.CharField(max_length=3, default="IDR")
    payment_method = models.CharField(max_length=16, choices=PaymentMethod.choices)
    status = models.CharField(
        max_length=16,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING,
    )
    settlement_state = models.CharField(
        max_length=16,
        choices=SettlementState.choices,
        default=SettlementState.UNSETTLED,
    )
    # The polling watermark: the sequence of the newest gateway event applied to
    # this payment.
    event_seq = models.BigIntegerField(default=0)
    expires_at = models.DateTimeField(null=True, blank=True)
    # `paid_at` on the wire; the gateway's own settlement time.
    received_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Database ordering, indexes, and constraints for payment transactions."""

        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["wallet", "-created_at"], name="pay_wallet_idx"),
            models.Index(fields=["status", "-created_at"], name="pay_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=MIN_TOP_UP_AMOUNT)
                & models.Q(amount__lte=MAX_TOP_UP_AMOUNT),
                name="payment_amount_within_bounds",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=PaymentStatus.values),
                name="payment_status_is_from_the_catalogue",
            ),
            models.CheckConstraint(
                condition=models.Q(settlement_state__in=SettlementState.values),
                name="payment_settlement_state_is_from_the_catalogue",
            ),
            # The settlement status column must not claim settlement without the
            # journal that proves it. `settled` and `late_settled` both mean
            # money was credited, so both name a ledger row; `unsettled` and
            # `reconciling` mean it was not.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        settlement_state__in=[
                            SettlementState.SETTLED,
                            SettlementState.LATE_SETTLED,
                        ],
                        ledger_transaction__isnull=False,
                    )
                    | ~models.Q(
                        settlement_state__in=[
                            SettlementState.SETTLED,
                            SettlementState.LATE_SETTLED,
                        ]
                    )
                ),
                name="payment_settlement_names_its_ledger_row",
            ),
            # A paid payment carries the ledger row that credited it and the time
            # the gateway reported; an unpaid one carries neither. Without this a
            # `paid` row could name no money movement, which is the one shape the
            # whole flow exists to rule out.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status=PaymentStatus.PAID,
                        ledger_transaction__isnull=False,
                        received_at__isnull=False,
                    )
                    | (
                        ~models.Q(status=PaymentStatus.PAID)
                        & models.Q(ledger_transaction__isnull=True)
                    )
                ),
                name="payment_paid_state_names_its_ledger_row",
            ),
        ]

    def __str__(self) -> str:
        """Return a summary of the payment reference and status."""
        return f"payment {self.gateway_reference} {self.status}"


class WebhookDisposition(models.TextChoices):
    """What a callback turned out to be, stored once (see `WebhookEvent`).

    This is the single fact the response body is derived from. Before it existed,
    the event's fate was spread across `applied`, `reconciliation_state`, and five
    response constructors that could disagree — and one of them answered
    `settlement: settled` for a payment that was never credited.
    """

    APPLIED_SETTLED = "applied_settled", "Applied, settled"
    APPLIED_UNSETTLED = "applied_unsettled", "Applied, nothing settled"
    PENDING = "pending", "Pending"
    DUPLICATE = "duplicate", "Duplicate"
    DUPLICATE_UNSETTLED = "duplicate_unsettled", "Duplicate, nothing settled"
    LATE_SETTLEMENT = "late_settlement", "Late settlement"
    UNKNOWN_REFERENCE = "unknown_reference", "Unknown reference"
    AMOUNT_MISMATCH = "amount_mismatch", "Amount mismatch"
    CURRENCY_MISMATCH = "currency_mismatch", "Currency mismatch"
    SETTLED_AFTER_FAILURE = "settled_after_failure", "Settled after failure"
    FAILURE_AFTER_SETTLEMENT = "failure_after_settlement", "Failure after settlement"


#: The two domain facts of every disposition, in one table.
#:
#: `applied` — the event posted a financial change. `reconciling` — it leaves work
#: for a human or a job, so it is queued rather than finished.
#:
#: One table because four things must agree about these facts: the two model
#: constraints below, the handler's `applied` write, and the handler's escalation
#: decision. Deriving all four from here is what stops them drifting.
DISPOSITION_FACTS: dict[str, tuple[bool, bool]] = {
    WebhookDisposition.APPLIED_SETTLED: (True, False),
    WebhookDisposition.APPLIED_UNSETTLED: (True, False),
    # `PENDING` records that a payment exists and moves nothing, so it is not
    # applied — the column means "posted a financial change", not "was accepted".
    WebhookDisposition.PENDING: (False, False),
    WebhookDisposition.DUPLICATE: (False, False),
    WebhookDisposition.DUPLICATE_UNSETTLED: (False, False),
    WebhookDisposition.LATE_SETTLEMENT: (False, True),
    WebhookDisposition.UNKNOWN_REFERENCE: (False, True),
    WebhookDisposition.AMOUNT_MISMATCH: (False, True),
    WebhookDisposition.CURRENCY_MISMATCH: (False, True),
    WebhookDisposition.SETTLED_AFTER_FAILURE: (False, True),
    WebhookDisposition.FAILURE_AFTER_SETTLEMENT: (False, True),
}

if set(DISPOSITION_FACTS) != set(WebhookDisposition.values):
    raise ImproperlyConfigured(
        "Every WebhookDisposition needs a DISPOSITION_FACTS row. "
        f"Missing: {sorted(set(WebhookDisposition.values) - set(DISPOSITION_FACTS))}"
    )

#: Dispositions that posted a financial change.
APPLIED_DISPOSITIONS = frozenset(
    disposition for disposition, (applied, _) in DISPOSITION_FACTS.items() if applied
)

#: Dispositions that need a human or a job. Anything else is finished business.
NEEDS_RECONCILIATION = frozenset(
    disposition for disposition, (_, reconciling) in DISPOSITION_FACTS.items() if reconciling
)

#: Sorted so the emitted constraint text is deterministic — a set iteration order
#: would make `makemigrations --check` report a spurious change on every run.
_APPLIED_FOR_CONSTRAINT = sorted(APPLIED_DISPOSITIONS)


class WebhookEvent(models.Model):
    """One provider callback, stored before it is judged.

    Stored independently of the payment so three cases stay recoverable: a
    duplicate delivery, a late settlement, and a reference the platform has never
    seen. `event_id` is unique, which is what makes a repeated delivery a
    `duplicate` answer rather than a second credit.

    `payment` is nullable because an unknown reference is a legitimate event: it
    is recorded and queued, not dropped. It also links the event to the payment
    when a second event names an already-applied reference.

    `disposition` is written once, at the moment the handler decides, and the
    response body is derived from it. A single field rather than a pair
    (`applied` + `reconciliation_state`) because a pair can disagree, and the one
    thing this table must never do is say `settled` about money that never moved.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment = models.ForeignKey(
        PaymentTransaction,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="webhook_events",
    )
    event_id = models.CharField(max_length=128, unique=True)
    event_type = models.CharField(max_length=32)
    reference = models.CharField(max_length=128, db_index=True)
    payload = models.JSONField(default=dict)
    # Whether this event posted a financial change. Derived from `disposition` by
    # the handler, so the two cannot disagree.
    applied = models.BooleanField(default=False)
    disposition = models.CharField(
        max_length=32,
        choices=WebhookDisposition.choices,
        blank=True,
        default="",
    )
    applied_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Database ordering, indexes, and constraints for webhook events."""

        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["reference", "-created_at"], name="wh_ref_idx"),
            models.Index(
                fields=["disposition", "-created_at"],
                name="wh_disposition_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(disposition="")
                | models.Q(disposition__in=WebhookDisposition.values),
                name="webhook_disposition_is_from_the_catalogue",
            ),
            # `applied` means the event posted a financial change, so only the
            # dispositions that post one may set it. The list is derived from
            # `DISPOSITION_FACTS`, so this constraint and the handler's write
            # cannot disagree about which those are.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        applied=True,
                        disposition__in=_APPLIED_FOR_CONSTRAINT,
                    )
                    | models.Q(applied=False) & ~models.Q(disposition__in=_APPLIED_FOR_CONSTRAINT)
                ),
                name="webhook_applied_matches_its_disposition",
            ),
            # The other half of the same pair: `applied` and its timestamp are one
            # fact, so a row that posted a change names when, and a row that did
            # not names nothing. Without this a direct ORM write can set
            # `applied=True` with no time, which no reader can interpret.
            models.CheckConstraint(
                condition=models.Q(applied=True, applied_at__isnull=False)
                | models.Q(applied=False, applied_at__isnull=True),
                name="webhook_applied_time_matches_its_flag",
            ),
        ]

    def __str__(self) -> str:
        """Return the webhook event identifier and type."""
        return f"webhook {self.event_id} {self.event_type}"


class WithdrawalStatus(models.TextChoices):
    """Lifecycle states of a wallet withdrawal request."""

    REQUESTED = "requested", "Requested"
    RESERVED = "reserved", "Reserved"
    SUBMITTED = "submitted", "Submitted"
    SETTLED = "settled", "Settled"
    FAILED = "failed", "Failed"
    UNKNOWN = "unknown", "Unknown"


#: The states in which a withdrawal still holds money, so a second request must be
#: refused. `settled` and `failed` are terminal and release that block.
IN_FLIGHT_STATUSES = (
    WithdrawalStatus.REQUESTED,
    WithdrawalStatus.RESERVED,
    WithdrawalStatus.SUBMITTED,
    WithdrawalStatus.UNKNOWN,
)

#: Minimum allowed withdrawal amount, in whole rupiah (Rp10.000).
MIN_WITHDRAWAL_AMOUNT = 10_000

#: The partial unique index that enforces "one withdrawal in flight per wallet".
#: Defined here beside the constraint that creates it, so the name exists once:
#: the lost-race handler in `withdrawals.py` matches on it, and a rename there
#: would silently turn a 409 back into a 500.
IN_FLIGHT_CONSTRAINT = "one_withdrawal_in_flight_per_wallet"


class Withdrawal(models.Model):
    """A payout request and its progress through the gateway.

    The row exists from the moment the request is accepted, because a request
    that timed out is a real financial position rather than an error: the money
    has left the available balance and the platform cannot tell whether the bank
    paid it. That is why `unknown` is a state and not a failure, and why nothing
    here returns funds on a timeout.

    The full account number is deliberately not stored. It is sent to the gateway
    once, at submission, and every response and audit entry shows the last four
    digits; keeping the rest would make this table a second copy of banking
    details that nothing afterwards needs.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name="withdrawals")
    # The reserve journal. Null while the row is still `requested`, which exists
    # only inside the request transaction and is never observed after commit.
    ledger_transaction = models.ForeignKey(
        LedgerTransaction,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="withdrawals",
    )
    amount = models.BigIntegerField()
    bank_code = models.CharField(max_length=16)
    account_number_last4 = models.CharField(max_length=4)
    account_holder_name = models.CharField(max_length=80)
    status = models.CharField(
        max_length=16,
        choices=WithdrawalStatus.choices,
        default=WithdrawalStatus.REQUESTED,
    )
    # The gateway's own identifier, unique so two withdrawals cannot claim the
    # same payout.
    provider_reference = models.CharField(max_length=128, null=True, blank=True)
    # Reused on every client retry of the same request, so it is the identity a
    # reconciliation run matches against.
    idempotency_key = models.CharField(max_length=128)
    failure_reason = models.CharField(max_length=32, blank=True, default="")
    failure_detail = models.CharField(max_length=255, blank=True, default="")
    requested_at = models.DateTimeField(default=timezone.now)
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        """Database ordering, indexes, and constraints for withdrawals."""

        ordering = ["-requested_at"]
        indexes = [
            models.Index(fields=["wallet", "-requested_at"], name="wd_wallet_idx"),
            models.Index(fields=["status", "-requested_at"], name="wd_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=MIN_WITHDRAWAL_AMOUNT),
                name="withdrawal_meets_the_minimum",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=WithdrawalStatus.values),
                name="withdrawal_status_is_from_the_catalogue",
            ),
            # A terminal withdrawal says when it ended; a live one does not.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status__in=[
                            WithdrawalStatus.SETTLED,
                            WithdrawalStatus.FAILED,
                        ],
                        settled_at__isnull=False,
                    )
                    | (
                        ~models.Q(
                            status__in=[
                                WithdrawalStatus.SETTLED,
                                WithdrawalStatus.FAILED,
                            ]
                        )
                        & models.Q(settled_at__isnull=True)
                    )
                ),
                name="withdrawal_terminal_state_has_a_timestamp",
            ),
            # A failure reason belongs to a failure and to nothing else, so a
            # settled payout cannot carry a reason a reader would trust.
            models.CheckConstraint(
                condition=(models.Q(status=WithdrawalStatus.FAILED) & ~models.Q(failure_reason=""))
                | (~models.Q(status=WithdrawalStatus.FAILED) & models.Q(failure_reason="")),
                name="withdrawal_failure_reason_only_when_failed",
            ),
            # One withdrawal in flight per wallet. A partial unique index rather
            # than a check-then-insert, so two concurrent requests cannot both
            # pass the check.
            models.UniqueConstraint(
                fields=["wallet"],
                condition=models.Q(status__in=IN_FLIGHT_STATUSES),
                name=IN_FLIGHT_CONSTRAINT,
            ),
            models.UniqueConstraint(
                fields=["provider_reference"],
                condition=models.Q(provider_reference__isnull=False),
                name="withdrawal_provider_reference_is_unique",
            ),
            models.UniqueConstraint(
                fields=["idempotency_key"],
                name="withdrawal_idempotency_key_is_unique",
            ),
        ]

    def __str__(self) -> str:
        """Return a summary of the withdrawal identifier, status, and amount."""
        return f"withdrawal {self.id} {self.status} {self.amount}"
