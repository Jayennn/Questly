"""Moderation use cases: the writes, and the details they are judged against.

The queue reads that need real grouping live in `apps.moderation.selectors`. What
stays here does one of two things: it mutates a report, a quest or an account, or
it assembles a moderation detail by computing over the service layer — fuzzy
coordinates and escrow state for a quest, trust score and wallet balances for an
account. The second kind is not a query, and moving it to the selectors would make
that package import the services it reads through.

The refund paths call `apps.wallet.services.escrow` by importing it where it is
used, so the wallet never has to know that moderation exists.
"""

from apps.moderation.params import (
    MAX_DECISION_REASON,
    MAX_REPORT_REASON,
    MIN_REASON_LENGTH,
)

from .quests import (
    DELETABLE_STATUSES,
    delete_quest,
    deletion_effect,
    read_quest_for_moderation,
)
from .reports import (
    ReportPage,
    create_report,
    forward,
    list_reports,
    read_report,
    reject_report,
    resolve_for_decision,
    status_counts,
)
from .users import read_user_for_moderation

__all__ = [
    "DELETABLE_STATUSES",
    "MAX_DECISION_REASON",
    "MAX_REPORT_REASON",
    "MIN_REASON_LENGTH",
    "ReportPage",
    "create_report",
    "delete_quest",
    "deletion_effect",
    "forward",
    "list_reports",
    "read_quest_for_moderation",
    "read_report",
    "read_user_for_moderation",
    "reject_report",
    "resolve_for_decision",
    "status_counts",
]
