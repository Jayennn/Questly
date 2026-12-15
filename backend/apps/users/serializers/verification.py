"""What a verification submission accepts, and what a reviewer sees.

Two shapes, deliberately different. A submitter sends their own legal name and
identity number; a reviewer receives those plus who is asking. Neither shape
returns the identity number back — a reviewer reads it to compare against the
document, and nothing else needs to echo a national ID.
"""

from datetime import date

from django.utils import timezone
from rest_framework import serializers

from apps.users.models import VerificationSubmission


class VerificationSubmitSerializer(serializers.Serializer):
    """The account's own claim about who they are, and the document to prove it.

    `legal_name` is the name on the identity document, which is why it is a
    separate field from `username`: the name that must match a bank account is
    not the name a user picked for themselves.

    **Divergence from E-05**, which takes only `document_type` and `file`. This
    build also asks for `legal_name` and `id_number`, because a document alone
    gives the reviewer nothing to compare against and the withdrawal rule needs a
    stored legal name. The two extra fields are what make the reviewer's
    `name_matches_document` assertion possible at all.
    """

    document_type = serializers.CharField(
        help_text="`ktp` is the only accepted value.",
    )
    legal_name = serializers.CharField(
        min_length=3,
        max_length=150,
        trim_whitespace=True,
        help_text="Full name exactly as it appears on the identity document.",
    )
    id_number = serializers.RegexField(
        r"^\d{16}$",
        error_messages={
            "invalid": "The identity number must be 16 digits.",
        },
        help_text="16-digit national identity number (NIK).",
    )
    birth_date = serializers.DateField(
        required=False,
        allow_null=True,
        help_text="Date of birth as printed on the identity document (YYYY-MM-DD).",
    )

    def validate_birth_date(self, value: date | None) -> date | None:
        # Refused in the future or before the format existed: a reviewer cannot
        # compare either against a card, and accepting one would store a value
        # that is wrong in a way nobody notices until a withdrawal is blocked.
        if value is None:
            return None
        if value > timezone.localdate():
            raise serializers.ValidationError("must be in the past")
        if value < date(1900, 1, 1):
            raise serializers.ValidationError("must be after 1900-01-01")
        return value

    def validate_document_type(self, value: str) -> str:
        if value != "ktp":
            # Its own message rather than a generic invalid choice: the contract
            # names `UNSUPPORTED_DOCUMENT_TYPE` for exactly this, and "ktp is the
            # only accepted value" is what the account holder needs to read.
            raise serializers.ValidationError("Only 'ktp' is accepted in this build.")
        return value


class VerificationSubmissionSerializer(serializers.ModelSerializer):
    """One submission as its owner sees it.

    `id_number` is masked rather than omitted: the owner needs to recognise which
    number they submitted, and a full national ID in an API response is a value
    that ends up in logs and screenshots.
    """

    id_number = serializers.SerializerMethodField()
    reviewed_by = serializers.SerializerMethodField()

    class Meta:
        model = VerificationSubmission
        fields = [
            "id",
            "legal_name",
            "id_number",
            "birth_date",
            "document_type",
            "document_state",
            "status",
            "rejection_reason",
            "name_matches_document",
            "retention_until",
            "submitted_at",
            "reviewed_at",
            "reviewed_by",
        ]

    def get_id_number(self, submission: VerificationSubmission) -> str:
        number = submission.id_number
        return f"{'*' * (len(number) - 4)}{number[-4:]}" if len(number) > 4 else "****"

    def get_reviewed_by(self, submission: VerificationSubmission) -> str | None:
        return submission.reviewed_by.username if submission.reviewed_by else None


class VerificationReviewSerializer(serializers.ModelSerializer):
    """One submission as a reviewer sees it: who is asking, and what they sent."""

    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.CharField(source="user.email", read_only=True)
    phone_number = serializers.CharField(source="user.phone_number", read_only=True)
    account_status = serializers.CharField(source="user.account_status", read_only=True)
    current_verification_status = serializers.CharField(
        source="user.verification_status", read_only=True
    )

    class Meta:
        model = VerificationSubmission
        fields = [
            "id",
            "user_id",
            "username",
            "email",
            "phone_number",
            "account_status",
            "current_verification_status",
            "legal_name",
            "id_number",
            "birth_date",
            "document_type",
            "document_state",
            "status",
            "rejection_reason",
            "name_matches_document",
            "ocr_nik",
            "ocr_full_name",
            "ocr_confidence",
            "ocr_flags",
            "retention_until",
            "submitted_at",
            "reviewed_at",
        ]


class VerificationDecisionSerializer(serializers.Serializer):
    """What a reviewer asserts when they decide.

    `name_matches_document` is required rather than defaulted: an approval that
    did not record the comparison would leave the withdrawal's name-match rule
    resting on nothing, and a default would make "I checked" and "I did not
    notice the field" indistinguishable in the audit trail.
    """

    name_matches_document = serializers.BooleanField(
        help_text=(
            "Whether the legal name matches the name on the identity document. "
            "Must be true to approve."
        ),
    )


class VerificationRejectSerializer(serializers.Serializer):
    """A rejection must say why.

    Required rather than optional: "rejected" with no reason leaves the account
    holder with no way to fix the submission, and they will send the same one
    again.
    """

    reason = serializers.CharField(
        min_length=5,
        max_length=500,
        trim_whitespace=True,
        help_text="What was wrong, in words the account holder can act on.",
    )


def queue_payload(submission: VerificationSubmission) -> dict[str, object]:
    """One row of the review queue.

    Deliberately without the identity number: the queue is a list, and a listing
    that carries national IDs can be scraped in one request. The number is in
    `reviewer_payload`, which only the claiming Admin's detail read returns.
    """
    claim = getattr(submission, "claim", None)
    live = claim is not None and claim.expires_at > timezone.now()

    return {
        "id": str(submission.id),
        "status": submission.status,
        "document_type": submission.document_type,
        "document_state": submission.document_state,
        "submitted_at": submission.submitted_at.isoformat(),
        "claimed_by": (
            {"id": str(claim.admin.id), "username": claim.admin.username}
            if live and claim is not None
            else None
        ),
        "claimed_at": (
            claim.claimed_at.isoformat() if live and claim is not None else None
        ),
        "claim_expires_at": (
            claim.expires_at.isoformat() if live and claim is not None else None
        ),
        "user": {
            "id": str(submission.user.id),
            "username": submission.user.username,
            "email": submission.user.email,
            "account_status": submission.user.account_status,
            "verification_status": submission.user.verification_status,
            "previous_submissions": (
                VerificationSubmission.objects.filter(user=submission.user)
                .exclude(id=submission.id)
                .count()
            ),
        },
    }


def reviewer_payload(submission: VerificationSubmission) -> dict[str, object]:
    """A submission for the review queue, with the identity number included.

    Separate from the serializer above because the number is the one field a
    reviewer must see in full and nobody else may.
    """
    data = dict(VerificationReviewSerializer(submission).data)
    data["id_number"] = submission.id_number
    return data
