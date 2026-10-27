"""Database invariant tests for identity verification and audit log records.

Every rule here is asserted directly against the database schema and triggers
rather than serializer validation: a check that lives only in Python can be
bypassed by a queryset write, a management command, or a second code path.
"""

from __future__ import annotations

import uuid

import pytest
from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from apps.accounts.models import User, UserVerification
from apps.audit.models import AuditAction, AuditLog
from tests.factories import make_admin, make_user


def make_audit_entry() -> AuditLog:
    """Create a sample `AuditLog` entry for append-only database tests."""
    return AuditLog.objects.create(
        action="verification_approved",
        object_type="user_verification",
        object_id=uuid.uuid4(),
        metadata={"verification_status_before": "pending_review"},
    )


# --- USER_VERIFICATION -------------------------------------------------------


@pytest.mark.django_db
def test_submission_defaults_to_a_pending_retained_ktp() -> None:
    """Verify a new verification submission defaults to a pending retained KTP."""
    user = make_user()

    submission = UserVerification.objects.create(user=user, object_key="ktp/9f2c7a10/c1a7e5d2.jpg")

    assert submission.document_type == "ktp"
    assert submission.status == "pending"
    assert submission.document_state == "retained"
    assert submission.policy == "retain_after_decision"
    assert submission.submitted_at is not None
    assert submission.reviewed_at is None
    assert submission.reviewed_by is None
    assert submission.rejection_reason is None
    assert submission.user == user


@pytest.mark.django_db
def test_database_refuses_a_non_ktp_document_type() -> None:
    """Verify the database rejects any verification document type other than KTP."""
    user = make_user()

    with pytest.raises(IntegrityError), transaction.atomic():
        UserVerification.objects.create(
            user=user, document_type="ktm", object_key="ktm/9f2c7a10/a1b2.jpg"
        )


@pytest.mark.django_db
def test_a_second_pending_submission_is_refused() -> None:
    """Verify the partial unique index prevents two pending submissions per user.

    An application-level check-then-insert would allow two concurrent
    submissions to pass, so exclusivity on `pending` is enforced by a partial
    unique index in the database.
    """
    user = make_user()
    UserVerification.objects.create(user=user, object_key="ktp/first.jpg")

    with pytest.raises(IntegrityError), transaction.atomic():
        UserVerification.objects.create(user=user, object_key="ktp/second.jpg")


@pytest.mark.django_db
def test_a_rejected_submission_does_not_block_resubmission() -> None:
    """Verify a user with a rejected submission can create a new pending row."""
    user = make_user()
    UserVerification.objects.create(
        user=user,
        object_key="ktp/first.jpg",
        status="rejected",
        rejection_reason="The photograph is blurred and the identity number is unreadable.",
        reviewed_at=timezone.now(),
    )

    submission = UserVerification.objects.create(user=user, object_key="ktp/second.jpg")

    assert submission.status == "pending"


@pytest.mark.django_db
def test_an_approved_submission_does_not_block_another_row() -> None:
    """Only `pending` is exclusive; the constraint is partial on that status."""
    user = make_user()
    reviewer = make_admin()
    UserVerification.objects.create(
        user=user,
        object_key="ktp/first.jpg",
        status="approved",
        reviewed_by=reviewer,
        reviewed_at=timezone.now(),
    )

    submission = UserVerification.objects.create(user=user, object_key="ktp/second.jpg")

    assert submission.status == "pending"


@pytest.mark.django_db
def test_a_decided_submission_cannot_drop_its_document() -> None:
    """Verify the database refuses setting `object_key` to NULL on decision.

    There is no separate `document_state` column to flip: document retention
    state is derived from `object_key`, and the `NOT NULL` constraint prevents
    dropping the stored document key on both decided and undecided rows.
    """
    user = make_user()
    reviewer = make_admin()
    submission = UserVerification.objects.create(user=user, object_key="ktp/9f2c7a10/c1a7e5d2.jpg")

    with pytest.raises(IntegrityError), transaction.atomic():
        UserVerification.objects.filter(pk=submission.pk).update(
            status="approved",
            reviewed_by=reviewer,
            reviewed_at=timezone.now(),
            object_key=None,
        )


@pytest.mark.django_db
def test_an_empty_object_key_is_not_a_document() -> None:
    """`NULL` alone would allow the empty string, which is not a stored object."""
    user = make_user()

    with pytest.raises(IntegrityError), transaction.atomic():
        UserVerification.objects.create(user=user, object_key="")


@pytest.mark.django_db
def test_document_state_is_derived_from_the_object_key() -> None:
    """Verify `document_state` is computed from `object_key` rather than stored.

    Deriving the state from `object_key` preserves the serialized API property
    while guaranteeing the database cannot hold a state that disagrees with the
    stored key.
    """
    user = make_user()
    submission = UserVerification.objects.create(user=user, object_key="ktp/9f2c7a10/c1a7e5d2.jpg")

    assert submission.document_state == "retained"

    # The reserved value is still reported for a row that has lost its key, so
    # the wire contract survives the day a retention schedule is introduced.
    submission.object_key = ""
    assert submission.document_state == "purged"


@pytest.mark.django_db
def test_a_decided_submission_must_carry_reviewed_at() -> None:
    """Verify a decided submission must have a non-null `reviewed_at` timestamp.

    `reviewed_by` is nullable so that deleting or nullifying a reviewer reference
    remains possible under `SET_NULL`, whereas `reviewed_at` is required
    whenever a decision status is recorded.
    """
    user = make_user()

    with pytest.raises(IntegrityError), transaction.atomic():
        UserVerification.objects.create(user=user, object_key="ktp/first.jpg", status="approved")


@pytest.mark.django_db
def test_a_pending_submission_must_not_carry_a_decision_timestamp() -> None:
    """The timestamp is a biconditional: an undecided row has no decision time."""
    user = make_user()

    with pytest.raises(IntegrityError), transaction.atomic():
        UserVerification.objects.create(
            user=user,
            object_key="ktp/first.jpg",
            reviewed_at=timezone.now(),
        )


@pytest.mark.django_db
def test_two_rejected_submissions_are_allowed() -> None:
    """Verify a user can accumulate multiple rejected verification submissions.

    Because the partial unique index applies only to `pending` rows, prior
    rejections remain in the table so the user's verification history can be
    queried.
    """
    user = make_user()
    for attempt in range(2):
        UserVerification.objects.create(
            user=user,
            object_key=f"ktp/attempt-{attempt}.jpg",
            status="rejected",
            rejection_reason="The photograph is blurred and the number is unreadable.",
            reviewed_at=timezone.now(),
        )

    assert UserVerification.objects.filter(user=user, status="rejected").count() == 2


@pytest.mark.django_db
def test_the_pending_rule_is_per_user_not_global() -> None:
    """Two accounts may each have one pending submission at the same time."""
    first = make_user()
    second = make_user(email="other@example.com", phone_number="+628123450003")

    UserVerification.objects.create(user=first, object_key="ktp/first.jpg")
    UserVerification.objects.create(user=second, object_key="ktp/second.jpg")

    assert UserVerification.objects.filter(status="pending").count() == 2


@pytest.mark.django_db
def test_a_rejected_submission_must_carry_a_reason() -> None:
    """Verify the database requires `rejection_reason` when `status` is `rejected`."""
    user = make_user()

    with pytest.raises(IntegrityError), transaction.atomic():
        UserVerification.objects.create(
            user=user,
            object_key="ktp/first.jpg",
            status="rejected",
            reviewed_at=timezone.now(),
        )


@pytest.mark.django_db
def test_an_undecided_submission_must_not_carry_a_rejection_reason() -> None:
    """Verify the database forbids `rejection_reason` unless `status` is `rejected`."""
    user = make_user()

    with pytest.raises(IntegrityError), transaction.atomic():
        UserVerification.objects.create(
            user=user,
            object_key="ktp/first.jpg",
            rejection_reason="A reason that belongs to a different decision.",
        )


@pytest.mark.django_db
def test_the_object_key_column_is_not_nullable() -> None:
    """Verify the `object_key` field on `UserVerification` is non-nullable.

    `NULL` is refused by the column definition itself, ensuring every
    verification submission always names its stored KTP document.
    """
    assert UserVerification._meta.get_field("object_key").null is False


@pytest.mark.django_db
def test_the_row_policy_matches_the_locked_setting() -> None:
    """Verify `UserVerification.policy` defaults to `settings.KTP_RETENTION_POLICY`.

    The retention policy is recorded per row so that a future policy change
    cannot retroactively relabel existing submissions, and this test ensures
    the column default stays aligned with the configured setting.
    """
    default = UserVerification._meta.get_field("policy").default

    assert default == settings.KTP_RETENTION_POLICY


@pytest.mark.django_db
def test_email_and_phone_uniqueness_are_database_constraints() -> None:
    """Verify unique constraints on `email` and `phone_number` exist in the DB."""
    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(cursor, User._meta.db_table)

    unique_columns = {
        tuple(constraint["columns"]) for constraint in constraints.values() if constraint["unique"]
    }

    assert ("email",) in unique_columns
    assert ("phone_number",) in unique_columns


@pytest.mark.django_db
def test_duplicate_email_is_refused_even_after_normalisation() -> None:
    """`User.save` lowercases the address, so case alone cannot buy a second row."""
    make_user(email="duplicate@example.com", phone_number="+628123450010")

    with pytest.raises(IntegrityError), transaction.atomic():
        make_user(email="DUPLICATE@Example.com", phone_number="+628123450011")


@pytest.mark.django_db
def test_duplicate_phone_number_is_refused() -> None:
    """Verify the database rejects creating a second user with the same phone."""
    make_user(email="first@example.com", phone_number="+628123450020")

    with pytest.raises(IntegrityError), transaction.atomic():
        make_user(email="second@example.com", phone_number="+628123450020")


# --- AUDIT_LOG ---------------------------------------------------------------


@pytest.mark.django_db
def test_an_audit_row_cannot_be_rewritten_by_save() -> None:
    """The model refuses a second `save()` before the statement is built."""
    entry = make_audit_entry()
    entry.action = "verification_rejected"

    with pytest.raises(ValueError, match="append-only"):
        entry.save()


@pytest.mark.django_db
def test_an_audit_row_cannot_be_updated_by_a_queryset() -> None:
    """Verify the append-only trigger blocks `QuerySet.update()` on `AuditLog`."""
    entry = make_audit_entry()

    with pytest.raises(IntegrityError), transaction.atomic():
        AuditLog.objects.filter(pk=entry.pk).update(action="verification_rejected")

    assert AuditLog.objects.get(pk=entry.pk).action == "verification_approved"


@pytest.mark.django_db
def test_an_audit_row_cannot_be_deleted() -> None:
    """No endpoint may delete an audit entry, so neither may the database."""
    entry = make_audit_entry()

    with pytest.raises(IntegrityError), transaction.atomic():
        AuditLog.objects.filter(pk=entry.pk).delete()

    assert AuditLog.objects.filter(pk=entry.pk).exists()


@pytest.mark.django_db
def test_an_audit_action_must_come_from_the_closed_vocabulary() -> None:
    """Verify the check constraint rejects an `AuditLog.action` outside `AuditAction`.

    A typo in an action string would create an audit row that filtered queries
    could never find. The database check constraint enforces the closed action
    vocabulary across every write path.
    """
    with pytest.raises(IntegrityError), transaction.atomic():
        AuditLog.objects.create(action="verification_aprovd")


@pytest.mark.django_db
def test_an_audit_object_type_must_come_from_the_closed_vocabulary() -> None:
    """Verify the check constraint rejects an unknown `AuditLog.object_type`.

    Enforcing the closed `object_type` vocabulary in the database prevents
    writing audit rows whose target type cannot be queried through the audit
    log filter.
    """
    with pytest.raises(IntegrityError), transaction.atomic():
        AuditLog.objects.create(action="escrow_held", object_type="ledger_transacton")


@pytest.mark.django_db
def test_an_audit_row_may_name_no_object() -> None:
    """Some actions concern no single object, so `object_type` accepts NULL."""
    entry = AuditLog.objects.create(action=AuditAction.SESSION_REFRESH_REPLAY)

    assert entry.object_type is None
    assert entry.object_id is None


@pytest.mark.django_db
def test_an_audit_row_cannot_half_name_its_object() -> None:
    """Verify `object_type` and `object_id` must be either both set or both null.

    The two columns identify a single target record, so a row with a type but
    no ID (or vice versa) cannot be matched by object-history queries.
    """
    with pytest.raises(IntegrityError), transaction.atomic():
        AuditLog.objects.create(
            action="escrow_held",
            object_type="ledger_transaction",
            object_id=None,
        )


@pytest.mark.django_db
def test_a_user_holding_audit_rows_cannot_be_deleted() -> None:
    """`PROTECT` states the truth: the append-only trigger already refused this.

    With `SET_NULL` the declared behaviour was unexecutable — Django's collector
    issues an `UPDATE`, which the trigger rejects — so a user deletion died with a
    database error naming a table the caller never touched. `PROTECT` fails
    before anything is collected and says why.
    """
    actor = make_user()
    AuditLog.objects.create(action="escrow_held", actor=actor)

    with pytest.raises(ProtectedError):
        actor.delete()

    assert User.objects.filter(pk=actor.pk).exists()


@pytest.mark.django_db
def test_the_append_only_trigger_is_installed() -> None:
    """A behavioural test only proves the trigger while the trigger exists.

    If a future migration recreates the table, the trigger silently disappears
    and the behavioural tests would still pass against an unprotected table.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM pg_trigger WHERE tgname = %s AND NOT tgisinternal",
            ["audit_log_append_only"],
        )
        installed = cursor.fetchone()[0]

    assert installed == 1
