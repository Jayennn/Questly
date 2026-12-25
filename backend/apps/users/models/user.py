import uuid

from django.db import models
from django.db.models.functions import Lower

from apps.users.enums import AccountStatus, Role, VerificationStatus


class User(models.Model):
    UNVERIFIED_SIGNUP_MAX_AGE_HOURS = 24

    objects = models.Manager()

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    username = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    phone_number = models.CharField(unique=True, max_length=15)
    password = models.CharField(max_length=128)

    role = models.CharField(
        max_length=16,
        choices=Role.choices,
        default=Role.USER,
    )
    account_status = models.CharField(
        max_length=16,
        choices=AccountStatus.choices,
        default=AccountStatus.ACTIVE,
    )
    verification_status = models.CharField(
        max_length=15,
        choices=VerificationStatus.choices,
        default=VerificationStatus.UNVERIFIED,
    )

    is_email_verified = models.BooleanField(default=False)

    sanctioned_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sanctions_imposed",
    )
    sanctioned_at = models.DateTimeField(null=True, blank=True)
    sanction_expires_at = models.DateTimeField(null=True, blank=True)

    avatar_key = models.CharField(max_length=255, blank=True, default="")
    bio = models.CharField(max_length=160, blank=True, default="")
    social_media = models.CharField(max_length=100, blank=True, default="")

    level = models.PositiveSmallIntegerField(default=1)
    experience = models.PositiveIntegerField(default=0)
    trust_score = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("username"),
                name="user_username_ci_unique",
            )
        ]

    def __str__(self) -> str:
        return str(self.username)

    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def is_anonymous(self) -> bool:
        return False

    @property
    def is_admin(self) -> bool:
        """Whether the account may review verifications and moderate accounts."""
        return self.role == Role.ADMIN

    @property
    def is_staff(self) -> bool:
        """Alias of `is_admin` for clients expecting Django's staff flag."""
        return self.is_admin

    @property
    def is_superuser(self) -> bool:
        """Alias of `is_admin` — Questly has one administrator tier (`Role.ADMIN`)."""
        return self.is_admin
