"""Reads: the quest listings, one quest, and a quest's applicants.

AGENTS.md draws the line this package exists to hold — services mutate, selectors
read — and names `get_available_quests()` as the canonical shape: the rows a
screen needs, filtered so no caller can forget the rule that makes them visible.

- `publishing` — the Guild and `scope=mine` listings, and reading one quest as a
  particular viewer.
- `applications` — the Quest Giver's applicant list.
- `filters` — the listing parameters, parsed once and refused whole.

The Guild listing is here rather than in `services.publishing` because its radius
and distance ordering are query logic, not a decision: nothing is written, and
nothing about whether a quest may be seen is decided outside the selector.
`publish_quest` and `pending_application_count` stay in `services.publishing`:
the first is the write, and the second is a one-line count the views use rather
than a listing anyone else reads.
"""

from .applications import ApplicantList, list_applicants
from .filters import (
    DEFAULT_PAGE_SIZE,
    GUILD_RADIUS_KM,
    MAX_PAGE_SIZE,
    QuestFilters,
    parse_quest_filters,
)
from .publishing import QuestPage, browse_quests, read_quest

__all__ = [
    "DEFAULT_PAGE_SIZE",
    "GUILD_RADIUS_KM",
    "MAX_PAGE_SIZE",
    "ApplicantList",
    "QuestFilters",
    "QuestPage",
    "browse_quests",
    "list_applicants",
    "parse_quest_filters",
    "read_quest",
]
