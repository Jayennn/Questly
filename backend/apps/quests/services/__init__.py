"""Quest use cases.

Views parse a request and shape a response; everything a rule depends on lives
here, so the same operation can be driven from a management command, a scheduled
job, or a test without an HTTP client.
"""

from .applications import (
    ApplicantList,
    ApplyResult,
    DecisionResult,
    apply_to_quest,
    approve_application,
    list_applicants,
    reject_application,
)
from .filters import (
    DEFAULT_PAGE_SIZE,
    GUILD_RADIUS_KM,
    MAX_PAGE_SIZE,
    QuestFilters,
    parse_quest_filters,
)
from .lifecycle import (
    LifecycleResult,
    auto_release_enabled,
    auto_release_quests,
    cancel_quest,
    close_assignment,
    complete_work,
    confirm_completion,
    due_for_assignment_timeout,
    due_for_auto_release,
    due_for_expiry,
    expire_quests,
    start_window_closes_at,
    start_work,
    timeout_assignments,
    withdraw_assignment,
)
from .publishing import (
    QuestPage,
    browse_quests,
    pending_application_count,
    publish_quest,
    read_quest,
)

__all__ = [
    "DEFAULT_PAGE_SIZE",
    "GUILD_RADIUS_KM",
    "MAX_PAGE_SIZE",
    "ApplicantList",
    "ApplyResult",
    "DecisionResult",
    "LifecycleResult",
    "QuestFilters",
    "QuestPage",
    "apply_to_quest",
    "approve_application",
    "auto_release_enabled",
    "auto_release_quests",
    "browse_quests",
    "cancel_quest",
    "close_assignment",
    "complete_work",
    "confirm_completion",
    "due_for_assignment_timeout",
    "due_for_auto_release",
    "due_for_expiry",
    "expire_quests",
    "list_applicants",
    "parse_quest_filters",
    "pending_application_count",
    "publish_quest",
    "read_quest",
    "reject_application",
    "start_window_closes_at",
    "start_work",
    "timeout_assignments",
    "withdraw_assignment",
]
