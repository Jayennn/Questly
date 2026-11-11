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
    """Sanction state of an account."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    BANNED = "banned"


class VerificationStatus(models.TextChoices):
    """Verification state of an account."""

    VERIFIED = "verified"
    PENDING = "pending"
    UNVERIFIED = "unverified"
    REJECTED = "rejected"


class VerificationDecision(models.TextChoices):
    """State of one verification submission.

    Separate from `VerificationStatus` on purpose: that field is the account's
    standing, this is the fate of one attempt. A user whose first submission was
    rejected has `verification_status = rejected` and a submission row saying
    `rejected`; when they resubmit, the account is `pending` and the new row is
    `pending` while the old row keeps its verdict.
    """

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
