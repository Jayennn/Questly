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


class TopUpStatus(models.TextChoices):
    """Lifecycle of one attempt to put money into a wallet.

    `pending` means an invoice exists at the gateway and may still be paid. It
    becomes `paid` only when the gateway says so — never when the client says so,
    because a client that could credit itself would not need the gateway.

    `expired` is set by the gateway's own expiry callback, and `failed` by a
    callback reporting a payment that will not settle. Both are terminal: a
    top-up that ended cannot be revived by a later callback for the same invoice.
    """

    PENDING = "pending"
    PAID = "paid"
    EXPIRED = "expired"
    FAILED = "failed"


class WithdrawalStatus(models.TextChoices):
    """Lifecycle of one attempt to take money out of the wallet.

    `processing` is the only non-terminal state: the funds have been reserved
    into clearing and the payout has been asked for, but the bank has not
    answered. `succeeded` means the money left the system; `failed` and
    `reversed` both mean it came back, and differ only in whether the bank
    refused it outright or bounced it after crediting.
    """

    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REVERSED = "reversed"


class EscrowStatus(models.TextChoices):
    """Lifecycle of a quest's escrow hold.

    `held` is the only non-terminal state: the money is out of the Quest Giver's
    available balance and not yet anyone else's. `released` means it went to the
    Adventurer and the platform; `refunded` means it went back.
    """

    HELD = "held"
    RELEASED = "released"
    REFUNDED = "refunded"
