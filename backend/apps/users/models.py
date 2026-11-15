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


class ReviewClaim(models.Model):
    """One Admin's temporary exclusive right to judge one submission.

    The contract's R-10: an Admin gains access to a document by claiming the
    submission, so two reviewers cannot judge the same identity in parallel and a
    queue listing cannot be scraped for documents. The claim is a lease — it
    expires — because an Admin who walks away must not lock a submission forever.

    One row per submission, not one per claim event: a renewed claim is the same
    row with a later `expires_at`, and the history of who looked at what lives in
    the audit log rather than here.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    submission = models.OneToOneField(
        "users.VerificationSubmission",
        on_delete=models.CASCADE,
        related_name="claim",
    )
    admin = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="review_claims",
    )
    claimed_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ("-claimed_at",)

    def __str__(self) -> str:
        # Raw columns: pyright's django-stubs does not model `<fk>_id`, and
        # reading the related rows here would query inside `__str__`.
        submission_id = self.submission_id  # type: ignore[attr-defined]
        admin_id = self.admin_id  # type: ignore[attr-defined]
        return f"claim on {submission_id} by {admin_id}"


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

    # `ktp` is the only value this build accepts, and the field exists because the
    # contract's E-05 takes `document_type` and rejects anything else with its own
    # error code. Storing it means a future document type is a value rather than a
    # schema change.
    document_type = models.CharField(max_length=16, default="ktp")
    # Where the object lives in the private bucket. Empty when no document was
    # stored — a submission made before storage existed, or one whose upload
    # never committed. Never returned to the account holder: a key is an
    # identifier for a stored document, and the only way to read one is a signed
    # URL issued to a claiming reviewer.
    object_key = models.CharField(max_length=255, blank=True)
    # `retained` is the only value the MVP produces. `purged` is reserved for a
    # retention schedule that deletes the object; the field is here so a client
    # does not have to change shape when one exists.
    document_state = models.CharField(max_length=16, default="retained")

    # When the document may be deleted. Stored rather than derived, for the same
    # reason `confirmation_deadline_at` is: a retention period is a promise made
    # about this submission, and changing the configured period later must not
    # move it. Null until a decision, because the clock starts when the business
    # relationship's record stops being needed — not when the row was created.
    retention_until = models.DateTimeField(null=True, blank=True)

    # Set by the reviewer: did the typed legal name match the name on the
    # document? Null means nobody recorded an answer, which is different from
    # `False` and must not be read as either. The withdrawal's name-match rule
    # rests on this being `True`.
    name_matches_document = models.BooleanField(null=True, blank=True)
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
