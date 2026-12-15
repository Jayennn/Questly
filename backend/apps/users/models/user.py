import uuid

from django.db import models
from django.db.models.functions import Lower

from apps.users.enums import AccountStatus, Role, VerificationStatus


# Create your models here.
class User(models.Model):
    # How long an unverified signup keeps its identifiers. The recovery path in
    # `services.auth.register_user` clears stale claims on demand; this bound is
    # what the sweep (`purge_unverified_users`) enforces when the owner never
    # comes back. Verified accounts are never purged, whatever their age.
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

    # Whether the account has proven control of its email address with the
    # six-digit OTP sent at registration. Separate from `verification_status`,
    # which is identity (KTP) review: an account can be email-verified and
    # identity-unverified, and it cannot sign in until the email is confirmed.
    is_email_verified = models.BooleanField(default=False)

    # Sanction bookkeeping. Three facts, each with one reader:
    #
    # - `sanctioned_by` is who imposed it, which the self-lift guard reads;
    # - `sanction_expires_at` is when a suspension ends on its own — null for a
    #   ban, because a ban never expires automatically;
    # - `sanctioned_at` is when it started, so a lift can report the previous
    #   state rather than only the new one.
    #
    # SET_NULL, not PROTECT: a departed Admin must not keep a row alive, and the
    # audit log is where the record of who decided lives.
    sanctioned_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sanctions_imposed",
    )
    sanctioned_at = models.DateTimeField(null=True, blank=True)
    sanction_expires_at = models.DateTimeField(null=True, blank=True)

    # The public half of a profile: what another account reads on an applicant
    # list or a quest card. `avatar_key` is the object key, never a URL — a
    # signed URL is minted per read and would be stale the moment it was stored.
    avatar_key = models.CharField(max_length=255, blank=True, default="")
    bio = models.CharField(max_length=160, blank=True, default="")
    social_media = models.CharField(max_length=100, blank=True, default="")

    level = models.PositiveSmallIntegerField(default=1)
    experience = models.PositiveIntegerField(default=0)
    trust_score = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # Case-insensitive uniqueness. `verified_sarah` and `Verified_Sarah`
        # would be two accounts a person cannot tell apart on a quest card, and
        # the display name is the only identity a reader has.
        constraints = [
            models.UniqueConstraint(
                Lower("username"),
                name="user_username_ci_unique",
            )
        ]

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

    @property
    def is_staff(self) -> bool:
        """Alias of `is_admin` for clients expecting Django's staff flag."""
        return self.is_admin

    @property
    def is_superuser(self) -> bool:
        """Alias of `is_admin` — Questly has one administrator tier (`Role.ADMIN`)."""
        return self.is_admin
