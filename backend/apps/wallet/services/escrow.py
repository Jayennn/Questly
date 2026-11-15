"""Escrow: hold on publication, release on confirmation, refund on failure.

Three postings, and the ledger is the record of all of them. The rules that
matter:

- The hold is taken once, at publication. Confirmation charges the Quest Giver
  nothing more, because the whole amount already left their available balance.
- Release splits the held amount into the Adventurer's credit and the platform's
  commission. Nothing is posted twice.
- A refund returns the full amount with no commission: a quest that ends without
  completion earns the platform nothing.
- Every posting is conditional on the hold still being `held`. That guard is what
  prevents a second refund of an already refunded quest, and it is a state check
  under a lock rather than an inference from the ledger.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.models import AuditAction
from apps.quests.models import Quest
from apps.users.models import User
from apps.wallet.enums import AccountType, EntryDirection, EscrowStatus, EventType
from apps.wallet.models import EscrowHold, LedgerAccount
from apps.wallet.services.ledger import (
    Entry,
    account_for,
    external_account,
    post,
)
from config.errors import ErrorCode, ServiceError

COMMISSION_ACCOUNT_CODE = "PLATFORM_COMMISSION"
ZERO = Decimal("0.00")


@dataclass(frozen=True)
class Release:
    commission: Decimal
    net: Decimal
    adventurer: User


def commission_account() -> LedgerAccount:
    account, _ = LedgerAccount.objects.get_or_create(
        code=COMMISSION_ACCOUNT_CODE,
        defaults={"account_type": AccountType.PLATFORM_COMMISSION},
    )
    return account


def escrow_account(quest: Quest) -> LedgerAccount:
    """The escrow account for one quest.

    Keyed by quest rather than by user: the money belongs to a specific
    commitment, so a user with two published quests has two escrow pots and
    refunding one cannot touch the other.
    """
    account, _ = LedgerAccount.objects.get_or_create(
        code=f"USER_ESCROW:{quest.id}",
        defaults={"account_type": AccountType.USER_ESCROW},
    )
    return account


def split_commission(amount: Decimal) -> tuple[Decimal, Decimal]:
    """Split an amount into (commission, net).

    Rounding is half-up on the commission and net is the remainder, so the two
    parts always add back to the amount. The alternative — rounding both — lets
    a rupiah vanish on an odd amount.
    """
    rate = Decimal(str(settings.COMMISSION_RATE))
    commission = (amount * rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return commission, amount - commission


def hold_for_quest(giver: User, quest: Quest) -> EscrowHold:
    """Take the hold at publication.

    Debits the Quest Giver's available balance and credits the quest's escrow
    account. Refuses if the balance cannot cover it, which is the `402` the
    contract specifies: publishing with money you do not have is not a validation
    error, it is an unfunded commitment.
    """
    from apps.wallet.services.ledger import balance_for

    amount = Decimal(quest.payment_amount)
    available = balance_for(account_for(giver)).available

    if available < amount:
        raise ServiceError(
            f"Your available balance is {available}, which does not cover {amount}",
            402,
            code=ErrorCode.INSUFFICIENT_BALANCE,
        )

    account = escrow_account(quest)

    with transaction.atomic():
        post(
            event_type=EventType.ESCROW_HOLD,
            idempotency_key=f"escrow_hold:quest:{quest.id}",
            reference_type="quest",
            reference_id=quest.id,
            entries=[
                Entry(
                    account=account_for(giver),
                    direction=EntryDirection.DEBIT,
                    amount=amount,
                ),
                Entry(
                    account=account,
                    direction=EntryDirection.CREDIT,
                    amount=amount,
                ),
            ],
        )

        hold, created = EscrowHold.objects.get_or_create(
            quest=quest,
            defaults={
                "ledger_account": account,
                "amount": amount,
                "status": EscrowStatus.HELD,
            },
        )
        if created:
            # Audited inside the transaction: an entry written after the commit
            # could describe a hold that rolled back.
            audit.record(
                action=AuditAction.ESCROW_HELD,
                object_type="quest",
                object_id=quest.id,
                actor=giver,
                metadata={"amount": str(amount)},
            )

    return hold


def release_escrow(quest: Quest, adventurer: User) -> Release:
    """Pay the Adventurer and the platform when a quest is confirmed.

    The escrow account is debited the full amount and credited out in two lines:
    the Adventurer's net and the platform's commission. One transaction, so the
    split cannot half-happen.
    """
    with transaction.atomic():
        hold = EscrowHold.objects.select_for_update().filter(quest=quest).first()
        if hold is None:
            raise ServiceError(
                "This quest has no escrow hold", 409, code=ErrorCode.ESCROW_NOT_FOUND
            )
        if hold.status != EscrowStatus.HELD:
            raise ServiceError(
                f"Escrow for this quest is already {hold.status}",
                409,
                code=ErrorCode.ESCROW_ALREADY_SETTLED,
            )

        commission, net = split_commission(hold.amount)

        post(
            event_type=EventType.ESCROW_RELEASE,
            idempotency_key=f"escrow_release:quest:{quest.id}",
            reference_type="quest",
            reference_id=quest.id,
            entries=[
                Entry(
                    account=hold.ledger_account,
                    direction=EntryDirection.DEBIT,
                    amount=hold.amount,
                ),
                Entry(
                    account=account_for(adventurer),
                    direction=EntryDirection.CREDIT,
                    amount=net,
                ),
                Entry(
                    account=commission_account(),
                    direction=EntryDirection.CREDIT,
                    amount=commission,
                ),
            ],
        )

        hold.status = EscrowStatus.RELEASED
        hold.released_at = timezone.now()
        hold.save(update_fields=["status", "released_at"])

        # The contract's E-36 side effect 8: the split and the ledger transaction
        # id are what an Admin needs to explain a payout, so they are recorded
        # rather than left to be reconstructed from the ledger.
        audit.record(
            action=AuditAction.ESCROW_RELEASED,
            object_type="quest",
            object_id=quest.id,
            actor_label="system",
            metadata={
                "payment_amount": str(hold.amount),
                "platform_commission": str(commission),
                "adventurer_net": str(net),
                "adventurer_id": str(adventurer.id),
            },
        )

    return Release(commission=commission, net=net, adventurer=adventurer)


def refund_escrow(quest: Quest, giver: User) -> EscrowHold | None:
    """Return the full amount when a quest ends without completion.

    No commission line: the platform earns nothing from a quest nobody finished.
    Conditional on the hold still being `held`, so a quest that expires after
    being cancelled refunds once.
    """
    with transaction.atomic():
        hold = EscrowHold.objects.select_for_update().filter(quest=quest).first()
        if hold is None:
            # A quest published before escrow existed, or one that never held
            # funds. Nothing to return.
            return None

        if hold.status != EscrowStatus.HELD:
            return hold

        post(
            event_type=EventType.ESCROW_REFUND,
            idempotency_key=f"escrow_refund:quest:{quest.id}",
            reference_type="quest",
            reference_id=quest.id,
            entries=[
                Entry(
                    account=hold.ledger_account,
                    direction=EntryDirection.DEBIT,
                    amount=hold.amount,
                ),
                Entry(
                    account=account_for(giver),
                    direction=EntryDirection.CREDIT,
                    amount=hold.amount,
                ),
            ],
        )

        hold.status = EscrowStatus.REFUNDED
        hold.released_at = timezone.now()
        hold.save(update_fields=["status", "released_at"])

        audit.record(
            action=AuditAction.ESCROW_REFUNDED,
            object_type="quest",
            object_id=quest.id,
            actor_label="system",
            metadata={"amount": str(hold.amount)},
        )

    return hold


def held_balance(user: User) -> Decimal:
    """Money this user has committed to quests that are still running.

    Derived from the escrow accounts of their quests whose hold is still `held`,
    which is the same rule as the available balance: sum the entries, do not read
    a column.
    """
    from apps.wallet.services.ledger import balance_for

    total = ZERO
    holds = EscrowHold.objects.filter(
        quest__quest_giver=user, status=EscrowStatus.HELD
    ).select_related("ledger_account")
    for hold in holds:
        total += balance_for(hold.ledger_account).available

    return total


def global_sum() -> Decimal:
    """Every account's balance added together. Must be zero.

    `EXTERNAL_GATEWAY` is a real account, so money entering the platform debits
    it and money leaving credits it. A non-zero total means an entry was written
    without its counterpart, which is the one failure a double-entry ledger is
    supposed to make impossible.
    """
    from apps.wallet.services.ledger import balance_for

    total = ZERO
    for account in LedgerAccount.objects.all():
        total += balance_for(account).available
    return total


__all__ = [
    "COMMISSION_ACCOUNT_CODE",
    "Release",
    "commission_account",
    "escrow_account",
    "external_account",
    "global_sum",
    "held_balance",
    "hold_for_quest",
    "refund_escrow",
    "release_escrow",
    "split_commission",
]
