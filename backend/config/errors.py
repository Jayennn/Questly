"""Domain errors, and the stable codes a client branches on.

A service refuses a request by raising `ServiceError`; a view translates it into
the API's error envelope. Keeping the status code on the exception is a
deliberate trade: it couples the service to HTTP, but it means a new endpoint
cannot accidentally answer 500 for a refusal the domain already understood.

## Why a code, when there is already a message

`message` is prose for a person. It changes when someone improves the wording,
and a client that branches on it breaks silently when they do. `code` is the
identifier: uppercase, stable across rewording, and the only thing a client is
allowed to make a decision from — including which language to show.

## What a code is, and is not

**It names a business condition, not a message.** Two raises that mean the same
thing share a code even when their sentences differ — "Verification request not
found" and "Submission not found" are one condition, `VERIFICATION_NOT_FOUND`,
because a caller can only do one thing about either. Two raises that merely
sound alike do not: "The minimum top-up is X" and "The minimum withdrawal is X"
are different operations with different limits.

**It is not a category.** There is no `NOT_FOUND` and no `INVALID_INPUT`. A
client that switches on a category has to re-derive the condition from the
message, which is the thing this field exists to avoid.

The one exception is a request the API cannot parse at all: API-STANDARD §3
sanctions a generic code there, because `details` already names the field that
failed, so a per-field code would only give a client a branch that renders the
same sentence. Those three codes are marked in the class body below.

**Every code here has a writer.** A code with no raise site is a value a client
would branch on and never receive — the same defect as an audit action with no
writer. `apps/audit/tests` enforces that rule for its own catalogue; this one is
enforced by `tests/test_error_contract.py`.

## Adding a code

**A new code requires a semantic review against the ones already here, before it
is written.** The failure this prevents is not a typo — the tests catch those. It
is a second name for a condition that already has one, which splits a client's
branch in two and leaves the older name unreachable for that case:

- Two codes for one condition: `QUEST_ALREADY_HAS_ADVENTURER` once covered every
  non-cancellable quest, including one that had expired and never had an
  adventurer. A client branching on it took a path that did not exist.
- One code for two conditions: `QUEST_INVALID` named both a malformed publish
  body (400, `details` populated) and a delete refused by state (409, no
  `details`). A client could not tell them apart, and had nothing to render for
  the second.

The review, in order:

1. **Name the condition in one sentence, without the message.** If the sentence
   needs an "and", it is two conditions and wants two codes.
2. **Read the catalogue for that sentence.** The enum is grouped by domain, so the
   neighbours are the candidates. A code that already means it wins.
3. **Check the refusals, not just the names.** Search the raise sites for the
   candidate (`grep -rn ErrorCode apps`): they say what it actually covers, and a
   name can be narrower than its uses — that is how the first defect above
   happened.
4. **Prefer changing the existing code over adding a sibling** when the two are
   the same condition to a client — the client is what the code is for.
5. **If the new code is right, the old one may be wrong.** A condition that was
   misnamed is a defect to fix in the same change, not a legacy name to keep
   beside the new one. `test_every_code_has_a_writer` fails if a code loses its
   only writer, which is the reminder.

A code that only renames a message is not a new code: `message` is prose, and the
client never branches on it.

Field-level detail travels in `details`, keyed by field name, mirroring the shape
a serializer produces. A refusal that names the field but not the condition is
the thing this module removes.
"""

from collections.abc import Mapping
from enum import StrEnum
from typing import Any


class ErrorCode(StrEnum):
    """Every condition a client can be told about.

    Grouped by the domain that raises it. The grouping is for reading; the value
    is what a client sees.
    """

    # Transport — the request never reached a business rule. Raised by the DRF
    # exception handler for a failure that happens before any view runs.
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    NOT_ACCEPTABLE = "NOT_ACCEPTABLE"
    UNSUPPORTED_MEDIA_TYPE = "UNSUPPORTED_MEDIA_TYPE"
    RATE_LIMITED = "RATE_LIMITED"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    # A 404 that is deliberately indistinguishable from an absent resource: the
    # route exists but is not a capability here, and saying so would let a client
    # discover a money-moving endpoint by probing it.
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"

    # Request shape — the caller sent something the API cannot parse, and no
    # business rule was reached. API-STANDARD §3 asks for the generic code here
    # and reserves specific ones for business rules, so there are exactly three:
    # a malformed body, a malformed query string, and a page past the end of a
    # listing.
    #
    # `PAGE_OUT_OF_RANGE` is separate because it is not malformed — the request
    # was well formed and names a page that does not exist, which a client fixes
    # by clamping rather than by correcting an input. An unknown `status`, an
    # unknown `sort`, an unparseable date and a page that is not a positive
    # integer are all the same condition to a client ("a query parameter is
    # wrong"), and the field is named in `details`, so they share one code. A
    # specific code per parameter would be a branch a client takes to render the
    # same sentence.
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INVALID_QUERY_PARAMETERS = "INVALID_QUERY_PARAMETERS"
    PAGE_OUT_OF_RANGE = "PAGE_OUT_OF_RANGE"

    # Cursors (contract §3.7, rules 4 and 5). Two codes because a client fixes
    # them differently: an invalid or expired cursor means "start the list
    # again", a filter mismatch means "this cursor belongs to another view".
    INVALID_CURSOR = "INVALID_CURSOR"
    CURSOR_FILTER_MISMATCH = "CURSOR_FILTER_MISMATCH"

    # Sessions and credentials.
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    REFRESH_TOKEN_REQUIRED = "REFRESH_TOKEN_REQUIRED"
    REFRESH_TOKEN_INVALID = "REFRESH_TOKEN_INVALID"
    REFRESH_TOKEN_REVOKED = "REFRESH_TOKEN_REVOKED"
    REFRESH_TOKEN_WRONG_USER = "REFRESH_TOKEN_WRONG_USER"

    # Email verification. Registration issues no session until the address is
    # proven with a six-digit code; login for an unverified account is refused
    # with EMAIL_NOT_VERIFIED and triggers a fresh code when the cooldown allows.
    EMAIL_NOT_VERIFIED = "EMAIL_NOT_VERIFIED"
    OTP_INVALID = "OTP_INVALID"
    OTP_EXPIRED = "OTP_EXPIRED"
    OTP_COOLDOWN = "OTP_COOLDOWN"

    # Accounts. A sanction is a separate axis from identity: an account can be
    # suspended and verified at once, and the two refusals mean different things.
    USER_NOT_FOUND = "USER_NOT_FOUND"
    ACCOUNT_SUSPENDED = "ACCOUNT_SUSPENDED"
    ACCOUNT_BANNED = "ACCOUNT_BANNED"
    ACCOUNT_DEACTIVATED = "ACCOUNT_DEACTIVATED"
    PROFILE_NOT_PUBLIC = "PROFILE_NOT_PUBLIC"
    # A duplicate phone number is refused at registration by the serializer's
    # uniqueness validator, which answers VALIDATION_ERROR with the field in
    # `details`. There is no phone-change endpoint to raise a dedicated code
    # from: the number is a contact identifier and is read-only after sign-up.
    USERNAME_TAKEN = "USERNAME_TAKEN"
    # Deactivation is refused while anything is still running: a quest in
    # flight, escrow held for one, or a payout the bank has not answered. The
    # account is not gone, so closing it would strand the other party.
    ACCOUNT_HAS_ACTIVE_QUESTS = "ACCOUNT_HAS_ACTIVE_QUESTS"
    ACCOUNT_HAS_PENDING_WITHDRAWAL = "ACCOUNT_HAS_PENDING_WITHDRAWAL"

    # Sanctions, as imposed by an Admin.
    SANCTION_INVALID = "SANCTION_INVALID"
    SELF_SANCTION_PROHIBITED = "SELF_SANCTION_PROHIBITED"
    ADMIN_SANCTION_PROHIBITED = "ADMIN_SANCTION_PROHIBITED"
    ACCOUNT_ALREADY_BANNED = "ACCOUNT_ALREADY_BANNED"
    ACCOUNT_NOT_SANCTIONED = "ACCOUNT_NOT_SANCTIONED"
    SANCTION_PERIOD_COMPLETED_INVALID = "SANCTION_PERIOD_COMPLETED_INVALID"
    SANCTION_SELF_LIFT_PROHIBITED = "SANCTION_SELF_LIFT_PROHIBITED"

    # Identity verification.
    IDENTITY_VERIFICATION_REQUIRED = "IDENTITY_VERIFICATION_REQUIRED"
    IDENTITY_NOT_ON_FILE = "IDENTITY_NOT_ON_FILE"
    ACCOUNT_ALREADY_VERIFIED = "ACCOUNT_ALREADY_VERIFIED"
    VERIFICATION_SUBMISSION_INVALID = "VERIFICATION_SUBMISSION_INVALID"
    VERIFICATION_ALREADY_PENDING = "VERIFICATION_ALREADY_PENDING"
    VERIFICATION_NOT_FOUND = "VERIFICATION_NOT_FOUND"
    VERIFICATION_ALREADY_DECIDED = "VERIFICATION_ALREADY_DECIDED"
    VERIFICATION_REJECTION_REASON_REQUIRED = "VERIFICATION_REJECTION_REASON_REQUIRED"
    VERIFICATION_CLAIMED_BY_OTHER = "VERIFICATION_CLAIMED_BY_OTHER"
    VERIFICATION_NOT_CLAIMED = "VERIFICATION_NOT_CLAIMED"

    # The identity document itself. Each refusal names what was wrong with the
    # bytes, because "invalid file" gives a user nothing to correct.
    DOCUMENT_TOO_LARGE = "DOCUMENT_TOO_LARGE"
    DOCUMENT_UNREADABLE = "DOCUMENT_UNREADABLE"
    DOCUMENT_FORMAT_UNSUPPORTED = "DOCUMENT_FORMAT_UNSUPPORTED"
    DOCUMENT_TOO_SMALL = "DOCUMENT_TOO_SMALL"
    DOCUMENT_UNPROCESSABLE = "DOCUMENT_UNPROCESSABLE"
    STORAGE_UNAVAILABLE = "STORAGE_UNAVAILABLE"

    # Quests.
    QUEST_NOT_FOUND = "QUEST_NOT_FOUND"
    QUEST_INVALID = "QUEST_INVALID"
    QUEST_NOT_ACCEPTING_APPLICATIONS = "QUEST_NOT_ACCEPTING_APPLICATIONS"
    QUEST_EXPIRED = "QUEST_EXPIRED"
    QUEST_LEVEL_REQUIREMENT_NOT_MET = "QUEST_LEVEL_REQUIREMENT_NOT_MET"
    QUEST_NOT_AWAITING_START = "QUEST_NOT_AWAITING_START"
    QUEST_NOT_IN_PROGRESS = "QUEST_NOT_IN_PROGRESS"
    QUEST_NOT_AWAITING_CONFIRMATION = "QUEST_NOT_AWAITING_CONFIRMATION"
    QUEST_NOT_AWAITING_DECISION = "QUEST_NOT_AWAITING_DECISION"
    QUEST_NO_ASSIGNED_ADVENTURER = "QUEST_NO_ASSIGNED_ADVENTURER"
    QUEST_NOT_CANCELLABLE = "QUEST_NOT_CANCELLABLE"
    QUEST_NOT_DELETABLE = "QUEST_NOT_DELETABLE"
    QUEST_DEADLINE_PASSED = "QUEST_DEADLINE_PASSED"
    START_WINDOW_CLOSED = "START_WINDOW_CLOSED"
    CANNOT_APPLY_TO_OWN_QUEST = "CANNOT_APPLY_TO_OWN_QUEST"
    APPLICANT_LIST_FORBIDDEN = "APPLICANT_LIST_FORBIDDEN"

    # Applications, which is the Adventurer's side of a quest.
    APPLICATION_NOT_FOUND = "APPLICATION_NOT_FOUND"
    APPLICATION_INVALID = "APPLICATION_INVALID"
    APPLICATION_ALREADY_EXISTS = "APPLICATION_ALREADY_EXISTS"
    REAPPLY_AFTER_WITHDRAW_PROHIBITED = "REAPPLY_AFTER_WITHDRAW_PROHIBITED"
    REAPPLY_LIMIT_REACHED = "REAPPLY_LIMIT_REACHED"
    APPLICATION_NOT_DECIDABLE = "APPLICATION_NOT_DECIDABLE"
    APPLICATION_NOT_CANCELLABLE = "APPLICATION_NOT_CANCELLABLE"
    QUEST_REASSIGN_NOT_ALLOWED = "QUEST_REASSIGN_NOT_ALLOWED"
    QUEST_REASSIGN_LIMIT_REACHED = "QUEST_REASSIGN_LIMIT_REACHED"
    QUEST_REASSIGN_GRACE_EXPIRED = "QUEST_REASSIGN_GRACE_EXPIRED"
    ACTIVE_QUEST_LIMIT_REACHED = "ACTIVE_QUEST_LIMIT_REACHED"
    REVISION_LIMIT_REACHED = "REVISION_LIMIT_REACHED"
    IDENTITY_NUMBER_ALREADY_USED = "IDENTITY_NUMBER_ALREADY_USED"
    BANK_ACCOUNT_IN_USE = "BANK_ACCOUNT_IN_USE"
    BANK_ACCOUNT_HAS_PENDING_WITHDRAWAL = "BANK_ACCOUNT_HAS_PENDING_WITHDRAWAL"
    ASSIGNEE_NOT_SUSPENDED = "ASSIGNEE_NOT_SUSPENDED"
    EVIDENCE_ALREADY_SUBMITTED = "EVIDENCE_ALREADY_SUBMITTED"
    APPLICANT_ACCOUNT_INACTIVE = "APPLICANT_ACCOUNT_INACTIVE"
    APPLICANT_NOT_VERIFIED = "APPLICANT_NOT_VERIFIED"

    # Quest evidence (E-34/E-35). The *file* refusals reuse the DOCUMENT_* codes
    # above: "too large", "unreadable", "unsupported" are the same conditions
    # whether the bytes are a KTP or a proof photo, and a second name for each
    # would split a client's branch in two. Only the sentences differ.
    EVIDENCE_INVALID = "EVIDENCE_INVALID"
    EVIDENCE_NOT_FOUND = "EVIDENCE_NOT_FOUND"
    EVIDENCE_FORBIDDEN = "EVIDENCE_FORBIDDEN"
    EVIDENCE_LIMIT_REACHED = "EVIDENCE_LIMIT_REACHED"
    EVIDENCE_REQUIRED = "EVIDENCE_REQUIRED"

    # Ratings.
    RATING_INVALID = "RATING_INVALID"
    RATING_WINDOW_CLOSED = "RATING_WINDOW_CLOSED"
    RATING_ALREADY_EXISTS = "RATING_ALREADY_EXISTS"
    QUEST_NOT_RATEABLE = "QUEST_NOT_RATEABLE"
    QUEST_NOT_TIPPABLE = "QUEST_NOT_TIPPABLE"
    TIP_ALREADY_SENT = "TIP_ALREADY_SENT"
    IDEMPOTENCY_KEY_REUSED = "IDEMPOTENCY_KEY_REUSED"

    CHAT_NOT_AVAILABLE = "CHAT_NOT_AVAILABLE"
    POLL_CURSOR_TOO_OLD = "POLL_CURSOR_TOO_OLD"
    MESSAGE_ALREADY_DELETED = "MESSAGE_ALREADY_DELETED"
    CONTENT_PROHIBITED = "CONTENT_PROHIBITED"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    UNSUPPORTED_FILE_TYPE = "UNSUPPORTED_FILE_TYPE"
    DEPENDENCY_UNAVAILABLE = "DEPENDENCY_UNAVAILABLE"
    FORBIDDEN_RESOURCE = "FORBIDDEN_RESOURCE"

    # Reports and moderation.
    REPORT_INVALID = "REPORT_INVALID"
    REPORT_NOT_FOUND = "REPORT_NOT_FOUND"
    REPORT_TARGET_NOT_FOUND = "REPORT_TARGET_NOT_FOUND"
    REPORT_ALREADY_OPEN = "REPORT_ALREADY_OPEN"
    REPORT_ALREADY_HANDLED = "REPORT_ALREADY_HANDLED"
    REPORT_FORWARD_TARGET_MISMATCH = "REPORT_FORWARD_TARGET_MISMATCH"
    REPORT_TARGET_MISMATCH = "REPORT_TARGET_MISMATCH"
    SELF_REPORT_PROHIBITED = "SELF_REPORT_PROHIBITED"

    # Money in.
    AMOUNT_INVALID = "AMOUNT_INVALID"
    AMOUNT_NOT_WHOLE = "AMOUNT_NOT_WHOLE"
    AMOUNT_MUST_BE_POSITIVE = "AMOUNT_MUST_BE_POSITIVE"
    TOP_UP_NOT_FOUND = "TOP_UP_NOT_FOUND"
    TOP_UP_NOT_PAYABLE = "TOP_UP_NOT_PAYABLE"
    TOP_UP_BELOW_MINIMUM = "TOP_UP_BELOW_MINIMUM"
    TOP_UP_ABOVE_MAXIMUM = "TOP_UP_ABOVE_MAXIMUM"

    # Money out.
    WITHDRAWAL_NOT_FOUND = "WITHDRAWAL_NOT_FOUND"
    WITHDRAWAL_NOT_IN_FLIGHT = "WITHDRAWAL_NOT_IN_FLIGHT"
    WITHDRAWAL_BELOW_MINIMUM = "WITHDRAWAL_BELOW_MINIMUM"
    WITHDRAWAL_ABOVE_MAXIMUM = "WITHDRAWAL_ABOVE_MAXIMUM"
    # E-66: an Admin resolved a payout. Two conditions, two codes, because they
    # need different answers: one means "the request was incomplete", the other
    # "the money has already moved and cannot be moved again".
    WITHDRAWAL_ALREADY_RESOLVED = "WITHDRAWAL_ALREADY_RESOLVED"
    WITHDRAWAL_RECONCILIATION_INVALID = "WITHDRAWAL_RECONCILIATION_INVALID"
    INSUFFICIENT_BALANCE = "INSUFFICIENT_BALANCE"
    BANK_UNSUPPORTED = "BANK_UNSUPPORTED"
    BANK_ACCOUNT_REQUIRED = "BANK_ACCOUNT_REQUIRED"
    BANK_ACCOUNT_NOT_FOUND = "BANK_ACCOUNT_NOT_FOUND"
    BANK_ACCOUNT_NUMBER_INVALID = "BANK_ACCOUNT_NUMBER_INVALID"
    BANK_ACCOUNT_HOLDER_INVALID = "BANK_ACCOUNT_HOLDER_INVALID"
    BANK_ACCOUNT_HOLDER_MISMATCH = "BANK_ACCOUNT_HOLDER_MISMATCH"
    BANK_ACCOUNT_ALREADY_SAVED = "BANK_ACCOUNT_ALREADY_SAVED"
    PAYOUT_REQUEST_FAILED = "PAYOUT_REQUEST_FAILED"

    # Escrow.
    ESCROW_NOT_FOUND = "ESCROW_NOT_FOUND"
    ESCROW_ALREADY_SETTLED = "ESCROW_ALREADY_SETTLED"

    # The gateway, and its callbacks. A client cannot fix any of these, which is
    # why they are separated from the request refusals above.
    PAYMENT_GATEWAY_NOT_CONFIGURED = "PAYMENT_GATEWAY_NOT_CONFIGURED"
    PAYMENT_GATEWAY_REJECTED = "PAYMENT_GATEWAY_REJECTED"
    PAYMENT_GATEWAY_UNREACHABLE = "PAYMENT_GATEWAY_UNREACHABLE"
    PAYMENT_GATEWAY_INVALID_RESPONSE = "PAYMENT_GATEWAY_INVALID_RESPONSE"
    WEBHOOK_PAYLOAD_INVALID = "WEBHOOK_PAYLOAD_INVALID"
    WEBHOOK_TOKEN_INVALID = "WEBHOOK_TOKEN_INVALID"
    SIMULATION_DISABLED = "SIMULATION_DISABLED"

    # A guard that should be unreachable. 500, and deliberately vague to the
    # client: the specific invariant is a fact about the implementation, and the
    # standard forbids exposing it.
    LEDGER_INVARIANT_VIOLATED = "LEDGER_INVARIANT_VIOLATED"


class ServiceError(Exception):
    """A refusal that is safe to return to a client.

    `message` is user-facing English (API-STANDARD §2: `message` is written in
    English; a client localises from `code`, never from this). `details` carries
    per-field detail for a validation failure, mirroring the shape of a
    serializer's errors.

    `code` is required. A refusal without one is a condition a client cannot
    branch on, and the alternative — defaulting it — would let a new endpoint
    ship a refusal that only a human reading English can act on.

    `provider_status` and `provider_error_code` are the *upstream* provider's
    HTTP status and machine-readable error code, when the refusal came from one.
    They are deliberately separate from `status_code` and `code`: ours describe
    what we answer the client, theirs describe what the provider said to us, and
    only the caller that knows the provider can decide what a given upstream
    status means for its own state. A caller that ignores them gets today's
    behaviour; a caller that reads them can tell "definitely refused" from "may
    have been accepted and we never heard back".
    """

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        details: Mapping[str, Any] | None = None,
        *,
        code: ErrorCode,
        provider_status: int | None = None,
        provider_error_code: str = "",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details
        self.code = code
        self.provider_status = provider_status
        self.provider_error_code = provider_error_code
