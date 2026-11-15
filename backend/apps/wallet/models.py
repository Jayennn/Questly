"""The ledger.

Money is not stored as a balance anywhere. Every movement is an entry, and a
balance is the sum of the entries against an account. That is deliberate: a
stored balance cannot express a hold, and an imbalance between what was debited
and what was credited becomes invisible the moment the number is kept in a
column.

The tables:

- `Wallet` — an identity record. It has no amount on it.
- `LedgerAccount` — one pot of money, identified by a code such as
  `USER_AVAILABLE:<uuid>`. A user holds exactly one available account.
- `LedgerTransaction` — the journal header: one business event, one
  idempotency key, so a retried write cannot post twice.
- `LedgerEntry` — one line. Debits and credits within a transaction are equal.

`TopUp` sits beside the ledger rather than inside it: it records a request to the
payment gateway and the gateway's answer. The money itself only appears in the
ledger once the gateway says it settled, so a top-up that was never paid leaves
no trace on any balance.

`BankAccount` and `Withdrawal` are the same shape of thing in the other direction:
a saved destination is an input, and a payout is a record. The payout copies the
destination rather than pointing at it, because history must not change when the
saved account does.
"""

import uuid
from decimal import Decimal

from django.db import models
from django.db.models import Q

from apps.users.models import User
from apps.wallet.enums import (
    AccountType,
    EntryDirection,
    EscrowStatus,
    EventType,
    NameCheckedBy,
    TopUpStatus,
    WithdrawalStatus,
)

# Whole rupiah in the API, but two decimal places here so a commission that is
# not a whole number (10 percent of 25 001) has somewhere to live instead of
# being rounded away silently.
MAX_AMOUNT = Decimal("999999999999.99")


class Wallet(models.Model):
    """One per user. Carries no balance; see the module docstring."""

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        User,
        on_delete=models.PROTECT,
        related_name="wallet",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Wallet({self.user.id})"


class LedgerAccount(models.Model):
    """One pot of money.

    `code` is the identity: `USER_AVAILABLE:<user_id>` and so on. It is unique so
    that a second account for the same holder cannot be created by accident,
    which would split a balance across two rows that each look correct.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=128, unique=True)
    account_type = models.CharField(max_length=32, choices=AccountType.choices)
    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ledger_accounts",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("code",)

    def __str__(self) -> str:
        return self.code

    @staticmethod
    def code_for_user_available(user_id: uuid.UUID) -> str:
        return f"USER_AVAILABLE:{user_id}"


class LedgerTransaction(models.Model):
    """The journal header for one business event.

    `idempotency_key` is unique and is what makes a retry safe: the key names the
    event, not the request, so the second attempt finds the first and does
    nothing.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_type = models.CharField(max_length=32, choices=EventType.choices)
    reference_type = models.CharField(max_length=32, blank=True)
    reference_id = models.UUIDField(null=True, blank=True)
    idempotency_key = models.CharField(max_length=255, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "id")

    def __str__(self) -> str:
        return f"{self.event_type} {self.idempotency_key}"


class LedgerEntry(models.Model):
    """One line of a transaction.

    The primary key is an auto-increment integer, and it *is* the ledger
    watermark: monotonic, gap-free enough to page by, and never reused. A client
    can say "everything after 1042" without relying on timestamps that collide.

    Entries are append-only and never addressed by an external client, so a
    bigint key is the right shape here even though the rest of the schema uses
    UUIDs.
    """

    objects = models.Manager()

    id = models.BigAutoField(primary_key=True)
    transaction = models.ForeignKey(
        LedgerTransaction,
        on_delete=models.PROTECT,
        related_name="entries",
    )
    account = models.ForeignKey(
        LedgerAccount,
        on_delete=models.PROTECT,
        related_name="entries",
    )
    direction = models.CharField(max_length=8, choices=EntryDirection.choices)
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        help_text="Always positive; the direction carries the sign.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="ledger_entry_amount_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.direction} {self.amount} {self.account.code}"

    @property
    def seq(self) -> int:
        """The watermark, which is the primary key."""
        return self.id


def signed_amount(direction: str, amount: Decimal) -> Decimal:
    """A credit adds to a balance, a debit subtracts from it.

    The convention is fixed here rather than in each query: `USER_AVAILABLE` is
    credited when money arrives and debited when it leaves, so a balance is the
    sum of signed amounts and nothing else has to know the sign rule.
    """
    return amount if direction == EntryDirection.CREDIT else -amount


class EscrowHold(models.Model):
    """The money a published quest is holding.

    One per quest, enforced by the one-to-one: a second hold for the same quest
    would mean the Quest Giver was charged twice, and the constraint makes that
    impossible rather than merely unlikely.

    `amount` is copied from the quest at publication. It is not read back from
    the quest later, because the quest's `payment_amount` is editable in
    principle and the hold is a record of what was actually taken.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quest = models.OneToOneField(
        "quests.Quest",
        on_delete=models.PROTECT,
        related_name="escrow_hold",
    )
    ledger_account = models.ForeignKey(
        LedgerAccount,
        on_delete=models.PROTECT,
        related_name="escrow_holds",
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(
        max_length=16,
        choices=EscrowStatus.choices,
        default=EscrowStatus.HELD,
    )
    held_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-held_at", "id")

    def __str__(self) -> str:
        return f"{self.quest.id} {self.status} {self.amount}"


class TopUp(models.Model):
    """One attempt to put money into a wallet through the payment gateway.

    The row exists before the money does. `pending` is the state of an invoice
    the user may or may not pay; the balance changes only when a callback says
    `paid`.

    `provider_ref` is the gateway's own id for the payment request, unique, and
    is the idempotency key of the credit it produces. That is what makes a retried
    callback safe: Xendit retries a webhook up to six times, and the second
    delivery must not add the money again.

    `amount` is what the user asked for; `paid_amount` is what the gateway says
    arrived. They are separate because they can differ — a channel fee, a partial
    payment — and the wallet must be credited with what actually settled.

    `qr_string` is the payload the QR encodes. It is stored rather than fetched on
    demand so a user who reopens the screen sees the same code they were paying,
    not a new one.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="top_ups",
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(
        max_length=16,
        choices=TopUpStatus.choices,
        default=TopUpStatus.PENDING,
    )

    provider = models.CharField(max_length=32, default="xendit")
    provider_ref = models.CharField(max_length=128, unique=True)
    external_id = models.CharField(max_length=128, unique=True)

    # The payment instrument, not a link to one: for QRIS this is the payload the
    # code encodes, so the app can draw it on our own screen instead of sending
    # the payer to a page Xendit hosts.
    qr_string = models.TextField(blank=True)
    channel_code = models.CharField(max_length=32, blank=True)

    paid_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_method = models.CharField(max_length=64, blank=True)
    payment_channel = models.CharField(max_length=64, blank=True)

    expires_at = models.DateTimeField(null=True, blank=True)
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
                name="top_up_amount_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"TopUp({self.external_id} {self.status} {self.amount})"


class BankAccount(models.Model):
    """A destination the user saved once, so a withdrawal is two fields.

    Three things this row is **not**:

    - Not the record of where money went. `Withdrawal` copies the destination onto
      itself at creation, so editing or deleting this row cannot rewrite a payout
      that already happened. This is the saved *input*.
    - Not a default. There is no `is_default` column: the user picks the account
      for each withdrawal, because a silent default is how money reaches the wrong
      place when someone is in a hurry.
    - Not proof of ownership beyond `name_checked_by`. Today that is `identity`,
      which means the holder name matched the verified legal name — a string
      comparison against a document a person reviewed, not an inquiry to the bank.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="bank_accounts",
    )

    bank_code = models.CharField(max_length=16)
    account_number = models.CharField(max_length=32)
    account_holder_name = models.CharField(max_length=150)
    name_checked_by = models.CharField(max_length=16, choices=NameCheckedBy.choices)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "-created_at"])]
        constraints = [
            # The same destination saved twice would show as two identical rows in
            # a picker, and a user choosing between them has no way to tell which
            # is which. The number alone is not unique across banks, so the bank
            # is part of the key.
            models.UniqueConstraint(
                fields=["user", "bank_code", "account_number"],
                name="bank_account_unique_destination",
            ),
        ]

    def __str__(self) -> str:
        return f"BankAccount({self.bank_code} ****{self.account_number[-4:]})"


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
        ]

    def __str__(self) -> str:
        return f"Withdrawal({self.external_id} {self.status} {self.amount})"
