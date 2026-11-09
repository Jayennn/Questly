from django.db import models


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
