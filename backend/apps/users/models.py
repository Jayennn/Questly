import uuid

from django.db import models

from apps.users.enums import AccountStatus, VerificationStatus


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
