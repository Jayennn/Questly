import uuid

from django.db import models

from apps.users.enums import VerificationDecision
from apps.users.models.user import User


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
    birth_date = models.DateField(null=True, blank=True)

    document_type = models.CharField(max_length=16, default="ktp")
    object_key = models.CharField(max_length=255, blank=True)
    document_state = models.CharField(max_length=16, default="retained")

    retention_until = models.DateTimeField(null=True, blank=True)

    name_matches_document = models.BooleanField(null=True, blank=True)

    ocr_nik = models.CharField(max_length=32, blank=True, default="")
    ocr_full_name = models.CharField(max_length=150, blank=True, default="")
    ocr_confidence = models.FloatField(null=True, blank=True)
    ocr_flags = models.JSONField(default=list, blank=True)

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
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(status=VerificationDecision.PENDING),
                name="one_pending_verification_per_user",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.pk} {self.status}"
