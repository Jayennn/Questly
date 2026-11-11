from django.db import models


class AccountType(models.TextChoices):
    """What a ledger account represents.

    `user_available` is the only one reachable in this build. The others are
    declared because the ledger is double-entry: a credit has to come from
    somewhere, and naming the counter-account now means the escrow and
    withdrawal work does not have to rename anything.
    """

    USER_AVAILABLE = "user_available"
    USER_ESCROW = "user_escrow"
    PLATFORM_COMMISSION = "platform_commission"
    WITHDRAWAL_CLEARING = "withdrawal_clearing"
    EXTERNAL_GATEWAY = "external_gateway"


class EntryDirection(models.TextChoices):
    DEBIT = "debit"
    CREDIT = "credit"


class EventType(models.TextChoices):
    """One business event per ledger transaction."""

    TOP_UP = "top_up"
    ESCROW_HOLD = "escrow_hold"
    ESCROW_RELEASE = "escrow_release"
    COMMISSION = "commission"
    ESCROW_REFUND = "escrow_refund"
    WITHDRAWAL_RESERVE = "withdrawal_reserve"
    WITHDRAWAL_SETTLE = "withdrawal_settle"
    WITHDRAWAL_REVERSAL = "withdrawal_reversal"


class EscrowStatus(models.TextChoices):
    """Lifecycle of a quest's escrow hold.

    `held` is the only non-terminal state: the money is out of the Quest Giver's
    available balance and not yet anyone else's. `released` means it went to the
    Adventurer and the platform; `refunded` means it went back.
    """

    HELD = "held"
    RELEASED = "released"
    REFUNDED = "refunded"
