"""Verification: the account asks, an admin decides.

The rule this module exists to hold is that **only an admin decides**. Everything
else — a submission, a rejection reason, the account's standing — follows from
that, and the account's own endpoint cannot set `verification_status`.

`verification_status` on `User` is a projection of the newest submission, not an
independent field. Two sources of truth for "is this account verified" is how they
disagree, and the one that disagrees in the permissive direction is the one that
lets an unverified account publish a quest.
"""

from collections.abc import Mapping
from typing import Any, cast

from django.db import transaction as db_transaction
from django.utils import timezone

from apps.users.enums import VerificationDecision, VerificationStatus
from apps.users.models import User, VerificationSubmission
from apps.users.serializers import (
    VerificationSubmissionSerializer,
    VerificationSubmitSerializer,
)
from config.errors import ServiceError

# A submission is a queue, not a stream: the page size is small because a
# reviewer works through them by hand.
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def _latest(user: User) -> VerificationSubmission | None:
    return (
        VerificationSubmission.objects.filter(user=user)
        .select_related("reviewed_by")
        .first()
    )


def submit(user: User, data: Mapping[str, Any]) -> VerificationSubmission:
    """Open a verification request for `user`.

    Refused when the account is already verified — there is nothing to review —
    and when one is already open, because two pending rows would let a reviewer
    approve one while the other sat in the queue and the account's standing would
    depend on which they happened to open. A database constraint backs that
    second rule up; this raises first so the caller gets a sentence rather than an
    IntegrityError.
    """
    if user.verification_status == VerificationStatus.VERIFIED:
        raise ServiceError("This account is already verified", 409)

    serializer = VerificationSubmitSerializer(data=data)
    if not serializer.is_valid():
        raise ServiceError(
            "Verification submission invalid",
            400,
            cast(Any, serializer.errors),
        )

    with db_transaction.atomic():
        if VerificationSubmission.objects.filter(
            user=user, status=VerificationDecision.PENDING
        ).exists():
            raise ServiceError("A verification request is already pending", 409)

        cleaned = cast(dict[str, Any], serializer.validated_data)
        submission = VerificationSubmission.objects.create(
            user=user,
            legal_name=cleaned["legal_name"],
            id_number=cleaned["id_number"],
        )

        # The account's standing follows the submission, in the same transaction:
        # a `pending` row that left the account `unverified` would let it publish
        # nothing while appearing to be in the queue.
        user.verification_status = VerificationStatus.PENDING
        user.save(update_fields=["verification_status", "updated_at"])

    return submission


def read_latest(user: User) -> VerificationSubmission | None:
    return _latest(user)


def pending_for_review(params: Mapping[str, Any]) -> dict[str, Any]:
    """The review queue, oldest first so nobody starves.

    Oldest first is the opposite of every other listing in this project. A queue
    sorted newest-first is one where a steady stream of new submissions means the
    oldest is never seen.
    """
    queryset = VerificationSubmission.objects.select_related("user", "reviewed_by")

    status = params.get("status") or VerificationDecision.PENDING
    if status not in VerificationDecision.values:
        raise ServiceError(
            "Unknown status",
            400,
            {"status": [f"must be one of {VerificationDecision.values}"]},
        )
    queryset = queryset.filter(status=status).order_by("submitted_at")

    page = _positive_int(params.get("page"), 1, "page")
    page_size = min(
        _positive_int(params.get("page_size"), DEFAULT_PAGE_SIZE, "page_size"),
        MAX_PAGE_SIZE,
    )

    total = queryset.count()
    start = (page - 1) * page_size
    rows = list(queryset[start : start + page_size])

    if page > 1 and not rows and total:
        raise ServiceError("That page is past the end of the queue", 404)

    return {
        "count": total,
        "page": page,
        "page_size": page_size,
        "results": rows,
    }


def _positive_int(raw: Any, default: int, field: str) -> int:
    if raw in (None, ""):
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ServiceError(
            f"{field} must be a positive integer",
            400,
            {field: ["must be a positive integer"]},
        ) from exc
    if value < 1:
        raise ServiceError(
            f"{field} must be a positive integer",
            400,
            {field: ["must be a positive integer"]},
        )
    return value


def _locked(submission_id: Any) -> VerificationSubmission:
    # `of=("self",)` locks only this row. Without it Postgres refuses the query
    # outright, because `reviewed_by` is nullable and therefore joins as an outer
    # join, and a nullable side cannot be locked.
    submission = (
        VerificationSubmission.objects.select_for_update(of=("self",))
        .select_related("user", "reviewed_by")
        .filter(pk=submission_id)
        .first()
    )
    if submission is None:
        raise ServiceError("Verification request not found", 404)
    return submission


def approve(reviewer: User, submission_id: Any) -> VerificationSubmission:
    """Mark a submission verified, and the account with it.

    Idempotent on an already-approved row: a reviewer who double-clicks gets the
    same answer rather than an error, and the account is not re-verified.
    """
    with db_transaction.atomic():
        submission = _locked(submission_id)

        if submission.status == VerificationDecision.APPROVED:
            return submission
        if submission.status != VerificationDecision.PENDING:
            raise ServiceError("That request has already been decided", 409)

        submission.status = VerificationDecision.APPROVED
        submission.reviewed_by = reviewer
        submission.reviewed_at = timezone.now()
        submission.save(update_fields=["status", "reviewed_by", "reviewed_at"])

        submission.user.verification_status = VerificationStatus.VERIFIED
        submission.user.save(update_fields=["verification_status", "updated_at"])

    return submission


def reject(
    reviewer: User,
    submission_id: Any,
    reason: str,
) -> VerificationSubmission:
    """Refuse a submission, recording why.

    The reason is required by the serializer, and the account's standing becomes
    `rejected` rather than returning to `unverified`: the difference is what tells
    the account holder their attempt was seen and refused, rather than never
    arriving.
    """
    cleaned = (reason or "").strip()
    if len(cleaned) < 5:
        raise ServiceError(
            "A rejection needs a reason",
            400,
            {"reason": ["must be at least 5 characters"]},
        )

    with db_transaction.atomic():
        submission = _locked(submission_id)

        if submission.status == VerificationDecision.REJECTED:
            return submission
        if submission.status != VerificationDecision.PENDING:
            raise ServiceError("That request has already been decided", 409)

        submission.status = VerificationDecision.REJECTED
        submission.rejection_reason = cleaned[:500]
        submission.reviewed_by = reviewer
        submission.reviewed_at = timezone.now()
        submission.save(
            update_fields=[
                "status",
                "rejection_reason",
                "reviewed_by",
                "reviewed_at",
            ]
        )

        submission.user.verification_status = VerificationStatus.REJECTED
        submission.user.save(update_fields=["verification_status", "updated_at"])

    return submission


def payload(submission: VerificationSubmission) -> dict[str, Any]:
    """The owner's view of one submission."""
    return cast(dict[str, Any], VerificationSubmissionSerializer(submission).data)
