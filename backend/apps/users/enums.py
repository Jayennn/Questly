from django.db import models


class Role(models.TextChoices):
    """What an account is allowed to do beyond its own data.

    A field on `User` rather than Django's `is_staff` or a separate table: the
    project authenticates its own `User` rows, so a second principal would mean a
    second login path and two places to get authorization wrong.

    The role is read from the row on every request, never from the token. A token
    minted before a demotion would otherwise keep the privilege until it expired,
    which is the wrong window for a permission that can approve identities.
    """

    USER = "user"
    ADMIN = "admin"


class AccountStatus(models.TextChoices):
    """Sanction state of an account, and the one way out a user has.

    `deactivated` is the account owner's own decision, not a sanction: the row
    stays because quests, ledger postings, audit entries and the five-year KYC
    retention all reference it, and `DELETE /users/me/` cannot delete it without
    leaving those orphaned. Login and every authenticated request refuse a
    non-`active` account, so deactivation is a real end to access.
    """

    ACTIVE = "active"
    SUSPENDED = "suspended"
    BANNED = "banned"
    DEACTIVATED = "deactivated"


class VerificationStatus(models.TextChoices):
    """Verification state of an account.

    `pending_review` rather than `pending` because the submission row below has a
    status of its own, and the two vocabularies appear in the same responses. With
    one spelling, `"pending"` in a log line or a UI badge cannot be told apart
    from the submission's state; with two, the word says which question it
    answers — "is this identity checked?" versus "what happened to this attempt?".
    """

    VERIFIED = "verified"
    PENDING_REVIEW = "pending_review"
    UNVERIFIED = "unverified"
    REJECTED = "rejected"


class VerificationDecision(models.TextChoices):
    """State of one verification submission.

    Separate from `VerificationStatus` on purpose: that field is the account's
    standing, this is the fate of one attempt. A user whose first submission was
    rejected has `verification_status = rejected` and a submission row saying
    `rejected`; when they resubmit, the account is `pending_review` and the new
    row is `pending` while the old row keeps its verdict.
    """

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    # A submission nobody decided within twice `pending_max_age_hours`. Terminal
    # like the two verdicts, but it is not a verdict: nobody judged it, so the
    # account returns to `unverified` and may resubmit. Without this state an
    # abandoned submission would hold the account at `pending_review` forever,
    # and `pending_review` cannot publish or withdraw.
    EXPIRED = "expired"
