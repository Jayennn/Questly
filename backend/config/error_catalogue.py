"""The stable application error catalogue and HTTP status mappings.

One enum member per code plus the HTTP status mapped to it. Nothing here
imports the application: the catalogue is declarative, so `ApiError` can read
it at module import instead of inside a constructor, and no import cycle exists
between the app layer and `config`.

A code exists once, with one status (or two context-dependent statuses), and a
raise site that disagrees is a `ValueError` rather than a silent drift.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum


class ErrorCode(StrEnum):
    """Every application error code, defined once.

    The member name and its value are the same string, so `ErrorCode.X == "X"`
    and a second definition of the same code is a duplicate enum member — a
    definition error, not a review comment.
    """

    # Authentication and authorization
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    TOKEN_REVOKED = "TOKEN_REVOKED"
    REFRESH_REPLAY_DETECTED = "REFRESH_REPLAY_DETECTED"
    SESSION_TERMINATED = "SESSION_TERMINATED"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    FORBIDDEN_ROLE = "FORBIDDEN_ROLE"
    FORBIDDEN_RESOURCE = "FORBIDDEN_RESOURCE"
    ACCOUNT_BANNED = "ACCOUNT_BANNED"
    ACCOUNT_SUSPENDED = "ACCOUNT_SUSPENDED"
    ACCOUNT_NOT_VERIFIED = "ACCOUNT_NOT_VERIFIED"
    REVIEW_NOT_CLAIMED = "REVIEW_NOT_CLAIMED"
    REVIEW_ALREADY_CLAIMED = "REVIEW_ALREADY_CLAIMED"

    # Validation, uniqueness, and continuation
    VALIDATION_ERROR = "VALIDATION_ERROR"
    EMAIL_ALREADY_REGISTERED = "EMAIL_ALREADY_REGISTERED"
    PHONE_ALREADY_REGISTERED = "PHONE_ALREADY_REGISTERED"
    UNSUPPORTED_DOCUMENT_TYPE = "UNSUPPORTED_DOCUMENT_TYPE"
    ALREADY_VERIFIED = "ALREADY_VERIFIED"
    VERIFICATION_ALREADY_PENDING = "VERIFICATION_ALREADY_PENDING"
    INVALID_STATE = "INVALID_STATE"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    UNSUPPORTED_FILE_TYPE = "UNSUPPORTED_FILE_TYPE"
    IDEMPOTENCY_KEY_REUSED = "IDEMPOTENCY_KEY_REUSED"
    IDEMPOTENCY_IN_PROGRESS = "IDEMPOTENCY_IN_PROGRESS"
    INVALID_CURSOR = "INVALID_CURSOR"
    CURSOR_FILTER_MISMATCH = "CURSOR_FILTER_MISMATCH"
    POLL_CURSOR_TOO_OLD = "POLL_CURSOR_TOO_OLD"
    RATE_LIMITED = "RATE_LIMITED"

    # Wallet, payment, escrow, and withdrawal
    INSUFFICIENT_BALANCE = "INSUFFICIENT_BALANCE"
    WITHDRAWAL_IN_PROGRESS = "WITHDRAWAL_IN_PROGRESS"
    WITHDRAWAL_NOT_RECONCILABLE = "WITHDRAWAL_NOT_RECONCILABLE"
    RECONCILIATION_WINDOW_EXPIRED = "RECONCILIATION_WINDOW_EXPIRED"
    INVALID_SIGNATURE = "INVALID_SIGNATURE"
    AMOUNT_MISMATCH = "AMOUNT_MISMATCH"
    CURRENCY_MISMATCH = "CURRENCY_MISMATCH"
    DEPENDENCY_UNAVAILABLE = "DEPENDENCY_UNAVAILABLE"
    ESCROW_ALREADY_RELEASED = "ESCROW_ALREADY_RELEASED"

    # Quests, applications, and work
    QUEST_NOT_AVAILABLE = "QUEST_NOT_AVAILABLE"
    QUEST_EXPIRED = "QUEST_EXPIRED"
    SELF_APPLICATION_FORBIDDEN = "SELF_APPLICATION_FORBIDDEN"
    LEVEL_REQUIREMENT_NOT_MET = "LEVEL_REQUIREMENT_NOT_MET"
    APPLICATION_ALREADY_EXISTS = "APPLICATION_ALREADY_EXISTS"
    APPLICATION_NOT_DECIDABLE = "APPLICATION_NOT_DECIDABLE"
    APPLICANT_NOT_ELIGIBLE = "APPLICANT_NOT_ELIGIBLE"
    QUEST_NOT_CANCELLABLE = "QUEST_NOT_CANCELLABLE"
    QUEST_NOT_CANCELLABLE_BY_ADVENTURER = "QUEST_NOT_CANCELLABLE_BY_ADVENTURER"
    QUEST_NOT_STARTABLE = "QUEST_NOT_STARTABLE"
    QUEST_NOT_IN_PROGRESS = "QUEST_NOT_IN_PROGRESS"
    LOCATION_TRACKING_INACTIVE = "LOCATION_TRACKING_INACTIVE"
    EVIDENCE_ALREADY_SUBMITTED = "EVIDENCE_ALREADY_SUBMITTED"
    EVIDENCE_REJECTED = "EVIDENCE_REJECTED"
    QUEST_NOT_CONFIRMABLE = "QUEST_NOT_CONFIRMABLE"
    CONTENT_PROHIBITED = "CONTENT_PROHIBITED"

    # Ratings, chat, and reports
    RATING_NOT_OPEN = "RATING_NOT_OPEN"
    RATING_WINDOW_CLOSED = "RATING_WINDOW_CLOSED"
    RATING_ALREADY_SUBMITTED = "RATING_ALREADY_SUBMITTED"
    CHAT_NOT_AVAILABLE = "CHAT_NOT_AVAILABLE"
    TARGET_NOT_FOUND = "TARGET_NOT_FOUND"
    DUPLICATE_REPORT = "DUPLICATE_REPORT"
    SELF_REPORT_FORBIDDEN = "SELF_REPORT_FORBIDDEN"
    FORWARD_DESTINATION_MISMATCH = "FORWARD_DESTINATION_MISMATCH"
    REPORT_ALREADY_HANDLED = "REPORT_ALREADY_HANDLED"
    REPORT_TARGET_MISMATCH = "REPORT_TARGET_MISMATCH"
    MESSAGE_ALREADY_DELETED = "MESSAGE_ALREADY_DELETED"

    # Moderation and infrastructure
    QUEST_NOT_DELETABLE = "QUEST_NOT_DELETABLE"
    QUEST_DEADLINE_PASSED = "QUEST_DEADLINE_PASSED"
    ASSIGNMENT_START_TIMEOUT = "ASSIGNMENT_START_TIMEOUT"
    SELF_LIFT_FORBIDDEN = "SELF_LIFT_FORBIDDEN"
    LIFT_REASON_NOT_APPLICABLE = "LIFT_REASON_NOT_APPLICABLE"
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    INTERNAL_ERROR = "INTERNAL_ERROR"

    # Retired code: kept so legacy clients can still recognise it, never
    # emitted by current endpoints. `RETIRED_CODES` excludes it from emission.
    QUEST_ALREADY_DELETED = "QUEST_ALREADY_DELETED"


ERROR_STATUSES: Mapping[ErrorCode, frozenset[int]] = {
    ErrorCode.AUTHENTICATION_REQUIRED: frozenset({401}),
    ErrorCode.TOKEN_EXPIRED: frozenset({401}),
    ErrorCode.TOKEN_REVOKED: frozenset({401}),
    ErrorCode.REFRESH_REPLAY_DETECTED: frozenset({401}),
    ErrorCode.SESSION_TERMINATED: frozenset({401}),
    ErrorCode.INVALID_CREDENTIALS: frozenset({401}),
    ErrorCode.FORBIDDEN_ROLE: frozenset({403}),
    ErrorCode.FORBIDDEN_RESOURCE: frozenset({403}),
    ErrorCode.ACCOUNT_BANNED: frozenset({403}),
    ErrorCode.ACCOUNT_SUSPENDED: frozenset({403}),
    ErrorCode.ACCOUNT_NOT_VERIFIED: frozenset({403}),
    ErrorCode.REVIEW_NOT_CLAIMED: frozenset({403}),
    ErrorCode.REVIEW_ALREADY_CLAIMED: frozenset({409}),
    ErrorCode.VALIDATION_ERROR: frozenset({400}),
    ErrorCode.EMAIL_ALREADY_REGISTERED: frozenset({409}),
    ErrorCode.PHONE_ALREADY_REGISTERED: frozenset({409}),
    ErrorCode.UNSUPPORTED_DOCUMENT_TYPE: frozenset({400}),
    ErrorCode.ALREADY_VERIFIED: frozenset({409}),
    ErrorCode.VERIFICATION_ALREADY_PENDING: frozenset({409}),
    ErrorCode.INVALID_STATE: frozenset({409}),
    ErrorCode.FILE_TOO_LARGE: frozenset({413}),
    ErrorCode.UNSUPPORTED_FILE_TYPE: frozenset({415}),
    ErrorCode.IDEMPOTENCY_KEY_REUSED: frozenset({409}),
    ErrorCode.IDEMPOTENCY_IN_PROGRESS: frozenset({409}),
    ErrorCode.INVALID_CURSOR: frozenset({400}),
    ErrorCode.CURSOR_FILTER_MISMATCH: frozenset({400}),
    ErrorCode.POLL_CURSOR_TOO_OLD: frozenset({400}),
    ErrorCode.RATE_LIMITED: frozenset({429}),
    # 402 on quest publish, 400 on withdrawal.
    ErrorCode.INSUFFICIENT_BALANCE: frozenset({402, 400}),
    ErrorCode.WITHDRAWAL_IN_PROGRESS: frozenset({409}),
    ErrorCode.WITHDRAWAL_NOT_RECONCILABLE: frozenset({409}),
    ErrorCode.RECONCILIATION_WINDOW_EXPIRED: frozenset({409}),
    ErrorCode.INVALID_SIGNATURE: frozenset({400}),
    ErrorCode.AMOUNT_MISMATCH: frozenset({400}),
    ErrorCode.CURRENCY_MISMATCH: frozenset({400}),
    ErrorCode.DEPENDENCY_UNAVAILABLE: frozenset({503}),
    ErrorCode.ESCROW_ALREADY_RELEASED: frozenset({409}),
    ErrorCode.QUEST_NOT_AVAILABLE: frozenset({409}),
    ErrorCode.QUEST_EXPIRED: frozenset({409}),
    ErrorCode.SELF_APPLICATION_FORBIDDEN: frozenset({403}),
    ErrorCode.LEVEL_REQUIREMENT_NOT_MET: frozenset({403}),
    ErrorCode.APPLICATION_ALREADY_EXISTS: frozenset({409}),
    ErrorCode.APPLICATION_NOT_DECIDABLE: frozenset({409}),
    ErrorCode.APPLICANT_NOT_ELIGIBLE: frozenset({409}),
    ErrorCode.QUEST_NOT_CANCELLABLE: frozenset({409}),
    ErrorCode.QUEST_NOT_CANCELLABLE_BY_ADVENTURER: frozenset({409}),
    ErrorCode.QUEST_NOT_STARTABLE: frozenset({409}),
    ErrorCode.QUEST_NOT_IN_PROGRESS: frozenset({409}),
    # 409 for the Adventurer writing, 403 for a participant reading.
    ErrorCode.LOCATION_TRACKING_INACTIVE: frozenset({409, 403}),
    ErrorCode.EVIDENCE_ALREADY_SUBMITTED: frozenset({409}),
    ErrorCode.EVIDENCE_REJECTED: frozenset({422}),
    ErrorCode.QUEST_NOT_CONFIRMABLE: frozenset({409}),
    ErrorCode.CONTENT_PROHIBITED: frozenset({422}),
    ErrorCode.RATING_NOT_OPEN: frozenset({403}),
    ErrorCode.RATING_WINDOW_CLOSED: frozenset({410}),
    ErrorCode.RATING_ALREADY_SUBMITTED: frozenset({409}),
    ErrorCode.CHAT_NOT_AVAILABLE: frozenset({403}),
    ErrorCode.TARGET_NOT_FOUND: frozenset({404}),
    ErrorCode.DUPLICATE_REPORT: frozenset({409}),
    ErrorCode.SELF_REPORT_FORBIDDEN: frozenset({403}),
    ErrorCode.FORWARD_DESTINATION_MISMATCH: frozenset({409}),
    ErrorCode.REPORT_ALREADY_HANDLED: frozenset({409}),
    ErrorCode.REPORT_TARGET_MISMATCH: frozenset({409}),
    ErrorCode.MESSAGE_ALREADY_DELETED: frozenset({409}),
    ErrorCode.QUEST_NOT_DELETABLE: frozenset({409}),
    ErrorCode.QUEST_DEADLINE_PASSED: frozenset({409}),
    ErrorCode.ASSIGNMENT_START_TIMEOUT: frozenset({409}),
    ErrorCode.SELF_LIFT_FORBIDDEN: frozenset({403}),
    ErrorCode.LIFT_REASON_NOT_APPLICABLE: frozenset({422}),
    ErrorCode.RESOURCE_NOT_FOUND: frozenset({404}),
    ErrorCode.INTERNAL_ERROR: frozenset({500}),
    ErrorCode.QUEST_ALREADY_DELETED: frozenset({409}),
}

# Retired codes: retained for older clients, never emitted by current
# endpoints, and excluded from active reachability checks.
RETIRED_CODES: frozenset[ErrorCode] = frozenset({ErrorCode.QUEST_ALREADY_DELETED})

EMITTABLE_CODES: frozenset[ErrorCode] = frozenset(ErrorCode) - RETIRED_CODES

# Two error codes reach two HTTP statuses because the same business rule is
# reached from two distinct operations. The call site names the context.
CONTEXT_STATUSES: Mapping[tuple[ErrorCode, str], int] = {
    (ErrorCode.INSUFFICIENT_BALANCE, "quest_publish"): 402,
    (ErrorCode.INSUFFICIENT_BALANCE, "withdrawal"): 400,
    (ErrorCode.LOCATION_TRACKING_INACTIVE, "write"): 409,
    (ErrorCode.LOCATION_TRACKING_INACTIVE, "read"): 403,
}

# A code missing from the status table would be a code with no meaning on the
# wire; refuse to import rather than discover it at request time.
if set(ERROR_STATUSES) != set(ErrorCode):  # pragma: no cover - definition guard
    raise RuntimeError(
        "ERROR_STATUSES must define every ErrorCode: "
        f"{sorted(set(ErrorCode) - set(ERROR_STATUSES))}"
    )

# A context status must be one the code is documented with, or the escape hatch
# would let a raise site invent a status the contract never gave that code.
_UNDOCUMENTED_CONTEXT: list[tuple[ErrorCode, str, int]] = [
    (member, context, http_status)
    for (member, context), http_status in CONTEXT_STATUSES.items()
    if http_status not in ERROR_STATUSES[member]
]
if _UNDOCUMENTED_CONTEXT:  # pragma: no cover - definition guard
    raise RuntimeError(
        f"CONTEXT_STATUSES names statuses the catalogue does not document: {_UNDOCUMENTED_CONTEXT}"
    )


def statuses_for(code: str | ErrorCode, *, on: str | None = None) -> int:
    """Resolve the HTTP status a code is emitted with.

    A single-status code resolves without context. A multi-status code requires
    the call site to specify which operation path it is on, so a read path
    cannot silently answer with the write path's status.
    """
    member = ErrorCode(code)
    if on is not None:
        contextual = CONTEXT_STATUSES.get((member, on))
        if contextual is None:
            raise ValueError(f"{member} has no documented status for {on!r}")
        return contextual
    documented = ERROR_STATUSES[member]
    if len(documented) > 1:
        raise ValueError(
            f"{member} is documented with several statuses "
            f"({sorted(documented)}); the call site must choose one"
        )
    return next(iter(documented))
