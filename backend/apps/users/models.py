import uuid

from django.db import models

from apps.users.enums import (
    AccountStatus,
    Role,
    VerificationDecision,
    VerificationStatus,
)


# Create your models here.
class User(models.Model):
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

    # What the account may do beyond its own data. Default `user`, so a row
    # created by any path is unprivileged until someone says otherwise.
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

    level = models.PositiveSmallIntegerField(default=1)
    experience = models.PositiveIntegerField(default=0)
    trust_score = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return str(self.username)

    # DRF's permission classes read these; a plain model has neither.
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


class RevokedToken(models.Model):
    """JWT id (``jti``) that must no longer authenticate a request.

    Tokens are stateless, so a logout is only meaningful if the presented
    token ids are recorded until they expire anyway.
    """

    jti = models.CharField(max_length=255, unique=True)
    token_type = models.CharField(max_length=16)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-revoked_at",)

    def __str__(self) -> str:
        return f"{self.token_type} {self.jti}"


class VerificationSubmission(models.Model):
    """One attempt by an account to prove who it is.

    A separate row per attempt rather than fields on `User`, because the history
    is the point: a rejected submission explains why the account cannot publish,
    and a resubmission must not overwrite the verdict that came before it.

    `id_number` is the national identity number. It is stored as given and never
    returned by the API — a reviewer needs it, the account does not need to read
    it back, and it is exactly the field that must not leak.

    Documents are out of scope for this build: there is no object storage
    configured, and a base64 blob in a text column would be a worse answer than
    saying so. A real KYC needs a document plus a provider to read it.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="verification_submissions",
    )
    legal_name = models.CharField(max_length=150)
    id_number = models.CharField(max_length=32)
    status = models.CharField(
        max_length=16,
        choices=VerificationDecision.choices,
        default=VerificationDecision.PENDING,
    )

    rejection_reason = models.CharField(max_length=500, blank=True)
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reviewed_verifications",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-submitted_at",)
        indexes = [
            models.Index(fields=["status", "submitted_at"]),
            models.Index(fields=["user", "-submitted_at"]),
        ]
        constraints = [
            # One open attempt at a time. Two pending rows would let a reviewer
            # approve one while the other sat in the queue, and the account's
            # standing would then depend on which they happened to open.
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(status=VerificationDecision.PENDING),
                name="one_pending_verification_per_user",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.pk} {self.status}"
