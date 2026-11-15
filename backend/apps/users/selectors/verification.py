"""Reads of verification submissions: the account's own, and a reviewer's queue.

These are the queries, separated from the decisions in
`apps.users.services.verification` per AGENTS.md's split — services mutate,
selectors read. Nothing here writes, and nothing here decides: a submission is
returned as it stands, and the caller still has to hold the claim to see it.
"""

from collections.abc import Mapping
from typing import Any

from django.db.models import Q
from django.utils import timezone

from apps.users.enums import VerificationDecision
from apps.users.models import ReviewClaim, User, VerificationSubmission
from config.errors import ErrorCode, ServiceError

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
        raise ServiceError(
            "Submission not found", 404, code=ErrorCode.VERIFICATION_NOT_FOUND
        )

    if reviewer is not None:
        held = ReviewClaim.objects.filter(
            submission=submission,
            admin=reviewer,
            expires_at__gt=timezone.now(),
        ).exists()
        if not held:
            raise ServiceError(
                "Claim this submission before reading it",
                403,
                code=ErrorCode.VERIFICATION_NOT_CLAIMED,
            )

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
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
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
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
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
        raise ServiceError(
            "That page is past the end of the queue",
            404,
            code=ErrorCode.PAGE_OUT_OF_RANGE,
        )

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
            "Invalid date",
            400,
            {field: ["must be an ISO 8601 date-time"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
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
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        ) from exc
    if value < 1:
        raise ServiceError(
            f"{field} must be a positive integer",
            400,
            {field: ["must be a positive integer"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )
    return value
