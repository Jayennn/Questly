"""Verification: the account asks, an admin decides.

The rule this module exists to hold is that **only an admin decides**. Everything
else — a submission, a rejection reason, the account's standing — follows from
that, and the account's own endpoint cannot set `verification_status`.

`verification_status` on `User` is a projection of the newest submission, not an
independent field. Two sources of truth for "is this account verified" is how they
disagree, and the one that disagrees in the permissive direction is the one that
lets an unverified account publish a quest.
"""

import uuid
from collections.abc import Mapping
from datetime import timedelta
from typing import Any, cast

from django.conf import settings
from django.db import transaction as db_transaction
from django.db.models import Q
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.models import AuditAction
from apps.users.enums import VerificationDecision, VerificationStatus
from apps.users.models import ReviewClaim, User, VerificationSubmission
from apps.users.serializers import (
    VerificationSubmissionSerializer,
    VerificationSubmitSerializer,
)
from apps.users.services import documents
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

    if VerificationSubmission.objects.filter(
        user=user, status=VerificationDecision.PENDING
    ).exists():
        raise ServiceError("A verification request is already pending", 409)

    cleaned = cast(dict[str, Any], serializer.validated_data)
    document = documents.validate_document(data.get("file"))

    # The id is chosen here rather than by the database, because the object key
    # embeds it and the object is written before the row (§3.11 steps 2 and 3).
    submission_id = uuid.uuid4()
    key = documents.object_key(user.id, submission_id, document.extension)

    # Outside the transaction: an upload is a network call, and holding a row
    # lock across it would serialize every submission behind the slowest one.
    documents.store_document(key, document)

    try:
        with db_transaction.atomic():
            submission = VerificationSubmission.objects.create(
                id=submission_id,
                user=user,
                legal_name=cleaned["legal_name"],
                id_number=cleaned["id_number"],
                document_type=cleaned["document_type"],
                object_key=key,
            )

            # The account's standing follows the submission, in the same
            # transaction: a `pending` row that left the account `unverified`
            # would let it publish nothing while appearing to be in the queue.
            user.verification_status = VerificationStatus.PENDING_REVIEW
            user.save(update_fields=["verification_status", "updated_at"])
    except Exception:
        # The row did not commit, so the object is an orphan. Deleted here as
        # well as by the sweep: the sweep is the safety net, not the plan.
        documents.delete_document(key)
        raise

    return submission


def read_submission(
    submission_id: Any, *, reviewer: User | None = None
) -> VerificationSubmission:
    """One submission, optionally gated on the reviewer holding the claim.

    Without `reviewer` this is an internal read. With one, the claim is the
    authorization: an Admin who has not claimed the submission has no reason to
    read the identity number, and the contract makes the claim the only path to
    the document.
    """
    submission = (
        VerificationSubmission.objects.select_related("user", "reviewed_by")
        .filter(id=submission_id)
        .first()
    )
    if submission is None:
        raise ServiceError("Submission not found", 404)

    if reviewer is not None:
        held = ReviewClaim.objects.filter(
            submission=submission,
            admin=reviewer,
            expires_at__gt=timezone.now(),
        ).exists()
        if not held:
            raise ServiceError("Claim this submission before reading it", 403)

    return submission


def read_latest(user: User) -> VerificationSubmission | None:
    return _latest(user)


def pending_for_review(
    params: Mapping[str, Any], caller: User | None = None
) -> dict[str, Any]:
    """The review queue, oldest first so nobody starves.

    Oldest first is the opposite of every other listing in this project. A queue
    sorted newest-first is one where a steady stream of new submissions means the
    oldest is never seen.

    `caller` is needed only for `claimed=true`, which means "mine". Passing it
    explicitly rather than smuggling it through the query params keeps the filter
    a function of its arguments.
    """
    queryset = VerificationSubmission.objects.select_related(
        "user", "reviewed_by", "claim", "claim__admin"
    )

    status = params.get("status") or VerificationDecision.PENDING
    if status not in VerificationDecision.values:
        raise ServiceError(
            "Unknown status",
            400,
            {"status": [f"must be one of {VerificationDecision.values}"]},
        )
    queryset = queryset.filter(status=status)

    # `claimed=true` shows the caller's own claims; `false` shows what nobody has
    # taken. The queue needs both: one list to continue what you started, another
    # to pick up work — and an Admin should not have to read past other people's
    # claims to find either.
    claimed = params.get("claimed")
    now = timezone.now()
    if claimed in ("true", True):
        queryset = queryset.filter(
            claim__admin=caller,
            claim__expires_at__gt=now,
        )
    elif claimed in ("false", False):
        queryset = queryset.filter(
            Q(claim__isnull=True) | Q(claim__expires_at__lte=now)
        )

    submitted_from = _parsed_bound(params.get("submitted_from"), "submitted_from")
    if submitted_from is not None:
        queryset = queryset.filter(submitted_at__gte=submitted_from)
    submitted_to = _parsed_bound(params.get("submitted_to"), "submitted_to")
    if submitted_to is not None:
        queryset = queryset.filter(submitted_at__lte=submitted_to)

    sort = str(params.get("sort") or "submitted_at")
    if sort not in ("submitted_at", "-submitted_at"):
        raise ServiceError(
            "Unknown sort",
            400,
            {"sort": ["must be 'submitted_at' or '-submitted_at'"]},
        )
    queryset = queryset.order_by(sort)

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


def _parsed_bound(raw: Any, field: str) -> Any:
    """An inclusive ISO 8601 bound, or None when absent."""
    if raw in (None, ""):
        return None
    from django.utils.dateparse import parse_datetime

    parsed = parse_datetime(str(raw))
    if parsed is None:
        raise ServiceError(
            "Invalid date", 400, {field: ["must be an ISO 8601 date-time"]}
        )
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed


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


def _audit_decision(
    submission: VerificationSubmission, admin: User, approved: bool
) -> None:
    """Record a review decision.

    The identity number is deliberately absent: an audit entry is read by Admins
    and kept longer than the submission, and a full NIK in a log is a value that
    leaks by being retained.
    """
    # Raw column: pyright's django-stubs does not model `<fk>_id`.
    applicant_id = submission.user_id  # type: ignore[attr-defined]

    from apps.moderation.models import ModerationAction, ModerationActionType

    ModerationAction.objects.create(
        admin=admin,
        action=(
            ModerationActionType.VERIFICATION_APPROVED
            if approved
            else ModerationActionType.VERIFICATION_REJECTED
        ),
        target_type="user_verification",
        target_id=submission.id,
        reason=submission.rejection_reason if not approved else "",
    )

    audit.record(
        action=(
            AuditAction.VERIFICATION_APPROVED
            if approved
            else AuditAction.VERIFICATION_REJECTED
        ),
        object_type="user_verification",
        object_id=submission.id,
        actor=admin,
        metadata={
            "user_id": str(applicant_id),
            "legal_name": submission.legal_name,
        },
    )


def approve(
    reviewer: User,
    submission_id: Any,
    *,
    name_matches_document: bool,
) -> VerificationSubmission:
    """Mark a submission verified, and the account with it.

    Idempotent on an already-approved row: a reviewer who double-clicks gets the
    same answer rather than an error, and the account is not re-verified.

    `name_matches_document` is required, and required to be `True` for an
    approval. This build has no document to compare against yet, so the flag is
    the reviewer's assertion that the typed legal name is the name on the
    identity — and it is the assertion the withdrawal's name-match rule rests on.
    Recording it as `False` and approving anyway would store a check that failed.
    """
    if not name_matches_document:
        raise ServiceError(
            "Verification invalid",
            400,
            {
                "name_matches_document": [
                    "must be true to approve: the legal name has to match the "
                    "identity document"
                ]
            },
        )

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

        now = timezone.now()
        submission.name_matches_document = True
        # The retention clock starts at the decision, not at submission: the
        # document is kept because it is the record of an identity check that
        # happened, so the period runs from when it happened.
        submission.retention_until = _retention_deadline(now)
        submission.save(update_fields=["name_matches_document", "retention_until"])
        _release_claim(submission)

        submission.user.verification_status = VerificationStatus.VERIFIED
        submission.user.save(update_fields=["verification_status", "updated_at"])
        _audit_decision(submission, reviewer, approved=True)

    return submission


def reject(
    reviewer: User,
    submission_id: Any,
    reason: str,
    *,
    name_matches_document: bool | None = None,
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

        now = timezone.now()
        # Null stays null: a rejection may be for a blurred photograph, in which
        # case nobody compared the names and the flag must not claim they did.
        submission.name_matches_document = name_matches_document
        submission.retention_until = _retention_deadline(now)
        submission.save(update_fields=["name_matches_document", "retention_until"])
        _release_claim(submission)

        _audit_decision(submission, reviewer, approved=False)
        submission.user.verification_status = VerificationStatus.REJECTED
        submission.user.save(update_fields=["verification_status", "updated_at"])

    return submission


def payload(submission: VerificationSubmission) -> dict[str, Any]:
    """The owner's view of one submission."""
    return cast(dict[str, Any], VerificationSubmissionSerializer(submission).data)


def claim(admin: User, submission_id: Any) -> ReviewClaim:
    """E-63: take an exclusive, expiring lease on judging one submission.

    The claim is what authorizes E-08's signed URL, so it has to be exclusive:
    two Admins reading one identity document in parallel is two people making an
    independent decision about the same row, and the second one overwrites the
    first.

    A claim that has expired is not held by anyone, so the next Admin takes it
    rather than being refused. That is the whole reason it is a lease and not a
    lock — an Admin who closes the tab must not strand a submission.
    """
    now = timezone.now()
    expires_at = now + timedelta(minutes=settings.REVIEW_CLAIM_TTL_MINUTES)

    with db_transaction.atomic():
        submission = (
            VerificationSubmission.objects.select_for_update()
            .filter(id=submission_id)
            .first()
        )
        if submission is None:
            raise ServiceError("Submission not found", 404)

        if submission.status != VerificationDecision.PENDING:
            raise ServiceError("That submission has already been decided", 409)

        existing = (
            ReviewClaim.objects.select_for_update()
            .filter(submission=submission)
            .first()
        )

        if existing is not None and existing.expires_at > now:
            if existing.admin_id != admin.id:
                # The holder is not disclosed: naming them would tell one Admin
                # who else is working, which is not theirs to know.
                raise ServiceError(
                    "Another reviewer is currently handling that submission", 409
                )
            # Renewal by the same Admin: same row, later expiry.
            existing.expires_at = expires_at
            existing.save(update_fields=["expires_at"])
            return existing

        row, _ = ReviewClaim.objects.update_or_create(
            submission=submission,
            defaults={"admin": admin, "expires_at": expires_at},
        )

        audit.record(
            action=AuditAction.VERIFICATION_REVIEW_CLAIMED,
            object_type="user_verification",
            object_id=submission.id,
            actor=admin,
            metadata={"expires_at": expires_at.isoformat()},
        )

        return row


def _release_claim(submission: VerificationSubmission) -> None:
    """Drop the lease when a decision lands.

    Deleted rather than expired: a decided submission is nobody's to claim, and
    leaving a live claim on it would make `claimed=true` show work that is done.
    """
    ReviewClaim.objects.filter(submission=submission).delete()


def _retention_deadline(moment: Any) -> Any:
    """When this document may be deleted: the configured years from the decision."""
    return moment + timedelta(days=365 * settings.KTP_RETENTION_YEARS)


def retention_policy() -> dict[str, Any]:
    """The policy object E-06 and E-08 return.

    `decision_status: locked` and `policy: retain_after_decision` are the
    contract's values, and this build keeps them: a decision does not delete the
    document. What it adds is `retention_years` and a per-submission
    `retention_until`, because UU 27/2022 Pasal 21 requires the retention period
    to be stated and Pasal 43 requires deletion once the data is no longer needed
    — "keep it forever" satisfies neither.
    """
    return {
        "decision_status": "locked",
        "policy": "retain_after_decision",
        "retention_years": settings.KTP_RETENTION_YEARS,
        "pending_max_age_hours": settings.PENDING_MAX_AGE_HOURS,
        "presigned_url_ttl_seconds": settings.PRESIGNED_URL_TTL_SECONDS,
        "metadata_retained": [
            "document_type",
            "status",
            "submitted_at",
            "reviewed_at",
            "reviewed_by",
            "rejection_reason",
        ],
        "document_state": "retained",
    }


def due_for_purge(now: Any = None) -> Any:
    """Submissions whose retention period has run out and whose image remains.

    Only `retained` rows with a key: a purged row has nothing left to delete, and a
    submission made before storage existed has no object at all.
    """
    moment = now or timezone.now()
    return VerificationSubmission.objects.filter(
        document_state="retained",
        retention_until__isnull=False,
        retention_until__lte=moment,
    ).exclude(object_key="")


def purge_expired_documents(now: Any = None) -> list[VerificationSubmission]:
    """Delete the image of every submission past its retention period.

    UU 27/2022 Pasal 43 requires the data to be deleted once it is no longer
    needed, and `retention_until` is the promise made about when that is. The row
    survives: what expires is the identity document, not the record that a
    decision was made — an audit trail that forgets its decisions is not one.

    The object is deleted first and the row updated second, so a failure leaves a
    row still pointing at a live object rather than a row claiming to have purged
    something that is still in the bucket. The orphan sweep covers the other
    order's failure, and this one has no such gap.
    """
    purged: list[VerificationSubmission] = []

    for submission in due_for_purge(now):
        key = submission.object_key
        documents.delete_document(key)

        submission.object_key = ""
        submission.document_state = "purged"
        submission.save(update_fields=["object_key", "document_state"])

        audit.record(
            action=AuditAction.KTP_DOCUMENT_PURGED,
            object_type="user_verification",
            object_id=submission.id,
            actor_label="system:retention",
            metadata={
                "retention_until": submission.retention_until.isoformat()
                if submission.retention_until
                else None,
                # The key, not a URL: a key names the object without granting
                # access to it, and after this call there is nothing there.
                "object_key": key,
            },
        )
        purged.append(submission)

    return purged


def stale_pending(now: Any = None) -> Any:
    """Undecided submissions old enough to escalate, and those old enough to expire.

    Escalation is a queue-ordering concern — the queue is already oldest-first, so
    what the sweep does is make the oldest impossible to miss. Expiry is a state
    change: at twice the age the submission stops being decidable, because nobody
    is going to decide it and the account must not stay blocked.
    """
    moment = now or timezone.now()
    escalate_before = moment - timedelta(hours=settings.PENDING_MAX_AGE_HOURS)
    expire_before = moment - timedelta(hours=2 * settings.PENDING_MAX_AGE_HOURS)
    return (
        VerificationSubmission.objects.filter(
            status=VerificationDecision.PENDING,
            submitted_at__lt=escalate_before,
        ),
        VerificationSubmission.objects.filter(
            status=VerificationDecision.PENDING,
            submitted_at__lt=expire_before,
        ),
    )


def expire_stale(now: Any = None) -> list[VerificationSubmission]:
    """Expire submissions nobody decided within twice the pending window.

    The account returns to `unverified` so it can submit again. Leaving it at
    `pending_review` would be a lock with no key: `pending_review` cannot publish,
    cannot apply, and cannot withdraw, and the only path out was a decision nobody
    was going to make.
    """
    moment = now or timezone.now()
    _, due = stale_pending(moment)
    ids = list(due.values_list("id", flat=True))

    expired: list[VerificationSubmission] = []
    for submission_id in ids:
        with db_transaction.atomic():
            submission = (
                VerificationSubmission.objects.select_for_update()
                .select_related("user")
                .filter(id=submission_id)
                .first()
            )
            if submission is None or submission.status != VerificationDecision.PENDING:
                continue

            submission.status = VerificationDecision.EXPIRED
            submission.reviewed_at = moment
            submission.rejection_reason = (
                "No reviewer decided this submission in time. Please submit again."
            )
            submission.save(update_fields=["status", "reviewed_at", "rejection_reason"])
            _release_claim(submission)

            user = submission.user
            # Only if this is still the account's standing: a later submission
            # may already have moved it.
            if user.verification_status == VerificationStatus.PENDING_REVIEW:
                user.verification_status = VerificationStatus.UNVERIFIED
                user.save(update_fields=["verification_status", "updated_at"])

            audit.record(
                action=AuditAction.VERIFICATION_EXPIRED,
                object_type="user_verification",
                object_id=submission.id,
                actor_label="system",
                metadata={"submitted_at": submission.submitted_at.isoformat()},
            )
            expired.append(submission)

    return expired
