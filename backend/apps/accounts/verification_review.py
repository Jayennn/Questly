"""Identity verification review: the queue, the claim, and the two decisions.

Three rules shape this module, and each one exists because the alternative leaks
something:

* A listing never carries a document. The queue describes who is waiting; the
  image is reachable only through a claim, so a listing cannot be scraped for
  identity documents.
* A decision requires an unexpired claim held by the deciding Admin, so two
  reviewers cannot judge one identity in parallel and neither can judge it
  anonymously.
* A decision writes `verification_status` and nothing else on the account.
  `account_status` is a separate fact with its own action, so an approval can
  never become an undocumented un-ban.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts.exceptions import ApiError
from apps.accounts.models import (
    ReviewClaim,
    User,
    UserVerification,
    VerificationReviewStatus,
    VerificationStatus,
)
from apps.audit.models import AuditAction, AuditLog, AuditObjectType
from config.canonical import iso_utc

#: The signed URL lifetime reported to clients. The document itself is retained;
#: only the link is short-lived.
PRESIGNED_URL_TTL_SECONDS = 600

#: The retention decision is final for the MVP: no purge runs at decision time.
RETENTION_DECISION_STATUS = "locked"

#: The minimum record that must survive alongside a retained document, so a
#: later review can reconstruct what was decided and when.
RETAINED_METADATA_FIELDS: tuple[str, ...] = (
    "document_type",
    "status",
    "submitted_at",
    "reviewed_at",
    "reviewed_by",
    "rejection_reason",
)

#: How much of an account's submission history its own status read returns.
HISTORY_LIMIT = 10

#: The statuses a reviewer may ask the queue for.
QUEUE_STATUSES: frozenset[str] = frozenset(VerificationReviewStatus.values)

#: What the queue shows when a reviewer does not ask for a status: the work that
#: is still waiting, which is the only reason to open the queue.
DEFAULT_QUEUE_STATUSES: list[str] = [str(VerificationReviewStatus.PENDING)]

#: The orderings the queue honours. Oldest first is the default, because a queue
#: is worked in the order it accumulated.
QUEUE_SORTS: frozenset[str] = frozenset({"submitted_at", "-submitted_at"})


@dataclass(frozen=True)
class Decision:
    """The result of one review decision.

    Carries both rows the decision touched, so a view can render the submission
    and the account state it produced without re-reading either.
    """

    verification: UserVerification
    user: User


def retention_policy() -> dict[str, Any]:
    """Return the retention policy object clients display next to a submission."""
    return {
        "decision_status": RETENTION_DECISION_STATUS,
        "policy": settings.KTP_RETENTION_POLICY,
        "presigned_url_ttl_seconds": PRESIGNED_URL_TTL_SECONDS,
        "pending_max_age_hours": settings.KTP_PENDING_MAX_AGE_HOURS,
        "orphan_upload_max_age_hours": settings.KTP_ORPHAN_MAX_AGE_HOURS,
        "metadata_retained": list(RETAINED_METADATA_FIELDS),
    }


def can_resubmit(user: User) -> bool:
    """Whether this account may submit another identity document.

    A rejection is a request to try again, not a dead end. An account that is
    already verified has nothing to submit, and one under review already has a
    document an Admin is judging.
    """
    return user.verification_status in (
        VerificationStatus.UNVERIFIED,
        VerificationStatus.REJECTED,
    )


def status_payload(user: User) -> dict[str, Any]:
    """Build the account owner's own verification status response."""
    submissions = list(user.verification_submissions.all()[:HISTORY_LIMIT])
    latest = submissions[0] if submissions else None
    return {
        "verification_status": user.verification_status,
        "account_status": user.account_status,
        "can_resubmit": can_resubmit(user),
        "latest": _submission_for_owner(latest) if latest is not None else None,
        "retention": retention_policy(),
        "history": [
            {
                "id": str(submission.id),
                "status": submission.status,
                "submitted_at": iso_utc(submission.submitted_at),
                "reviewed_at": iso_utc(submission.reviewed_at),
                "document_state": submission.document_state,
            }
            for submission in submissions
        ],
    }


def _submission_for_owner(submission: UserVerification) -> dict[str, Any]:
    """Render one submission for its owner, without the storage key.

    The rejection reason is included only on a rejected row, because on any other
    row it is null by constraint and reporting it would suggest a decision that
    has not happened.
    """
    payload: dict[str, Any] = {
        "id": str(submission.id),
        "document_type": submission.document_type,
        "status": submission.status,
        "submitted_at": iso_utc(submission.submitted_at),
        "reviewed_at": iso_utc(submission.reviewed_at),
        "document_state": submission.document_state,
    }
    if submission.status == VerificationReviewStatus.REJECTED:
        payload["rejection_reason"] = submission.rejection_reason
    return payload


@dataclass(frozen=True)
class QueueFilters:
    """The validated query parameters of one review queue request."""

    statuses: list[str]
    claimed: bool | None
    submitted_from: datetime | None
    submitted_to: datetime | None
    sort: str


def queue_submissions(filters: QueueFilters, *, admin: User) -> QuerySet[UserVerification]:
    """Return the submissions a reviewer may see, in the requested order.

    The `claimed` filter is relative to the caller: `true` is the reviewer's own
    work and `false` is everything they may still claim, which includes a
    submission another Admin holds. A claim that has expired is not a claim, so
    lapsed work reappears here without a sweep having to clean anything up.
    """
    queryset = UserVerification.objects.filter(status__in=filters.statuses).select_related("user")
    if filters.submitted_from is not None:
        queryset = queryset.filter(submitted_at__gte=filters.submitted_from)
    if filters.submitted_to is not None:
        queryset = queryset.filter(submitted_at__lte=filters.submitted_to)

    now = timezone.now()
    held_by_caller = Q(
        review_claim__isnull=False,
        review_claim__admin=admin,
        review_claim__expires_at__gt=now,
    )
    if filters.claimed is True:
        queryset = queryset.filter(held_by_caller)
    elif filters.claimed is False:
        queryset = queryset.exclude(held_by_caller)

    return queryset.order_by(filters.sort, "id")


def serialize_queue_rows(
    submissions: list[UserVerification], *, admin: User
) -> list[dict[str, Any]]:
    """Render queue rows, including each account's earlier submission count.

    Two extra reads serve the whole page rather than one per row: the submission
    totals per account, and the claims that are still live. Neither is a
    per-row query, so a page of twenty costs the same as a page of one.
    """
    earlier = _earlier_submission_counts(submissions)
    claims = _active_claims(submissions)
    rows: list[dict[str, Any]] = []
    for submission in submissions:
        claim = claims.get(submission.id)
        rows.append(
            {
                "id": str(submission.id),
                "status": submission.status,
                "submitted_at": iso_utc(submission.submitted_at),
                "claimed_by": str(claim.admin_id) if claim is not None else None,
                "claimed_at": iso_utc(claim.claimed_at) if claim is not None else None,
                "document_state": submission.document_state,
                "user": {
                    "id": str(submission.user_id),
                    "full_name": submission.user.full_name,
                    "email": submission.user.email,
                    "account_status": submission.user.account_status,
                    "verification_status": submission.user.verification_status,
                    "previous_submissions": earlier.get(submission.id, 0),
                },
            }
        )
    return rows


def _earlier_submission_counts(submissions: list[UserVerification]) -> dict[uuid.UUID, int]:
    """Return, per listed submission, how many that account submitted before it.

    Before, not besides: a reviewer reading the queue wants to know whether this
    is someone's first attempt, and counting a later attempt as history would
    answer a different question. The ordering is the one the queue itself uses,
    with the identifier as the tie-break, so two submissions in the same second
    still have one answer. One query serves the whole page.
    """
    user_ids = {submission.user_id for submission in submissions}
    if not user_ids:
        return {}
    rows = (
        UserVerification.objects.filter(user_id__in=user_ids)
        .order_by("user_id", "submitted_at", "id")
        .values_list("id", "user_id")
    )
    seen: dict[uuid.UUID, int] = {}
    counts: dict[uuid.UUID, int] = {}
    for submission_id, user_id in rows:
        counts[submission_id] = seen.get(user_id, 0)
        seen[user_id] = counts[submission_id] + 1
    return counts


def _active_claims(submissions: list[UserVerification]) -> dict[uuid.UUID, ReviewClaim]:
    """Return the claims that still confer authority, keyed by submission."""
    ids = [submission.id for submission in submissions]
    if not ids:
        return {}
    claims = ReviewClaim.objects.filter(verification_id__in=ids, expires_at__gt=timezone.now())
    return {claim.verification_id: claim for claim in claims}


def claim_submission(*, admin: User, verification_id: str) -> tuple[ReviewClaim, UserVerification]:
    """Take the review claim on one pending submission.

    Returns the claim together with the submission it covers, so the caller can
    render both without reading the relationship back. The same Admin may call
    again to extend the claim; a different Admin is refused without being told
    who holds it, because the identity of a reviewer is not part of the answer a
    blocked reviewer needs.
    """
    with transaction.atomic():
        submission = _locked_submission(verification_id)
        if submission.status != VerificationReviewStatus.PENDING:
            raise ApiError(
                "INVALID_STATE",
                "This submission has already been decided; there is nothing left to review.",
            )
        now = timezone.now()
        existing = ReviewClaim.objects.select_for_update().filter(verification=submission).first()
        if existing is not None and existing.is_active(now=now) and existing.admin_id != admin.id:
            raise ApiError(
                "REVIEW_ALREADY_CLAIMED",
                "Another Admin holds the review claim on this submission.",
            )
        expires_at = now + timedelta(minutes=settings.REVIEW_CLAIM_TTL_MINUTES)
        if existing is None:
            claim = ReviewClaim.objects.create(
                verification=submission,
                admin=admin,
                claimed_at=now,
                expires_at=expires_at,
            )
        else:
            claim = existing
            claim.admin = admin
            claim.claimed_at = now
            claim.expires_at = expires_at
            claim.save(update_fields=["admin", "claimed_at", "expires_at"])
        _record(
            admin,
            AuditAction.VERIFICATION_REVIEW_CLAIMED,
            submission,
            {"expires_at": iso_utc(claim.expires_at), "renewed": existing is not None},
        )
        return claim, submission


def serialize_claim(claim: ReviewClaim, submission: UserVerification) -> dict[str, Any]:
    """Render a claim and the submission it authorises, without the document.

    The submission is passed in rather than read through the claim, because the
    caller already holds it and a second read would be a query for a value that
    cannot have changed inside the transaction that just wrote the claim.
    """
    return {
        "claim": {
            "id": str(claim.id),
            "verification_id": str(submission.id),
            "admin_id": str(claim.admin_id),
            "claimed_at": iso_utc(claim.claimed_at),
            "expires_at": iso_utc(claim.expires_at),
        },
        "submission": {
            "id": str(submission.id),
            "status": submission.status,
            "document_state": submission.document_state,
        },
    }


def approve_submission(*, admin: User, verification_id: str) -> Decision:
    """Approve a pending submission and open transaction access for the account.

    The document is retained: approval records a decision, it does not dispose of
    the evidence the decision was based on.
    """
    return _decide(
        admin=admin,
        verification_id=verification_id,
        outcome=VerificationReviewStatus.APPROVED,
        action=AuditAction.VERIFICATION_APPROVED,
        rejection_reason=None,
    )


def reject_submission(*, admin: User, verification_id: str, reason: str) -> Decision:
    """Reject a pending submission, recording the reason shown to the account."""
    return _decide(
        admin=admin,
        verification_id=verification_id,
        outcome=VerificationReviewStatus.REJECTED,
        action=AuditAction.VERIFICATION_REJECTED,
        rejection_reason=reason,
    )


def serialize_decision(decision: Decision) -> dict[str, Any]:
    """Render one decision, the account state it produced, and the sanction fact.

    `sanction_unchanged` is always true and is reported anyway: a reviewer needs
    to see that approving an identity did not lift a suspension, rather than
    infer it from the absence of a field.
    """
    verification = decision.verification
    user = decision.user
    rejected = verification.status == VerificationReviewStatus.REJECTED
    verification_body: dict[str, Any] = {
        "id": str(verification.id),
        "status": verification.status,
        "reviewed_at": iso_utc(verification.reviewed_at),
        "reviewed_by": str(verification.reviewed_by_id) if verification.reviewed_by_id else None,
        "document_state": verification.document_state,
    }
    user_body: dict[str, Any] = {
        "id": str(user.id),
        "account_status": user.account_status,
        "verification_status": user.verification_status,
    }
    if rejected:
        # A rejection is the one decision that asks for another attempt, so the
        # reason and the answer to "may I resubmit" belong to it alone.
        verification_body["rejection_reason"] = verification.rejection_reason
        user_body["can_resubmit"] = can_resubmit(user)
    return {
        "verification": verification_body,
        "user": user_body,
        "sanction_unchanged": True,
    }


def _decide(
    *,
    admin: User,
    verification_id: str,
    outcome: VerificationReviewStatus,
    action: AuditAction,
    rejection_reason: str | None,
) -> Decision:
    """Record one review decision inside a single transaction.

    Both rows are locked and re-read before anything is written, so two reviewers
    cannot decide one submission and a decision cannot be based on a stale read.
    The claim is released here because a decided submission has nothing left to
    review; leaving the claim in place would hide it from the queue's `claimed`
    filter without any way to clear it.
    """
    with transaction.atomic():
        submission = _locked_submission(verification_id)
        user = User.objects.select_for_update().get(id=submission.user_id)
        # The state check comes first: a decided submission has no claim left to
        # hold, so answering "you have not claimed this" would send a reviewer
        # looking for a claim that the decision already released.
        if submission.status != VerificationReviewStatus.PENDING:
            raise ApiError(
                "INVALID_STATE",
                "This submission has already been decided; there is nothing left to review.",
            )
        _require_active_claim(submission, admin)
        status_before = user.verification_status
        now = timezone.now()
        submission.status = outcome
        submission.reviewed_by = admin
        submission.reviewed_at = now
        submission.rejection_reason = rejection_reason
        submission.save(update_fields=["status", "reviewed_by", "reviewed_at", "rejection_reason"])
        ReviewClaim.objects.filter(verification=submission).delete()

        status_after = (
            VerificationStatus.VERIFIED
            if outcome == VerificationReviewStatus.APPROVED
            else VerificationStatus.REJECTED
        )
        # Only this field. `account_status` is deliberately not in the write, so
        # a decision cannot clear a sanction even by accident.
        user.verification_status = status_after
        user.save(update_fields=["verification_status"])

        metadata: dict[str, Any] = {
            "verification_status_before": str(status_before),
            "verification_status_after": str(status_after),
            "account_status": str(user.account_status),
        }
        if rejection_reason is not None:
            metadata["rejection_reason"] = rejection_reason
        _record(admin, action, submission, metadata)
        return Decision(verification=submission, user=user)


def _locked_submission(verification_id: str) -> UserVerification:
    """Lock and return one submission, answering 404 for anything unusable.

    A malformed identifier and a missing one give the same answer on purpose: an
    Admin endpoint that distinguishes them would let a caller enumerate which
    submissions exist.
    """
    try:
        parsed = uuid.UUID(str(verification_id))
    except ValueError as exc:
        raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.") from exc
    submission = UserVerification.objects.select_for_update().filter(id=parsed).first()
    if submission is None:
        raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")
    return submission


def _require_active_claim(submission: UserVerification, admin: User) -> None:
    """Refuse a decision by an Admin who does not hold a live claim."""
    claim = ReviewClaim.objects.filter(verification=submission, admin=admin).first()
    if claim is None or not claim.is_active():
        raise ApiError(
            "REVIEW_NOT_CLAIMED",
            "Claim this submission for review before deciding it.",
        )


def _record(
    admin: User,
    action: AuditAction,
    submission: UserVerification,
    metadata: dict[str, Any],
) -> None:
    """Write the audit row for one review action."""
    AuditLog.objects.create(
        actor=admin,
        action=action,
        object_type=AuditObjectType.USER_VERIFICATION,
        object_id=submission.id,
        metadata=metadata,
    )
