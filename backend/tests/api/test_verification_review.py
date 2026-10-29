"""Tests for identity verification review over HTTP.

Covers the account owner's status read, the Admin review queue, the review
claim that authorises a reviewer, and the two decisions. The submission itself
arrives from a document upload that is not implemented yet, so these tests
create submission rows directly; every rule under test is a review rule, not an
upload rule.

Two invariants dominate the suite:

* a decision never writes `account_status`, so an approval cannot become an
  undocumented un-ban;
* a document is reachable only through a claim, so a queue listing can never be
  scraped for identity images.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.test import Client
from django.utils import timezone

from apps.accounts.models import (
    AccountStatus,
    ReviewClaim,
    Session,
    User,
    UserVerification,
    VerificationReviewStatus,
    VerificationStatus,
)
from apps.accounts.services import issue_tokens
from apps.audit.models import AuditAction, AuditLog
from tests.factories import make_admin, make_user

STATUS_URL = "/api/users/me/verification"
QUEUE_URL = "/api/admin/verifications"


def _claim_url(verification_id: Any) -> str:
    """Return the claim address for one submission."""
    return f"/api/admin/verifications/{verification_id}/claim"


def _approve_url(verification_id: Any) -> str:
    """Return the approval address for one submission."""
    return f"/api/admin/verifications/{verification_id}/approve"


def _reject_url(verification_id: Any) -> str:
    """Return the rejection address for one submission."""
    return f"/api/admin/verifications/{verification_id}/reject"


def _auth_headers(user: User) -> dict[str, str]:
    """Return bearer authorization headers for `user`."""
    session = Session.objects.create(user=user)
    tokens = issue_tokens(user, session)
    return {"Authorization": f"Bearer {tokens.access_token}"}


#: The schema requires a reason on a rejected row and forbids one otherwise, so
#: the helper supplies a default rather than letting a test trip the constraint.
DEFAULT_REASON = "Rejected because the document could not be read clearly."


def _submission(
    user: User,
    *,
    status: str = VerificationReviewStatus.PENDING,
    submitted_at: Any = None,
    rejection_reason: str | None = None,
) -> UserVerification:
    """Create one KTP submission row for `user`."""
    if status == VerificationReviewStatus.REJECTED and rejection_reason is None:
        rejection_reason = DEFAULT_REASON
    return UserVerification.objects.create(
        user=user,
        object_key=f"ktp/{uuid.uuid4()}.jpg",
        status=status,
        rejection_reason=rejection_reason,
        submitted_at=submitted_at or timezone.now(),
        reviewed_at=timezone.now() if status != VerificationReviewStatus.PENDING else None,
    )


def _expired_claim(verification: UserVerification, admin: User) -> ReviewClaim:
    """Record a claim that has already lapsed, so the work is unclaimed again."""
    now = timezone.now()
    return ReviewClaim.objects.create(
        verification=verification,
        admin=admin,
        claimed_at=now - timedelta(minutes=45),
        expires_at=now - timedelta(minutes=15),
    )


def _pending_user(email: str | None = None) -> tuple[User, UserVerification]:
    """Create an account awaiting review and its submission."""
    user = make_user(
        email or f"pending-{uuid.uuid4().hex[:8]}@example.com",
        verification_status=VerificationStatus.PENDING_REVIEW,
    )
    return user, _submission(user)


# --- E-06: read my verification status -------------------------------------


@pytest.mark.django_db
def test_an_account_that_never_submitted_reads_an_empty_state(client: Client) -> None:
    """`latest` is null rather than absent, so a client can render one shape."""
    user = make_user(f"never-{uuid.uuid4().hex[:8]}@example.com")

    response = client.get(STATUS_URL, headers=_auth_headers(user))

    assert response.status_code == 200
    body = response.json()
    assert body["verification_status"] == "unverified"
    assert body["account_status"] == "active"
    assert body["latest"] is None
    assert body["history"] == []
    assert body["can_resubmit"] is True


@pytest.mark.django_db
def test_the_retention_policy_object_is_reported_whole(client: Client) -> None:
    """The policy is locked, and the response is where a client learns that."""
    user = make_user(f"policy-{uuid.uuid4().hex[:8]}@example.com")

    retention = client.get(STATUS_URL, headers=_auth_headers(user)).json()["retention"]

    assert retention["decision_status"] == "locked"
    assert retention["policy"] == "retain_after_decision"
    assert retention["presigned_url_ttl_seconds"] == 600
    assert retention["pending_max_age_hours"] == 168
    assert retention["orphan_upload_max_age_hours"] == 24
    assert retention["metadata_retained"] == [
        "document_type",
        "status",
        "submitted_at",
        "reviewed_at",
        "reviewed_by",
        "rejection_reason",
    ]


@pytest.mark.django_db
def test_a_rejected_submission_explains_itself_and_allows_a_retry(
    client: Client,
) -> None:
    """The reason is shown verbatim, and rejection is not a dead end."""
    user = make_user(f"rejected-{uuid.uuid4().hex[:8]}@example.com")
    _submission(
        user,
        status=VerificationReviewStatus.REJECTED,
        rejection_reason="The photograph is blurred and the identity number is unreadable.",
    )
    user.verification_status = VerificationStatus.REJECTED
    user.save(update_fields=["verification_status"])

    body = client.get(STATUS_URL, headers=_auth_headers(user)).json()

    assert body["verification_status"] == "rejected"
    assert body["can_resubmit"] is True
    assert body["latest"]["status"] == "rejected"
    assert body["latest"]["rejection_reason"].startswith("The photograph is blurred")
    assert body["latest"]["document_state"] == "retained"


@pytest.mark.django_db
def test_history_is_newest_first_and_bounded(client: Client) -> None:
    """A long submission history must not grow the response without limit."""
    user = make_user(f"history-{uuid.uuid4().hex[:8]}@example.com")
    now = timezone.now()
    for index in range(12):
        _submission(
            user,
            status=VerificationReviewStatus.REJECTED,
            rejection_reason="Rejected for the purposes of the history bound.",
            submitted_at=now - timedelta(days=index),
        )

    history = client.get(STATUS_URL, headers=_auth_headers(user)).json()["history"]

    assert len(history) == 10
    submitted = [entry["submitted_at"] for entry in history]
    assert submitted == sorted(submitted, reverse=True)


@pytest.mark.django_db
def test_the_storage_key_is_never_returned_to_the_owner(client: Client) -> None:
    """The object key is an internal address; leaking it invites enumeration."""
    user, verification = _pending_user()

    body = client.get(STATUS_URL, headers=_auth_headers(user)).json()

    assert verification.object_key not in str(body)
    assert "object_key" not in str(body)


@pytest.mark.django_db
def test_a_suspended_account_may_still_read_its_own_status(client: Client) -> None:
    """Reading one's own verification state is not a transaction."""
    user = make_user(
        f"suspended-{uuid.uuid4().hex[:8]}@example.com",
        account_status=AccountStatus.SUSPENDED,
    )
    _submission(user)

    response = client.get(STATUS_URL, headers=_auth_headers(user))

    assert response.status_code == 200
    assert response.json()["account_status"] == "suspended"


@pytest.mark.django_db
def test_an_admin_token_cannot_read_a_user_verification_status(client: Client) -> None:
    """An Admin reads submissions through the review queue, not as a user."""
    admin = make_admin(f"admin-{uuid.uuid4().hex[:8]}@example.com")

    response = client.get(STATUS_URL, headers=_auth_headers(admin))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN_ROLE"


# --- E-07: the Admin review queue ------------------------------------------


@pytest.mark.django_db
def test_the_queue_refuses_a_non_admin(client: Client) -> None:
    """The queue exposes identity submissions, so the role gate is absolute."""
    user = make_user(f"nosy-{uuid.uuid4().hex[:8]}@example.com")

    response = client.get(QUEUE_URL, headers=_auth_headers(user))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN_ROLE"


@pytest.mark.django_db
def test_the_queue_is_oldest_first_so_it_is_worked_in_order(client: Client) -> None:
    """A reviewer works the oldest submission first, not the newest."""
    admin = make_admin(f"queue-{uuid.uuid4().hex[:8]}@example.com")
    now = timezone.now()
    newer_user = make_user(f"newer-{uuid.uuid4().hex[:8]}@example.com")
    older_user = make_user(f"older-{uuid.uuid4().hex[:8]}@example.com")
    _submission(newer_user, submitted_at=now)
    older = _submission(older_user, submitted_at=now - timedelta(hours=5))

    body = client.get(QUEUE_URL, headers=_auth_headers(admin)).json()

    assert body["count"] == 2
    assert body["results"][0]["id"] == str(older.id)
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert body["total_pages"] == 1


@pytest.mark.django_db
def test_a_queue_row_describes_the_account_without_the_document(client: Client) -> None:
    """The listing carries who is waiting, never what they uploaded."""
    admin = make_admin(f"row-{uuid.uuid4().hex[:8]}@example.com")
    user = make_user(
        f"subject-{uuid.uuid4().hex[:8]}@example.com",
        full_name="Rani Puspita",
        verification_status=VerificationStatus.PENDING_REVIEW,
    )
    now = timezone.now()
    earlier = _submission(
        user, status=VerificationReviewStatus.REJECTED, submitted_at=now - timedelta(days=2)
    )
    queued = _submission(user, submitted_at=now)

    row = client.get(QUEUE_URL, headers=_auth_headers(admin)).json()["results"][0]

    assert row["id"] == str(queued.id)
    assert earlier.id != queued.id
    assert row["status"] == "pending"
    assert row["document_state"] == "retained"
    assert row["claimed_by"] is None
    assert row["user"]["full_name"] == "Rani Puspita"
    assert row["user"]["email"] == user.email
    assert row["user"]["previous_submissions"] == 1
    assert "object_key" not in str(row)
    assert queued.object_key not in str(row)


@pytest.mark.django_db
def test_previous_submissions_counts_only_the_earlier_attempts(client: Client) -> None:
    """A later attempt is not history.

    The field says "previous", so a submission that arrived after the queued one
    must not be counted into it. Counting every other submission instead would
    report a first attempt as a repeat, which is exactly the fact a reviewer uses
    to decide how carefully to look.
    """
    admin = make_admin(f"earlier-{uuid.uuid4().hex[:8]}@example.com")
    user = make_user(
        f"counted-{uuid.uuid4().hex[:8]}@example.com",
        verification_status=VerificationStatus.PENDING_REVIEW,
    )
    now = timezone.now()
    _submission(
        user, status=VerificationReviewStatus.REJECTED, submitted_at=now - timedelta(days=3)
    )
    queued = _submission(user, submitted_at=now)
    _submission(
        user, status=VerificationReviewStatus.REJECTED, submitted_at=now + timedelta(days=1)
    )

    row = client.get(QUEUE_URL, headers=_auth_headers(admin)).json()["results"][0]

    assert row["id"] == str(queued.id)
    assert row["user"]["previous_submissions"] == 1


@pytest.mark.django_db
def test_the_queue_filters_by_decision_status(client: Client) -> None:
    """A reviewer looking at decided work must not also see the pending queue."""
    admin = make_admin(f"filter-{uuid.uuid4().hex[:8]}@example.com")
    user = make_user(f"mixed-{uuid.uuid4().hex[:8]}@example.com")
    _submission(user)
    decided = _submission(user, status=VerificationReviewStatus.APPROVED)

    body = client.get(QUEUE_URL + "?status=approved", headers=_auth_headers(admin)).json()

    assert body["count"] == 1
    assert body["results"][0]["id"] == str(decided.id)


@pytest.mark.django_db
def test_the_queue_can_be_restricted_to_my_own_claims(client: Client) -> None:
    """`claimed` separates my work from the shared queue."""
    admin = make_admin(f"mine-{uuid.uuid4().hex[:8]}@example.com")
    other = make_admin(f"theirs-{uuid.uuid4().hex[:8]}@example.com")
    _, mine = _pending_user()
    _, theirs = _pending_user()
    ReviewClaim.objects.create(
        verification=mine, admin=admin, expires_at=timezone.now() + timedelta(minutes=30)
    )
    ReviewClaim.objects.create(
        verification=theirs, admin=other, expires_at=timezone.now() + timedelta(minutes=30)
    )

    claimed = client.get(QUEUE_URL + "?claimed=true", headers=_auth_headers(admin)).json()
    unclaimed = client.get(QUEUE_URL + "?claimed=false", headers=_auth_headers(admin)).json()

    assert [row["id"] for row in claimed["results"]] == [str(mine.id)]
    assert [row["id"] for row in unclaimed["results"]] == [str(theirs.id)]


@pytest.mark.django_db
def test_an_expired_claim_returns_the_submission_to_the_shared_queue(
    client: Client,
) -> None:
    """A claim that lapsed is not a claim, so the work is available again."""
    admin = make_admin(f"expired-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()
    _expired_claim(verification, admin)

    unclaimed = client.get(QUEUE_URL + "?claimed=false", headers=_auth_headers(admin)).json()

    assert [row["id"] for row in unclaimed["results"]] == [str(verification.id)]


@pytest.mark.django_db
def test_the_queue_accepts_a_submission_window(client: Client) -> None:
    """Age bounds let a reviewer catch up on a backlog without paging it all."""
    admin = make_admin(f"window-{uuid.uuid4().hex[:8]}@example.com")
    now = timezone.now()
    user = make_user(f"windowed-{uuid.uuid4().hex[:8]}@example.com")
    recent = _submission(user, submitted_at=now)
    _submission(
        user, status=VerificationReviewStatus.REJECTED, submitted_at=now - timedelta(days=9)
    )

    body = client.get(
        QUEUE_URL,
        data={"submitted_from": (now - timedelta(days=1)).isoformat()},
        headers=_auth_headers(admin),
    ).json()

    assert [row["id"] for row in body["results"]] == [str(recent.id)]


@pytest.mark.django_db
def test_an_unreadable_window_bound_is_a_validation_error(client: Client) -> None:
    """A malformed date is refused rather than silently ignored."""
    admin = make_admin(f"badwindow-{uuid.uuid4().hex[:8]}@example.com")

    response = client.get(QUEUE_URL + "?submitted_from=yesterday", headers=_auth_headers(admin))

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


# --- E-63: claiming a submission for review --------------------------------


@pytest.mark.django_db
def test_a_claim_authorises_one_reviewer_for_a_bounded_time(client: Client) -> None:
    """The claim is the only route to the document, and it expires."""
    admin = make_admin(f"claimer-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()

    response = client.post(_claim_url(verification.id), headers=_auth_headers(admin))

    assert response.status_code == 200
    claim = response.json()["claim"]
    assert claim["verification_id"] == str(verification.id)
    assert claim["admin_id"] == str(admin.id)
    expires = datetime.fromisoformat(claim["expires_at"])
    assert timedelta(minutes=29) < expires - timezone.now() <= timedelta(minutes=30)
    assert response.json()["submission"]["status"] == "pending"
    assert AuditLog.objects.filter(
        action=AuditAction.VERIFICATION_REVIEW_CLAIMED, object_id=verification.id
    ).exists()


@pytest.mark.django_db
def test_a_second_reviewer_is_refused_without_learning_who_holds_it(
    client: Client,
) -> None:
    """Disclosing the claimant would turn a queue into a staff activity feed."""
    holder = make_admin(f"holder-{uuid.uuid4().hex[:8]}@example.com")
    rival = make_admin(f"rival-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()
    client.post(_claim_url(verification.id), headers=_auth_headers(holder))

    response = client.post(_claim_url(verification.id), headers=_auth_headers(rival))

    assert response.status_code == 409
    body = response.json()
    assert body["error"]["code"] == "REVIEW_ALREADY_CLAIMED"
    assert str(holder.id) not in str(body)
    assert holder.email not in str(body)


@pytest.mark.django_db
def test_the_same_reviewer_may_renew_a_claim(client: Client) -> None:
    """Renewing is a normal action, not a conflict with oneself."""
    admin = make_admin(f"renew-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()
    client.post(_claim_url(verification.id), headers=_auth_headers(admin))
    first_expiry = ReviewClaim.objects.get(verification=verification).expires_at

    response = client.post(_claim_url(verification.id), headers=_auth_headers(admin))

    assert response.status_code == 200
    assert ReviewClaim.objects.filter(verification=verification).count() == 1
    assert ReviewClaim.objects.get(verification=verification).expires_at > first_expiry


@pytest.mark.django_db
def test_a_decided_submission_cannot_be_claimed(client: Client) -> None:
    """There is nothing left to review once a decision is recorded."""
    admin = make_admin(f"late-{uuid.uuid4().hex[:8]}@example.com")
    user = make_user(f"decided-{uuid.uuid4().hex[:8]}@example.com")
    verification = _submission(user, status=VerificationReviewStatus.APPROVED)

    response = client.post(_claim_url(verification.id), headers=_auth_headers(admin))

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVALID_STATE"


@pytest.mark.django_db
def test_claiming_an_unknown_submission_is_not_found(client: Client) -> None:
    """A missing submission and a malformed identifier answer the same way."""
    admin = make_admin(f"ghost-{uuid.uuid4().hex[:8]}@example.com")

    missing = client.post(_claim_url(uuid.uuid4()), headers=_auth_headers(admin))

    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


@pytest.mark.django_db
def test_claiming_requires_the_admin_role(client: Client) -> None:
    """A user cannot claim a review of their own or anyone else's identity."""
    user, verification = _pending_user()

    response = client.post(_claim_url(verification.id), headers=_auth_headers(user))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN_ROLE"


@pytest.mark.django_db
def test_the_database_refuses_two_claims_on_one_submission() -> None:
    """The constraint is in the schema, so a race cannot create two reviewers."""
    _, verification = _pending_user()
    first = make_admin(f"first-{uuid.uuid4().hex[:8]}@example.com")
    second = make_admin(f"second-{uuid.uuid4().hex[:8]}@example.com")
    ReviewClaim.objects.create(
        verification=verification, admin=first, expires_at=timezone.now() + timedelta(minutes=30)
    )

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            ReviewClaim.objects.create(
                verification=verification,
                admin=second,
                expires_at=timezone.now() + timedelta(minutes=30),
            )


# --- E-09: approving --------------------------------------------------------


@pytest.mark.django_db
def test_an_approval_verifies_the_identity_and_touches_nothing_else(
    client: Client,
) -> None:
    """Approval writes `verification_status` only, and releases the claim."""
    admin = make_admin(f"approver-{uuid.uuid4().hex[:8]}@example.com")
    user, verification = _pending_user()
    client.post(_claim_url(verification.id), headers=_auth_headers(admin))

    response = client.post(_approve_url(verification.id), headers=_auth_headers(admin))

    assert response.status_code == 200
    body = response.json()
    assert body["verification"]["status"] == "approved"
    assert body["verification"]["reviewed_by"] == str(admin.id)
    assert body["verification"]["document_state"] == "retained"
    assert body["user"]["verification_status"] == "verified"
    assert body["user"]["account_status"] == "active"
    assert body["sanction_unchanged"] is True
    user.refresh_from_db()
    verification.refresh_from_db()
    assert user.verification_status == VerificationStatus.VERIFIED
    assert verification.status == VerificationReviewStatus.APPROVED
    assert verification.reviewed_at is not None
    # The document survives the decision under the locked retention policy.
    assert verification.object_key
    assert ReviewClaim.objects.filter(verification=verification).count() == 0


@pytest.mark.django_db
def test_an_approval_records_the_state_it_changed(client: Client) -> None:
    """The audit row is what makes a later dispute answerable."""
    admin = make_admin(f"auditor-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()
    client.post(_claim_url(verification.id), headers=_auth_headers(admin))

    client.post(_approve_url(verification.id), headers=_auth_headers(admin))

    entry = AuditLog.objects.get(
        action=AuditAction.VERIFICATION_APPROVED, object_id=verification.id
    )
    assert entry.metadata["verification_status_before"] == "pending_review"
    assert entry.metadata["verification_status_after"] == "verified"
    assert entry.metadata["account_status"] == "active"
    assert str(entry.actor_id) == str(admin.id)


@pytest.mark.django_db
def test_an_approval_never_lifts_a_suspension(client: Client) -> None:
    """Identity and sanction are separate facts; one cannot write the other."""
    admin = make_admin(f"sanction-{uuid.uuid4().hex[:8]}@example.com")
    user = make_user(
        f"suspended-{uuid.uuid4().hex[:8]}@example.com",
        account_status=AccountStatus.SUSPENDED,
        verification_status=VerificationStatus.PENDING_REVIEW,
    )
    verification = _submission(user)
    client.post(_claim_url(verification.id), headers=_auth_headers(admin))

    body = client.post(_approve_url(verification.id), headers=_auth_headers(admin)).json()

    user.refresh_from_db()
    assert user.verification_status == VerificationStatus.VERIFIED
    assert user.account_status == AccountStatus.SUSPENDED
    assert body["user"]["account_status"] == "suspended"
    assert body["sanction_unchanged"] is True


@pytest.mark.django_db
def test_a_decision_without_a_claim_is_refused(client: Client) -> None:
    """Reviewing without claiming would let two Admins judge one document."""
    admin = make_admin(f"unclaimed-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()

    response = client.post(_approve_url(verification.id), headers=_auth_headers(admin))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "REVIEW_NOT_CLAIMED"
    verification.refresh_from_db()
    assert verification.status == VerificationReviewStatus.PENDING


@pytest.mark.django_db
def test_a_decision_against_another_reviewers_claim_is_refused(client: Client) -> None:
    """Holding a claim is what authorises the decision, not the role alone."""
    holder = make_admin(f"holder2-{uuid.uuid4().hex[:8]}@example.com")
    rival = make_admin(f"rival2-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()
    client.post(_claim_url(verification.id), headers=_auth_headers(holder))

    response = client.post(_approve_url(verification.id), headers=_auth_headers(rival))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "REVIEW_NOT_CLAIMED"


@pytest.mark.django_db
def test_a_decision_against_an_expired_claim_is_refused(client: Client) -> None:
    """An expired claim is not authority, even for the Admin who held it."""
    admin = make_admin(f"stale-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()
    _expired_claim(verification, admin)

    response = client.post(_approve_url(verification.id), headers=_auth_headers(admin))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "REVIEW_NOT_CLAIMED"


@pytest.mark.django_db
def test_a_second_approval_is_a_conflict_not_a_replay(client: Client) -> None:
    """A decided submission has no remaining transition to perform."""
    admin = make_admin(f"twice-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()
    client.post(_claim_url(verification.id), headers=_auth_headers(admin))
    client.post(_approve_url(verification.id), headers=_auth_headers(admin))

    response = client.post(_approve_url(verification.id), headers=_auth_headers(admin))

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVALID_STATE"


@pytest.mark.django_db
def test_a_user_cannot_approve_a_submission(client: Client) -> None:
    """Self-verification would make the identity check meaningless."""
    user, verification = _pending_user()

    response = client.post(_approve_url(verification.id), headers=_auth_headers(user))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN_ROLE"


@pytest.mark.django_db
def test_approval_opens_the_money_path_end_to_end(client: Client) -> None:
    """The point of the review: a verified account can request a top-up.

    Before the decision the same request is refused by the verification gate, so
    this proves the gate reads the state the review wrote.
    """
    admin = make_admin(f"money-{uuid.uuid4().hex[:8]}@example.com")
    user, verification = _pending_user()
    headers = _auth_headers(user)
    top_up_body = '{"amount": 50000, "payment_method": "qris"}'

    refused = client.post(
        "/api/wallet/topup",
        data=top_up_body,
        content_type="application/json",
        headers=headers | {"Idempotency-Key": f"topup-{uuid.uuid4()}"},
    )
    client.post(_claim_url(verification.id), headers=_auth_headers(admin))
    client.post(_approve_url(verification.id), headers=_auth_headers(admin))
    allowed = client.post(
        "/api/wallet/topup",
        data=top_up_body,
        content_type="application/json",
        headers=headers | {"Idempotency-Key": f"topup-{uuid.uuid4()}"},
    )

    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "ACCOUNT_NOT_VERIFIED"
    assert allowed.status_code == 201
    assert allowed.json()["payment"]["status"] == "pending"


# --- E-10: rejecting --------------------------------------------------------


@pytest.mark.django_db
def test_a_rejection_records_the_reason_and_allows_a_retry(client: Client) -> None:
    """The reason is shown to the account verbatim, so it must be stored as sent."""
    admin = make_admin(f"rejecter-{uuid.uuid4().hex[:8]}@example.com")
    user, verification = _pending_user()
    client.post(_claim_url(verification.id), headers=_auth_headers(admin))
    reason = "The photograph is blurred and the identity number is unreadable."

    response = client.post(
        _reject_url(verification.id),
        data='{"rejection_reason": "' + reason + '"}',
        content_type="application/json",
        headers=_auth_headers(admin),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["verification"]["status"] == "rejected"
    assert body["verification"]["rejection_reason"] == reason
    assert body["user"]["verification_status"] == "rejected"
    assert body["user"]["can_resubmit"] is True
    assert body["sanction_unchanged"] is True
    user.refresh_from_db()
    assert user.verification_status == VerificationStatus.REJECTED
    assert ReviewClaim.objects.filter(verification=verification).count() == 0
    assert AuditLog.objects.filter(
        action=AuditAction.VERIFICATION_REJECTED, object_id=verification.id
    ).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("reason", ["short", "", "123456789"])
def test_a_reason_that_is_too_short_is_refused(client: Client, reason: str) -> None:
    """A rejection the account cannot act on is worse than no rejection."""
    admin = make_admin(f"terse-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()
    client.post(_claim_url(verification.id), headers=_auth_headers(admin))

    response = client.post(
        _reject_url(verification.id),
        data='{"rejection_reason": "' + reason + '"}',
        content_type="application/json",
        headers=_auth_headers(admin),
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    verification.refresh_from_db()
    assert verification.status == VerificationReviewStatus.PENDING


@pytest.mark.django_db
def test_a_missing_reason_is_refused(client: Client) -> None:
    """Rejection without a reason leaves the account unable to correct anything."""
    admin = make_admin(f"silent-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()
    client.post(_claim_url(verification.id), headers=_auth_headers(admin))

    response = client.post(
        _reject_url(verification.id),
        data="{}",
        content_type="application/json",
        headers=_auth_headers(admin),
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_an_unknown_body_key_is_refused(client: Client) -> None:
    """A strict body means a typo surfaces instead of being silently dropped."""
    admin = make_admin(f"strict-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()
    client.post(_claim_url(verification.id), headers=_auth_headers(admin))

    response = client.post(
        _reject_url(verification.id),
        data='{"rejection_reason": "The document is not readable at all.", "lift_sanction": true}',
        content_type="application/json",
        headers=_auth_headers(admin),
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_a_rejection_without_a_claim_is_refused(client: Client) -> None:
    """The claim gate applies to both decisions, not only to approval."""
    admin = make_admin(f"unclaimed2-{uuid.uuid4().hex[:8]}@example.com")
    _, verification = _pending_user()

    response = client.post(
        _reject_url(verification.id),
        data='{"rejection_reason": "The document is not readable at all."}',
        content_type="application/json",
        headers=_auth_headers(admin),
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "REVIEW_NOT_CLAIMED"
