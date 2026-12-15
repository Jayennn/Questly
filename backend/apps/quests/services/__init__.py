"""Quest use cases.

Views parse a request and shape a response; everything a rule depends on lives
here, so the same operation can be driven from a management command, a scheduled
job, or a test without an HTTP client.

The reads moved to `apps.quests.selectors` — the Guild listing, reading one quest,
and the applicant list — per AGENTS.md's split. Nothing is re-exported back
through here: a service that exports a selector's function would let the next
caller believe the read belongs to the write layer, and the split would erode one
convenience at a time.
"""

from apps.quests.policy import auto_release_enabled

from .applications import (
    ApplyResult,
    DecisionResult,
    apply_to_quest,
    approve_application,
    can_reassign_quest,
    reassign_applicant,
    reject_application,
    release_suspended_assignee,
)
from .lifecycle import (
    LifecycleResult,
    auto_release_quests,
    cancel_quest,
    close_assignment,
    complete_work,
    confirm_completion,
    due_for_assignment_timeout,
    due_for_auto_release,
    due_for_expiry,
    expire_quests,
    request_revision,
    start_window_closes_at,
    start_work,
    timeout_assignments,
    withdraw_assignment,
)
from .publishing import pending_application_count, publish_quest

__all__ = [
    "ApplyResult",
    "DecisionResult",
    "LifecycleResult",
    "apply_to_quest",
    "approve_application",
    "auto_release_enabled",
    "auto_release_quests",
    "can_reassign_quest",
    "cancel_quest",
    "close_assignment",
    "complete_work",
    "confirm_completion",
    "due_for_assignment_timeout",
    "due_for_auto_release",
    "due_for_expiry",
    "expire_quests",
    "pending_application_count",
    "publish_quest",
    "reassign_applicant",
    "reject_application",
    "release_suspended_assignee",
    "request_revision",
    "start_window_closes_at",
    "start_work",
    "timeout_assignments",
    "withdraw_assignment",
]
