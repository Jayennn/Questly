"""What a verification submission accepts, and what a reviewer sees.

Two shapes, deliberately different. A submitter sends their own legal name and
identity number; a reviewer receives those plus who is asking. Neither shape
returns the identity number back — a reviewer reads it to compare against the
document, and nothing else needs to echo a national ID.
"""

from rest_framework import serializers

from apps.users.models import VerificationSubmission


class VerificationSubmitSerializer(serializers.Serializer):
    """The account's own claim about who they are.

    `legal_name` is the name on the identity document, which is why it is a
    separate field from `username`: the name that must match a bank account is
    not the name a user picked for themselves.
    """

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
            "status",
            "rejection_reason",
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
            "status",
            "rejection_reason",
            "submitted_at",
            "reviewed_at",
        ]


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


def reviewer_payload(submission: VerificationSubmission) -> dict[str, object]:
    """A submission for the review queue, with the identity number included.

    Separate from the serializer above because the number is the one field a
    reviewer must see in full and nobody else may.
    """
    data = dict(VerificationReviewSerializer(submission).data)
    data["id_number"] = submission.id_number
    return data
