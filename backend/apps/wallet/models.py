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
"""

import uuid
from decimal import Decimal

from django.db import models
from django.db.models import Q

from apps.users.models import User
from apps.wallet.enums import AccountType, EntryDirection, EscrowStatus, EventType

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
