"""The quest transition table: every legal movement, its sources, and its refusal.

One table rather than a guard repeated at every call site. A transition names the
statuses it may start from and the catalogue code it raises when the quest is in
none of them, so a caller that branches on the refusal reads one stable string
and a new movement is a row here rather than another conditional somewhere else.

Publication is the one movement with no stored source: the drafting phase is a
client-side form that is never persisted, so a published quest is created
directly in `open`. Its empty source set records that, and its refusal fields are
unreachable — kept only so every row of the table has the same shape.

The table holds no escrow logic. The money effect of a movement belongs to the
service that performs it, inside the same transaction as the status change, so
that a quest's funds and its status can never move apart.
"""

from __future__ import annotations

from dataclasses import dataclass

from apps.accounts.exceptions import ApiError
from apps.quests.models import Quest, QuestStatus
from config.error_catalogue import ErrorCode


@dataclass(frozen=True)
class Transition:
    """One named movement of a quest.

    `sources` are the statuses the movement may start from, and an empty set
    means the movement has no stored source. `targets` are the statuses it may
    end in, recorded for a reader of the table rather than enforced by a guard,
    because several movements choose their destination when they run: a withdrawn
    assignment reopens or expires depending on the deadline.

    `refusal_code` is raised when the quest is in a status `sources` does not
    contain. It is always a member of the central catalogue, so no raise site can
    invent a second vocabulary for the same refusal, and a mistyped code fails at
    import rather than at request time.
    """

    name: str
    sources: frozenset[str]
    targets: frozenset[str]
    refusal_code: ErrorCode
    refusal_message: str


#: Publishing creates the row already `open`; there is no status to leave.
PUBLISH = Transition(
    name="publish",
    sources=frozenset(),
    targets=frozenset({QuestStatus.OPEN}),
    refusal_code=ErrorCode.INVALID_STATE,
    refusal_message="A quest is published into open, never transitioned into it.",
)

#: A second application while the quest is already under review is legal.
APPLY = Transition(
    name="apply",
    sources=frozenset({QuestStatus.OPEN, QuestStatus.APPLIED}),
    targets=frozenset({QuestStatus.APPLIED}),
    refusal_code=ErrorCode.QUEST_NOT_AVAILABLE,
    refusal_message="The quest is not accepting applications.",
)

#: Only a quest under review has an applicant to accept.
APPROVE = Transition(
    name="approve",
    sources=frozenset({QuestStatus.APPLIED}),
    targets=frozenset({QuestStatus.ACCEPTED}),
    refusal_code=ErrorCode.QUEST_NOT_AVAILABLE,
    refusal_message="The quest is no longer under review.",
)

#: Rejecting one applicant keeps the quest under review while others wait.
REJECT = Transition(
    name="reject",
    sources=frozenset({QuestStatus.APPLIED}),
    targets=frozenset({QuestStatus.APPLIED, QuestStatus.OPEN}),
    refusal_code=ErrorCode.QUEST_NOT_AVAILABLE,
    refusal_message="The quest is no longer under review.",
)

#: Work begins from the accepted assignment only.
START = Transition(
    name="start",
    sources=frozenset({QuestStatus.ACCEPTED}),
    targets=frozenset({QuestStatus.IN_PROGRESS}),
    refusal_code=ErrorCode.QUEST_NOT_STARTABLE,
    refusal_message="Only an accepted quest can be started.",
)

#: The Adventurer withdraws; the destination depends on the deadline.
CANCEL_ASSIGNMENT = Transition(
    name="cancel_assignment",
    sources=frozenset({QuestStatus.ACCEPTED, QuestStatus.IN_PROGRESS}),
    targets=frozenset({QuestStatus.OPEN, QuestStatus.EXPIRED}),
    refusal_code=ErrorCode.QUEST_NOT_CANCELLABLE_BY_ADVENTURER,
    refusal_message="Only an accepted or in-progress assignment can be withdrawn from.",
)

#: Evidence accepted by moderation completes the quest.
COMPLETE = Transition(
    name="complete",
    sources=frozenset({QuestStatus.IN_PROGRESS}),
    targets=frozenset({QuestStatus.COMPLETED}),
    refusal_code=ErrorCode.QUEST_NOT_IN_PROGRESS,
    refusal_message="Only an in-progress quest can be completed.",
)

#: The Quest Giver confirms completion and releases the escrow.
CONFIRM = Transition(
    name="confirm",
    sources=frozenset({QuestStatus.COMPLETED}),
    targets=frozenset({QuestStatus.PAID}),
    refusal_code=ErrorCode.QUEST_NOT_CONFIRMABLE,
    refusal_message="Only a completed quest can be confirmed.",
)

#: Scheduled auto-release fires on the same source as confirmation and is
#: otherwise identical, which is why it shares the confirmation's refusal code.
RELEASE = Transition(
    name="release",
    sources=frozenset({QuestStatus.COMPLETED}),
    targets=frozenset({QuestStatus.PAID}),
    refusal_code=ErrorCode.QUEST_NOT_CONFIRMABLE,
    refusal_message="Only a completed quest can be paid.",
)

#: A quest no Adventurer ever held expires with its deadline.
EXPIRE_UNASSIGNED = Transition(
    name="expire_unassigned",
    sources=frozenset({QuestStatus.OPEN, QuestStatus.APPLIED}),
    targets=frozenset({QuestStatus.EXPIRED}),
    refusal_code=ErrorCode.INVALID_STATE,
    refusal_message="Only a quest without an assignment expires this way.",
)

#: The Quest Giver cancels before anyone is accepted.
CANCEL = Transition(
    name="cancel",
    sources=frozenset({QuestStatus.OPEN, QuestStatus.APPLIED}),
    targets=frozenset({QuestStatus.CANCELLED}),
    refusal_code=ErrorCode.QUEST_NOT_CANCELLABLE,
    refusal_message="Once an Adventurer is accepted the Quest Giver cannot cancel the quest.",
)

#: Deletion is a flag rather than a status, so `targets` states the statuses
#: the row may be deleted from.
DELETE = Transition(
    name="delete",
    sources=frozenset(
        {
            QuestStatus.OPEN,
            QuestStatus.APPLIED,
            QuestStatus.CANCELLED,
            QuestStatus.EXPIRED,
        }
    ),
    targets=frozenset(),
    refusal_code=ErrorCode.QUEST_NOT_DELETABLE,
    refusal_message="A quest with work or escrow still in flight cannot be deleted.",
)

#: The Adventurer did not start inside the grace window.
TIMEOUT_ASSIGNMENT = Transition(
    name="timeout_assignment",
    sources=frozenset({QuestStatus.ACCEPTED}),
    targets=frozenset({QuestStatus.OPEN, QuestStatus.EXPIRED}),
    refusal_code=ErrorCode.INVALID_STATE,
    refusal_message="Only an accepted quest can time out.",
)

#: A live assignment outlives the quest deadline.
EXPIRE_ASSIGNED = Transition(
    name="expire_assigned",
    sources=frozenset({QuestStatus.ACCEPTED, QuestStatus.IN_PROGRESS}),
    targets=frozenset({QuestStatus.EXPIRED}),
    refusal_code=ErrorCode.INVALID_STATE,
    refusal_message="Only a quest with a live assignment expires this way.",
)

#: Every movement, for a reader that wants the whole table in one place.
TRANSITIONS: tuple[Transition, ...] = (
    PUBLISH,
    APPLY,
    APPROVE,
    REJECT,
    START,
    CANCEL_ASSIGNMENT,
    COMPLETE,
    CONFIRM,
    RELEASE,
    EXPIRE_UNASSIGNED,
    CANCEL,
    DELETE,
    TIMEOUT_ASSIGNMENT,
    EXPIRE_ASSIGNED,
)


def require_transition(quest: Quest, transition: Transition) -> None:
    """Refuse a movement whose source status the transition does not permit.

    The refusal names the status the quest is actually in, so an operator reading
    the error does not have to look the row up to understand it.
    """
    if quest.status not in transition.sources:
        raise ApiError(
            transition.refusal_code,
            f"{transition.refusal_message} (the quest is {quest.status})",
        )
