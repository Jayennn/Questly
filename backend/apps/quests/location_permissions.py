"""Privacy-safe location authorization and serialization for quests.

The precise coordinate of a quest is private: it is revealed only to the Quest
Giver and the Adventurer of the current accepted assignment, and only while the
quest is accepted, in progress, or completed. Every other reader sees the stable
fuzzy area computed at publication, and terminal or deleted quests remove the
coordinates permanently so that privacy is an engine invariant rather than a
read-time filter.
"""

from __future__ import annotations

from typing import Any

from apps.accounts.models import User
from apps.quests.models import (
    FUZZY_RADIUS_M,
    TERMINAL_STATUSES,
    ApplicationStatus,
    Quest,
    QuestApplication,
    QuestStatus,
)

#: Statuses during which the participants may read the precise location.
PRECISE_LOCATION_STATUSES: frozenset[str] = frozenset(
    {QuestStatus.ACCEPTED, QuestStatus.IN_PROGRESS, QuestStatus.COMPLETED}
)


def get_quest_applications(quest: Quest) -> list[QuestApplication]:
    """Return all applications for a quest, using the prefetch cache when available."""
    if (
        hasattr(quest, "_prefetched_objects_cache")
        and "applications" in quest._prefetched_objects_cache
    ):
        return list(quest._prefetched_objects_cache["applications"])
    return list(quest.applications.all())


def get_accepted_application(quest: Quest) -> QuestApplication | None:
    """Return the accepted application for a quest, using the prefetch cache when available."""
    for app in get_quest_applications(quest):
        if app.status == ApplicationStatus.ACCEPTED:
            return app
    return None


def accepted_adventurer(quest: Quest) -> User | None:
    """Return the Adventurer holding the current assignment, or None."""
    app = get_accepted_application(quest)
    return app.adventurer if app is not None else None


def resolve_viewer_role(quest: Quest, viewer: User | None) -> str:
    """Return the viewer's role relative to this quest."""
    if viewer is None:
        return "viewer"
    if quest.quest_giver_id == viewer.id:
        return "quest_giver"
    app = get_accepted_application(quest)
    if app is not None and app.adventurer_id == viewer.id:
        return "accepted_adventurer"
    for a in get_quest_applications(quest):
        if a.adventurer_id == viewer.id:
            return "applicant"
    return "viewer"


def can_view_precise_location(quest: Quest, viewer: User | None) -> bool:
    """Whether the viewer is authorized to see the quest's exact coordinates.

    Granted only to the Quest Giver and the accepted Adventurer during active
    work or confirmation. A non-participant, an undecided applicant, and a
    viewer of a quest in open or applied always see fuzzy coordinates only.
    """
    if viewer is None or quest.is_deleted or quest.status in TERMINAL_STATUSES:
        return False
    if quest.status not in PRECISE_LOCATION_STATUSES:
        return False
    if viewer.id == quest.quest_giver_id:
        return True
    app = get_accepted_application(quest)
    return app is not None and app.adventurer_id == viewer.id


def serialize_quest_location(quest: Quest, viewer: User | None) -> dict[str, Any]:
    """Serialize the location block with viewer-appropriate precision.

    Produces one of three shapes:
    - `precision: none` when the quest is terminal, deleted, or purged.
    - `precision: precise` with `point: {latitude, longitude}` for authorized participants.
    - `precision: fuzzy` with `center: {latitude, longitude}` and `radius_m: 500` for everyone else.
    """
    location = getattr(quest, "location", None)
    if (
        location is None
        or location.is_purged
        or quest.is_deleted
        or quest.status in TERMINAL_STATUSES
    ):
        return {
            "precision": "none",
            "point": None,
            "center": None,
            "label": location.label if location else "",
        }

    if can_view_precise_location(quest, viewer) and location.precise_point is not None:
        return {
            "precision": "precise",
            "point": {
                "latitude": round(location.precise_point.y, 6),
                "longitude": round(location.precise_point.x, 6),
            },
            "label": location.label,
        }

    if location.fuzzy_area is not None:
        centroid = location.fuzzy_area.centroid
        return {
            "precision": "fuzzy",
            "center": {
                "latitude": round(centroid.y, 6),
                "longitude": round(centroid.x, 6),
            },
            "radius_m": FUZZY_RADIUS_M,
            "label": location.label,
        }

    return {
        "precision": "none",
        "point": None,
        "center": None,
        "label": location.label,
    }
