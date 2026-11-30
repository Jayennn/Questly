from django.db import models


class AccountType(models.TextChoices):
    """What a ledger account represents.

    All five are in use, and the set is what makes the ledger double-entry: a
    credit has to come from somewhere, so every movement names both sides.

    - `user_available` — the money an account can spend. One per user.
    - `user_escrow` — the hold a published quest places on its Quest Giver. One
      per quest, keyed by quest id, so refunding one quest cannot touch another.
    - `platform_commission` — the platform's cut of a completed quest.
    - `withdrawal_clearing` — funds reserved for a payout, one per withdrawal,
      between the reserve and the bank's answer.
    - `external_gateway` — the contra account for money entering or leaving the
      system. Negative by design, which is why the balance check in
      `services.ledger.post` applies to `user_available` only.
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


# Bank codes the platform will send to. A closed list rather than free text: a
# typo in a bank code is a payout that fails after the money has been reserved,
# and the failure surfaces as an unexplained "processing" row.
#
# It lives here rather than in a service because two of them need it — saving an
# account and requesting a payout — and a service importing another service for a
# constant is how import cycles start.
SUPPORTED_BANKS = frozenset(
    {
        "BCA",
        "BNI",
        "BRI",
        "MANDIRI",
        "PERMATA",
        "CIMB",
        "BSI",
        "DANAMON",
        "BTN",
        "OCBC",
        "PANIN",
        "MEGA",
    }
)


class NameCheckedBy(models.TextChoices):
    """What made the platform believe a bank account belongs to its owner.

    Two claims of very different strength, and the point of storing which one was
    made is that a client cannot otherwise tell them apart:

    - `identity` — the typed holder name was compared against the `legal_name` on
      an approved KTP submission. This is what the build does.
    - `provider` — the bank or the payout provider itself confirmed the owner of
      that account number. **Nothing writes this value yet**: no account-inquiry
      call exists, and recording `provider` for a string comparison would be the
      platform claiming a check it never performed.

    The value is declared rather than added later so a stored row keeps its
    meaning when the inquiry integration lands, and so the API can say
    `identity` today without a client having to special-case an absent field.
    """

    IDENTITY = "identity"
    PROVIDER = "provider"


class EscrowStatus(models.TextChoices):
    """Lifecycle of a quest's escrow hold.

    `held` is the only non-terminal state: the money is out of the Quest Giver's
    available balance and not yet anyone else's. `released` means it went to the
    Adventurer and the platform; `refunded` means it went back.
    """

    HELD = "held"
    RELEASED = "released"
    REFUNDED = "refunded"
