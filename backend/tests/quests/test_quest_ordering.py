"""The ordering path: from a published quest to a paid assignment.

Money and status move together here, so each case asserts both — the status the
movement produces, the escrow movement it implies, and, wherever money moves, that
the whole ledger still balances. A quest in the wrong state must be refused rather
than quietly moved, which is why every movement here has one refusal case beside it.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone

from apps.accounts.exceptions import ApiError
from apps.accounts.models import AccountStatus
from apps.escrow.models import EscrowHold, EscrowStatus
from apps.quests.models import (
    ApplicationStatus,
    Quest,
    QuestStatus,
)
from apps.quests.services import (
    apply_to_quest,
    approve_application,
    auto_release_quests,
    complete_quest,
    confirm_quest,
    reject_application,
    start_work,
)
from apps.wallet.ledger import (
    account_balance,
    commission_account,
    escrow_account,
    user_available_account,
)
from apps.wallet.models import EventType, LedgerTransaction
from tests.escrow.ledger_assertions import assert_money_is_conserved
from tests.factories import fund, make_user
from tests.quests.builders import (
    COMMISSION,
    NET,
    PAYMENT,
    ago,
    ahead,
    assigned_quest,
    funded_quest,
    ledger_shape,
    publish,
    verified,
)

# --- publishing ------------------------------------------------------------


@pytest.mark.django_db
def test_publishing_creates_an_open_quest_and_holds_its_payment() -> None:
    """The quest is created already open, with its payment moved into escrow."""
    giver = verified()
    fund(giver, 100_000, key="top-up:publish")

    quest = publish(giver)

    assert quest.status == QuestStatus.OPEN
    assert EscrowHold.objects.get(quest_id=quest.id).status == EscrowStatus.HELD
    assert account_balance(user_available_account(giver)) == PAYMENT
    assert account_balance(escrow_account(quest.id, giver=giver)) == PAYMENT
    assert_money_is_conserved()


@pytest.mark.django_db
def test_publishing_requires_a_verified_giver() -> None:
    """An unverified account cannot publish, and no quest row survives the refusal."""
    giver = make_user(email="unverified@example.com")
    fund(giver, 100_000, key="top-up:unverified")

    with pytest.raises(ApiError) as caught:
        publish(giver)

    assert caught.value.code == "ACCOUNT_NOT_VERIFIED"
    assert Quest.objects.count() == 0


@pytest.mark.django_db
def test_publishing_without_the_funds_leaves_no_quest_behind() -> None:
    """A refused hold rolls the whole publication back, so no quest exists unpaid."""
    giver = verified()
    fund(giver, 10_000, key="top-up:short")

    with pytest.raises(ApiError) as caught:
        publish(giver)

    assert caught.value.code == "INSUFFICIENT_BALANCE"
    assert Quest.objects.count() == 0
    assert EscrowHold.objects.count() == 0
    assert_money_is_conserved()


# --- applying --------------------------------------------------------------


@pytest.mark.django_db
def test_applying_moves_the_quest_under_review() -> None:
    """The first application moves the quest to applied and waits for a decision."""
    quest = funded_quest()
    adventurer = verified()

    application = apply_to_quest(quest_id=quest.id, adventurer=adventurer)

    quest.refresh_from_db()
    assert quest.status == QuestStatus.APPLIED
    assert application.status == ApplicationStatus.APPLIED
    assert application.decided_at is None


@pytest.mark.django_db
def test_a_further_application_leaves_the_quest_under_review() -> None:
    """A quest under review still accepts applicants; only the first changes status."""
    quest = funded_quest()
    apply_to_quest(quest_id=quest.id, adventurer=verified("first@example.com"))

    second = apply_to_quest(quest_id=quest.id, adventurer=verified("second@example.com"))

    quest.refresh_from_db()
    assert quest.status == QuestStatus.APPLIED
    assert second.status == ApplicationStatus.APPLIED


@pytest.mark.django_db
def test_applying_to_a_quest_under_way_is_refused() -> None:
    """A quest an Adventurer already holds cannot take another application."""
    quest, _application = assigned_quest(QuestStatus.ACCEPTED)

    with pytest.raises(ApiError) as caught:
        apply_to_quest(quest_id=quest.id, adventurer=verified("late@example.com"))

    assert caught.value.code == "QUEST_NOT_AVAILABLE"


@pytest.mark.django_db
def test_a_quest_giver_cannot_apply_to_their_own_quest() -> None:
    """Self-application is refused, so a giver cannot take their own errand."""
    giver = verified("giver@example.com")
    quest = funded_quest(giver=giver)

    with pytest.raises(ApiError) as caught:
        apply_to_quest(quest_id=quest.id, adventurer=giver)

    assert caught.value.code == "SELF_APPLICATION_FORBIDDEN"


@pytest.mark.django_db
def test_applying_below_the_required_level_is_refused() -> None:
    """An Adventurer under the quest's minimum level cannot apply."""
    quest = funded_quest(minimum_level=5)
    adventurer = verified()
    adventurer.level = 4
    adventurer.save(update_fields=["level"])

    with pytest.raises(ApiError) as caught:
        apply_to_quest(quest_id=quest.id, adventurer=adventurer)

    assert caught.value.code == "LEVEL_REQUIREMENT_NOT_MET"


@pytest.mark.django_db
def test_a_second_live_application_by_one_adventurer_is_refused() -> None:
    """One Adventurer holds at most one undecided application per quest."""
    quest = funded_quest()
    adventurer = verified()
    apply_to_quest(quest_id=quest.id, adventurer=adventurer)

    with pytest.raises(ApiError) as caught:
        apply_to_quest(quest_id=quest.id, adventurer=adventurer)

    assert caught.value.code == "APPLICATION_ALREADY_EXISTS"


@pytest.mark.django_db
def test_applying_past_the_deadline_is_refused() -> None:
    """A quest whose deadline has passed at commit time refuses new applicants."""
    quest = funded_quest(created_at=ago(6), start_by=ago(5), expires_at=ago(1))

    with pytest.raises(ApiError) as caught:
        apply_to_quest(quest_id=quest.id, adventurer=verified())

    assert caught.value.code == "QUEST_EXPIRED"


# --- approving -------------------------------------------------------------


@pytest.mark.django_db
def test_approving_one_applicant_rejects_every_other() -> None:
    """Accepting one application rejects the rest in the same transaction."""
    quest = funded_quest()
    chosen = apply_to_quest(quest_id=quest.id, adventurer=verified("chosen@example.com"))
    other = apply_to_quest(quest_id=quest.id, adventurer=verified("other@example.com"))

    approved = approve_application(
        quest_id=quest.id, giver=quest.quest_giver, application_id=chosen.id
    )

    quest.refresh_from_db()
    other.refresh_from_db()
    assert quest.status == QuestStatus.ACCEPTED
    assert quest.accepted_at is not None
    assert approved.status == ApplicationStatus.ACCEPTED
    assert approved.decided_at is not None
    assert other.status == ApplicationStatus.REJECTED
    assert other.decided_at is not None
    # One decision moment for both rows: the rejection is not a second operation.
    assert other.decided_at == approved.decided_at


@pytest.mark.django_db
def test_approving_when_the_quest_is_not_under_review_is_refused() -> None:
    """A quest that is no longer under review has no applicant left to accept."""
    quest, application = assigned_quest(QuestStatus.ACCEPTED)

    with pytest.raises(ApiError) as caught:
        approve_application(
            quest_id=quest.id, giver=quest.quest_giver, application_id=application.id
        )

    assert caught.value.code == "QUEST_NOT_AVAILABLE"


@pytest.mark.django_db
def test_approving_requires_the_quest_giver() -> None:
    """Only the Quest Giver chooses an applicant."""
    quest = funded_quest()
    application = apply_to_quest(quest_id=quest.id, adventurer=verified("applicant@example.com"))

    with pytest.raises(ApiError) as caught:
        approve_application(
            quest_id=quest.id,
            giver=verified("stranger@example.com"),
            application_id=application.id,
        )

    assert caught.value.code == "FORBIDDEN_RESOURCE"


@pytest.mark.django_db
def test_approving_a_sanctioned_applicant_is_refused() -> None:
    """An applicant suspended after applying is refused, not silently accepted."""
    quest = funded_quest()
    applicant = verified("applicant@example.com")
    application = apply_to_quest(quest_id=quest.id, adventurer=applicant)
    applicant.account_status = AccountStatus.SUSPENDED
    applicant.save(update_fields=["account_status"])

    with pytest.raises(ApiError) as caught:
        approve_application(
            quest_id=quest.id, giver=quest.quest_giver, application_id=application.id
        )

    assert caught.value.code == "APPLICANT_NOT_ELIGIBLE"


@pytest.mark.django_db
def test_approving_an_application_already_decided_is_refused() -> None:
    """An application that is not awaiting a decision cannot be approved."""
    quest = funded_quest()
    giver = quest.quest_giver
    first = apply_to_quest(quest_id=quest.id, adventurer=verified("first@example.com"))
    apply_to_quest(quest_id=quest.id, adventurer=verified("second@example.com"))
    reject_application(quest_id=quest.id, giver=giver, application_id=first.id)

    with pytest.raises(ApiError) as caught:
        approve_application(quest_id=quest.id, giver=giver, application_id=first.id)

    assert caught.value.code == "APPLICATION_NOT_DECIDABLE"


# --- rejecting -------------------------------------------------------------


@pytest.mark.django_db
def test_rejecting_one_applicant_keeps_the_quest_under_review() -> None:
    """A quest stays for the remaining applicants while one is still undecided."""
    quest = funded_quest()
    giver = quest.quest_giver
    first = apply_to_quest(quest_id=quest.id, adventurer=verified("first@example.com"))
    apply_to_quest(quest_id=quest.id, adventurer=verified("second@example.com"))

    returned = reject_application(quest_id=quest.id, giver=giver, application_id=first.id)

    first.refresh_from_db()
    assert returned.status == QuestStatus.APPLIED
    assert first.status == ApplicationStatus.REJECTED
    assert EscrowHold.objects.get(quest_id=quest.id).status == EscrowStatus.HELD


@pytest.mark.django_db
def test_rejecting_the_last_applicant_reopens_the_quest() -> None:
    """With no undecided application left the quest returns to the Guild."""
    quest = funded_quest()
    giver = quest.quest_giver
    only = apply_to_quest(quest_id=quest.id, adventurer=verified("only@example.com"))

    returned = reject_application(quest_id=quest.id, giver=giver, application_id=only.id)

    assert returned.status == QuestStatus.OPEN
    assert EscrowHold.objects.get(quest_id=quest.id).status == EscrowStatus.HELD
    assert_money_is_conserved()


@pytest.mark.django_db
def test_rejecting_when_the_quest_is_not_under_review_is_refused() -> None:
    """Rejecting is only meaningful on a quest that is under review."""
    quest, application = assigned_quest(QuestStatus.ACCEPTED)

    with pytest.raises(ApiError) as caught:
        reject_application(
            quest_id=quest.id, giver=quest.quest_giver, application_id=application.id
        )

    assert caught.value.code == "QUEST_NOT_AVAILABLE"


# --- starting --------------------------------------------------------------


@pytest.mark.django_db
def test_starting_work_moves_the_assignment_in_progress() -> None:
    """The accepted Adventurer starts inside the window and the quest moves on."""
    quest, application = assigned_quest(QuestStatus.ACCEPTED, start_by=ahead(1))

    started = start_work(quest_id=quest.id, adventurer=application.adventurer)

    assert started.status == QuestStatus.IN_PROGRESS
    assert started.started_at is not None


@pytest.mark.django_db
def test_starting_a_quest_that_is_not_accepted_is_refused() -> None:
    """Only an accepted quest can be started."""
    quest = funded_quest()

    with pytest.raises(ApiError) as caught:
        start_work(quest_id=quest.id, adventurer=verified())

    assert caught.value.code == "QUEST_NOT_STARTABLE"


@pytest.mark.django_db
def test_starting_after_the_grace_window_is_refused() -> None:
    """Past the start window the timeout worker owns the assignment, not the Adventurer."""
    quest, application = assigned_quest(
        QuestStatus.ACCEPTED, created_at=ago(5), start_by=ago(4), expires_at=ahead(10)
    )

    with pytest.raises(ApiError) as caught:
        start_work(quest_id=quest.id, adventurer=application.adventurer)

    assert caught.value.code == "ASSIGNMENT_START_TIMEOUT"


# --- completing ------------------------------------------------------------


@pytest.mark.django_db
def test_completing_work_opens_the_confirmation_window() -> None:
    """Completion records the moment work was accepted and derives the release deadline."""
    quest, application = assigned_quest(QuestStatus.IN_PROGRESS)

    completed = complete_quest(quest_id=quest.id, adventurer=application.adventurer)

    assert completed.status == QuestStatus.COMPLETED
    assert completed.completed_at is not None
    assert completed.confirmation_deadline_at == completed.completed_at + timedelta(hours=24)


@pytest.mark.django_db
def test_completing_a_quest_that_is_not_in_progress_is_refused() -> None:
    """Evidence is only accepted while the work is under way."""
    quest, application = assigned_quest(QuestStatus.ACCEPTED)

    with pytest.raises(ApiError) as caught:
        complete_quest(quest_id=quest.id, adventurer=application.adventurer)

    assert caught.value.code == "QUEST_NOT_IN_PROGRESS"


# --- confirming ------------------------------------------------------------


@pytest.mark.django_db
def test_confirming_pays_the_adventurer_and_closes_the_escrow() -> None:
    """Confirmation releases the hold ninety-ten and marks the quest paid."""
    quest, application = assigned_quest(QuestStatus.COMPLETED)

    paid = confirm_quest(quest_id=quest.id, giver=quest.quest_giver)

    assert paid.status == QuestStatus.PAID
    assert paid.paid_at is not None
    assert EscrowHold.objects.get(quest_id=quest.id).status == EscrowStatus.RELEASED
    assert account_balance(user_available_account(application.adventurer)) == NET
    assert account_balance(commission_account()) == COMMISSION
    assert account_balance(escrow_account(quest.id, giver=quest.quest_giver)) == 0
    assert_money_is_conserved()


@pytest.mark.django_db
def test_confirming_a_quest_that_is_not_completed_is_refused() -> None:
    """A quest still being worked on is not yet confirmable."""
    quest, _application = assigned_quest(QuestStatus.IN_PROGRESS)

    with pytest.raises(ApiError) as caught:
        confirm_quest(quest_id=quest.id, giver=quest.quest_giver)

    assert caught.value.code == "QUEST_NOT_CONFIRMABLE"


@pytest.mark.django_db
def test_confirming_requires_the_quest_giver() -> None:
    """Only the Quest Giver confirms, and only for their own quest."""
    quest, _application = assigned_quest(QuestStatus.COMPLETED)

    with pytest.raises(ApiError) as caught:
        confirm_quest(quest_id=quest.id, giver=verified("stranger@example.com"))

    assert caught.value.code == "FORBIDDEN_RESOURCE"


# --- auto-release ----------------------------------------------------------


@pytest.mark.django_db
def test_confirmation_and_auto_release_post_the_same_ledger() -> None:
    """The worker's release is byte-for-byte the confirmation's, not a second rule."""
    confirmed, confirmed_application = assigned_quest(QuestStatus.COMPLETED)
    released, released_application = assigned_quest(QuestStatus.COMPLETED)

    confirm_quest(quest_id=confirmed.id, giver=confirmed.quest_giver)
    auto_release_quests(now=timezone.now() + timedelta(days=2))

    confirmed.refresh_from_db()
    released.refresh_from_db()
    assert confirmed.status == released.status == QuestStatus.PAID
    assert ledger_shape(confirmed) == ledger_shape(released)
    assert account_balance(user_available_account(confirmed_application.adventurer)) == NET
    assert account_balance(user_available_account(released_application.adventurer)) == NET
    assert_money_is_conserved()


@pytest.mark.django_db
def test_auto_release_leaves_a_quest_inside_its_confirmation_window() -> None:
    """A quest still inside its confirmation window is left for the Quest Giver."""
    quest, _application = assigned_quest(QuestStatus.COMPLETED)

    released = auto_release_quests()

    quest.refresh_from_db()
    assert released == 0
    assert quest.status == QuestStatus.COMPLETED
    assert EscrowHold.objects.get(quest_id=quest.id).status == EscrowStatus.HELD


@pytest.mark.django_db
def test_auto_release_is_off_when_configuration_disables_it(settings: Any) -> None:
    """The configuration switch turns the sweep off entirely."""
    settings.AUTO_RELEASE_ENABLED = False
    quest, _application = assigned_quest(QuestStatus.COMPLETED)

    released = auto_release_quests(now=timezone.now() + timedelta(days=2))

    quest.refresh_from_db()
    assert released == 0
    assert quest.status == QuestStatus.COMPLETED


@pytest.mark.django_db
def test_a_repeated_auto_release_sweep_pays_only_once() -> None:
    """A second sweep finds the quest already paid and posts no second release."""
    quest, application = assigned_quest(QuestStatus.COMPLETED)

    first = auto_release_quests(now=timezone.now() + timedelta(days=2))
    second = auto_release_quests(now=timezone.now() + timedelta(days=3))

    assert first == 1
    assert second == 0
    assert (
        LedgerTransaction.objects.filter(
            event_type=EventType.ESCROW_RELEASE, reference_id=quest.id
        ).count()
        == 1
    )
    assert account_balance(user_available_account(application.adventurer)) == NET
    assert_money_is_conserved()
