"""Identity, account status, and session records for Questly.

`account_status` and `verification_status` are independent columns: a
verification decision never writes a sanction and a sanction never writes a
verification decision.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.utils import timezone


class AccountStatus(models.TextChoices):
    """Sanction state of an account."""

    ACTIVE = "active", "Active"
    SUSPENDED = "suspended", "Suspended"
    BANNED = "banned", "Banned"


class VerificationStatus(models.TextChoices):
    """Identity-check state, independent of the sanction state."""

    UNVERIFIED = "unverified", "Unverified"
    PENDING_REVIEW = "pending_review", "Pending review"
    VERIFIED = "verified", "Verified"
    REJECTED = "rejected", "Rejected"


class UserRole(models.TextChoices):
    """Principal carried in the `role` token claim."""

    USER = "user", "User"
    ADMIN = "admin", "Admin"


class UserManager(BaseUserManager["User"]):
    """Create accounts with a lowercased email identifier."""

    use_in_migrations = True

    def create_user(
        self,
        email: str,
        phone_number: str,
        full_name: str,
        password: str | None = None,
        **extra: Any,
    ) -> User:
        """Create and save a user account with a normalized email and password."""
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(
            email=self.normalize_email(email).lower(),
            phone_number=phone_number.strip(),
            full_name=full_name.strip(),
            **extra,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user


class User(AbstractBaseUser):
    """A Questly account: one principal, two independent status fields.

    No `PermissionsMixin`: Questly authorization is the JWT `role` claim plus the
    two status columns, and there is no Django Admin or permission backend for
    Django's `is_staff`/`is_superuser`/`groups` to authorize. Inheriting them
    would leave a second, unguarded path to an Admin principal
    (`createsuperuser`) outside `seed_admin`.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(max_length=254, unique=True)
    phone_number = models.CharField(max_length=16, unique=True)
    full_name = models.CharField(max_length=80)
    photo_object_key = models.CharField(max_length=255, blank=True, default="")
    role = models.CharField(max_length=8, choices=UserRole.choices, default=UserRole.USER)
    account_status = models.CharField(
        max_length=16, choices=AccountStatus.choices, default=AccountStatus.ACTIVE
    )
    verification_status = models.CharField(
        max_length=16,
        choices=VerificationStatus.choices,
        default=VerificationStatus.UNVERIFIED,
    )
    level = models.PositiveSmallIntegerField(default=1)
    xp = models.PositiveIntegerField(default=0)
    trust_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    sanctioned_by = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sanctioned_users",
    )
    sanctioned_at = models.DateTimeField(null=True, blank=True)
    # Read by the `expire_sanctions` scheduled job, which lifts a suspension
    # once this timestamp has passed and never expires a ban.
    sanction_expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["phone_number", "full_name"]

    objects = UserManager()

    class Meta:
        """Default model ordering for user accounts."""

        ordering = ["-created_at"]

    def __str__(self) -> str:
        """Return the account email address as its string representation."""
        return self.email

    @property
    def is_active(self) -> bool:  # type: ignore[override]
        """Django's auth backend hook: a banned account may never authenticate."""
        return self.account_status != AccountStatus.BANNED

    @property
    def is_admin(self) -> bool:
        """An Admin is a separate principal with no wallet."""
        return self.role == UserRole.ADMIN

    @property
    def photo_url(self) -> str | None:
        """Signed URL is issued by the storage task; no key means no photo."""
        return None

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Normalize the email address to stripped lowercase before saving."""
        # Strip before lowercasing: ' a@b.com ' would otherwise bypass the
        # unique index and then be impossible to log in with.
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)


class VerificationDocumentType(models.TextChoices):
    """The only identity document type the platform accepts."""

    KTP = "ktp", "KTP"


class VerificationReviewStatus(models.TextChoices):
    """Review state of one identity verification submission."""

    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class RetentionPolicy(models.TextChoices):
    """The locked KTP document retention policy."""

    RETAIN_AFTER_DECISION = "retain_after_decision", "Retain after decision"


class UserVerification(models.Model):
    """One KTP submission and the Admin decision on it.

    Two facts are deliberately kept apart. `status` is the review state of this
    submission; `User.verification_status` is the account's identity state. A
    decision here may update the account field, but nothing on this row writes
    `User.account_status`.

    The document is always retained. No decision deletes the object, so
    `object_key` is `NOT NULL` and non-empty, and `document_state` is a
    *derived* property rather than a column. Storing it would make it a function
    of `object_key` — the exact redundancy this docstring rejects for
    `decision_status` below. A `purged` value is reserved for a future retention
    schedule; when that schedule arrives it relaxes the constraint in its own
    migration, and the property already reports `purged` for a missing key.

    A separate `decision_status` column is deliberately not modelled:
    `decision_status` belongs to the deployment-wide retention policy object
    returned on verification status responses, and no submission record carries
    it. A column that can only ever hold `locked` would add a constant, a
    constraint, and no reader. `policy` *is* stored per row because it is the
    substantive value a future schedule changes; `decision_status` describes the
    policy lock state itself, which is deployment-wide.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        related_name="verification_submissions",
    )
    document_type = models.CharField(
        max_length=8,
        choices=VerificationDocumentType.choices,
        default=VerificationDocumentType.KTP,
    )
    # Private storage key, never returned to the submitter.
    # Not nullable: the MVP never purges a document, so every row names one. The
    # matching check constraint also refuses the empty string, which NULL alone
    # would allow.
    object_key = models.CharField(max_length=255)
    status = models.CharField(
        max_length=16,
        choices=VerificationReviewStatus.choices,
        default=VerificationReviewStatus.PENDING,
    )
    # Recorded per row rather than read from settings: a future retention
    # schedule introduces a *new policy value*, and rows written under this one
    # must not be relabelled by a later deployment.
    policy = models.CharField(
        max_length=32,
        choices=RetentionPolicy.choices,
        default=RetentionPolicy.RETAIN_AFTER_DECISION,
    )
    # Rejection requires 10 to 500 characters; the range is validated at the API
    # boundary, the column is sized so the database cannot hold more.
    rejection_reason = models.CharField(max_length=500, null=True, blank=True)
    reviewed_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_verifications",
    )
    # `default` rather than `auto_now_add` so a test or a data repair can record
    # when a submission was actually made; age-based review queue metrics are
    # computed from this value.
    submitted_at = models.DateTimeField(default=timezone.now)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    @property
    def document_state(self) -> str:
        """`retained` while the object exists, `purged` once it does not.

        Derived rather than stored: the value is a function of `object_key`, and
        two columns encoding one fact drift apart. `purged` is reserved for a
        future retention schedule, so the MVP always answers `retained`; the
        property already reports the other value for the day that schedule
        relaxes the constraint.
        """
        return "retained" if self.object_key else "purged"

    class Meta:
        """Ordering, queue index, and integrity constraints for submissions."""

        ordering = ["-submitted_at"]
        # The Admin review queue reads submissions by `status` in `submitted_at`
        # order; without this index the queue sorts the whole table. Per-user
        # verification history is bounded at 10 rows per user, so the
        # foreign-key index is enough there.
        indexes = [
            models.Index(fields=["status", "submitted_at"], name="verification_queue_idx"),
        ]
        constraints = [
            # KTM is not a supported document. The `choices` list guards the API
            # boundary; this guards every other write path, including a queryset
            # update and a data repair.
            models.CheckConstraint(
                condition=models.Q(document_type=VerificationDocumentType.KTP),
                name="verification_document_type_is_ktp",
            ),
            # At most one undecided submission per account (`409
            # VERIFICATION_ALREADY_PENDING`). A decided row must not block the
            # next attempt, which is what the `pending` condition buys over a
            # plain unique constraint.
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(status=VerificationReviewStatus.PENDING),
                name="one_pending_verification_per_user",
            ),
            # `rejection_reason` is exposed only on a rejected row, and is
            # mandatory there. Both directions are one invariant.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status=VerificationReviewStatus.REJECTED,
                        rejection_reason__isnull=False,
                    )
                    | (
                        ~models.Q(status=VerificationReviewStatus.REJECTED)
                        & models.Q(rejection_reason__isnull=True)
                    )
                ),
                name="verification_reason_only_when_rejected",
            ),
            # The document is always retained at the database: a decision can
            # never erase it. `NOT NULL` already refuses a missing key; this
            # refuses the empty string, which is the one remaining way to claim
            # a document that was never stored. There is no second column to
            # flip in order to look purged.
            models.CheckConstraint(
                condition=~models.Q(object_key=""),
                name="verification_document_is_retained",
            ),
            # Review decisions write `reviewed_at` at decision time and status
            # responses render it, so the timestamp is a biconditional on the
            # decision: a decided row has one, an undecided row does not.
            # `reviewed_by` is deliberately unconstrained — its FK is
            # `SET_NULL`, so requiring it would make that on_delete unreachable.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status=VerificationReviewStatus.PENDING,
                        reviewed_at__isnull=True,
                    )
                    | models.Q(
                        ~models.Q(status=VerificationReviewStatus.PENDING),
                        reviewed_at__isnull=False,
                    )
                ),
                name="verification_decision_has_a_timestamp",
            ),
        ]

    def __str__(self) -> str:
        """Format the submission with its document type, ID, and review status."""
        return f"{self.document_type} submission {self.id} ({self.status})"


class ReviewClaim(models.Model):
    """One Admin's exclusive, time-bounded authority to review a submission.

    The claim is what makes an identity document readable at all: the review
    queue lists submissions without their documents, and a document is reached
    only by the Admin holding the claim. Expiry returns the work to the shared
    queue, so one reviewer walking away cannot hold a submission indefinitely,
    and a decision requires a claim so that two Admins cannot judge one identity
    in parallel.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # One-to-one, so the schema and not the service guarantees a single reviewer
    # per submission. A race to claim therefore fails loudly instead of quietly
    # producing two authorities over one identity document.
    verification = models.OneToOneField(
        "accounts.UserVerification",
        on_delete=models.CASCADE,
        related_name="review_claim",
    )
    admin = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        related_name="review_claims",
    )
    claimed_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()

    class Meta:
        """Ordering and the one integrity rule a claim carries."""

        ordering = ["-claimed_at"]
        constraints = [
            # A claim that expires before it was taken could never be honoured,
            # and the mistake is a configuration error worth refusing at write
            # time rather than discovering at review time.
            models.CheckConstraint(
                condition=models.Q(expires_at__gt=models.F("claimed_at")),
                name="review_claim_expires_after_it_is_taken",
            ),
        ]

    def is_active(self, *, now: datetime | None = None) -> bool:
        """Whether this claim still confers authority at `now`.

        An expired claim is not deleted by a sweep; it simply stops counting, so
        the submission reappears in the unclaimed queue the moment it lapses.
        """
        return self.expires_at > (now or timezone.now())

    def __str__(self) -> str:
        """Format the claim with its reviewer and the submission it covers."""
        return f"claim {self.id} by {self.admin_id} on verification {self.verification_id}"


class Session(models.Model):
    """Server-side session that makes a JWT revocable."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="sessions")
    refresh_jti = models.CharField(max_length=64, unique=True, null=True, blank=True)
    device = models.CharField(max_length=100, blank=True, default="")
    issued_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        """Format the session with its identifier and owning user identifier."""
        return f"session {self.id} for {self.user_id}"

    def revoke(self) -> None:
        """Mark the session unusable without deleting its history."""
        if self.revoked_at is None:
            self.revoked_at = timezone.now()
            self.save(update_fields=["revoked_at"])


class RotatedRefreshToken(models.Model):
    """One refresh token jti already rotated for a session.

    Rows replace the former unbounded `Session.rotated_jtis` JSON list: the
    unique (session, jti) constraint makes replay detection a database fact
    rather than a linear scan of a list rewritten on every refresh, and rows
    older than the refresh lifetime are pruned because no token can still name
    them.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="rotated_tokens")
    jti = models.CharField(max_length=64)
    rotated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Ordering and uniqueness constraint for rotated refresh token IDs."""

        ordering = ["-rotated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "jti"], name="unique_rotated_jti_per_session"
            )
        ]

    def __str__(self) -> str:
        """Format the rotated token record with its JTI and owning session ID."""
        return f"rotated {self.jti} of session {self.session_id}"


class IdempotencyState(models.TextChoices):
    """Whether a claimed idempotency record has produced its response."""

    IN_PROGRESS = "in_progress", "In progress"
    COMPLETED = "completed", "Completed"


class IdempotencyRecord(models.Model):
    """One client idempotency key, claimed before the operation runs.

    The unique constraint is the claim: two concurrent identical requests race
    on the INSERT, so exactly one of them can proceed. A check-then-insert would
    let both pass the check and both execute, which is the double-post this
    record exists to prevent.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="idempotency_records"
    )
    # A stable operation string such as `wallet.topup` or `quest.create`, not a
    # URL: renaming a route must not make an in-flight key replay the wrong
    # response, and the same key on another operation is another record.
    operation = models.CharField(max_length=64)
    client_key = models.CharField(max_length=128)
    request_fingerprint = models.CharField(max_length=64)
    state = models.CharField(
        max_length=16,
        choices=IdempotencyState.choices,
        default=IdempotencyState.IN_PROGRESS,
    )
    response_status = models.PositiveSmallIntegerField(null=True, blank=True)
    response_body = models.JSONField(null=True, blank=True)
    # `default` rather than `auto_now_add` so the claim can set both timestamps
    # from one clock reading, which keeps `expires_at = created_at + TTL` exact.
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()

    class Meta:
        """Uniqueness constraint and expiration index for idempotency records."""

        constraints = [
            models.UniqueConstraint(
                fields=["actor", "operation", "client_key"],
                name="unique_idempotency_key_per_actor_operation",
            )
        ]
        indexes = [models.Index(fields=["expires_at"], name="idempotency_expires_at_idx")]

    def __str__(self) -> str:
        """Format the idempotency record with its operation, key, and state."""
        return f"{self.operation} key {self.client_key} ({self.state})"
