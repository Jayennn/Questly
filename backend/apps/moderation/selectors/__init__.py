"""Reads: the two queues whose ordering is a property of the reports.

AGENTS.md's line between the layers is what this package holds — services mutate,
selectors read — and the two queues here are the reads that earn a selector rather
than a plain query: each one lists targets ordered by how often they were
reported, which is not a column on `Quest` or `User` and cannot be expressed as a
filter on the target's own queryset. `report_count`, the `latest_report` beside
it, and the paging that follows from both are the complexity.

What stays in `apps.moderation.services`, and why:

- `read_quest_for_moderation` and `read_user_for_moderation` are not queries but a
  computation over the service layer — fuzzy coordinates and escrow state for the
  one, trust score and wallet balances for the other. Moving them here would make
  this package import the services that read through it.
- `read_report`, `list_reports` and `status_counts` are the report queue and its
  detail: a trivial lookup, a filter chain and an aggregate, each sitting beside
  the decisions that write what it shows. A selector for them would be a wrapper
  around one ORM call.

Neither module here imports `apps.moderation.services`, so the dependency runs one
way: views and services may read through selectors, never the reverse.
"""

from .quests import list_reported_quests
from .users import list_reported_users

__all__ = ["list_reported_quests", "list_reported_users"]
