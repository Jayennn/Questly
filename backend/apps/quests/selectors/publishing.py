"""The quest listings: the Guild, the caller's own, those assigned to them, and
one quest.

Both entry points return domain objects; turning them into a response body is
the view's job. Keeping the payload out of here is what lets the same query feed
a future admin view or a scheduled job without a second copy of the filters.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from django.db.models import Count, QuerySet
from django.utils import timezone

from apps.quests.enums import (
    LIVE_APPLICATION_STATUSES,
    ApplicationStatus,
    QuestStatus,
)
from apps.quests.geo import haversine_km
from apps.quests.models import Quest, QuestApplication
from apps.users.enums import AccountStatus
from apps.users.models import User
from config.errors import ErrorCode, ServiceError

from .filters import GUILD_RADIUS_KM, QuestFilters, parse_quest_filters


@dataclass(frozen=True)
class QuestPage:
    """One page of a listing, plus the context needed to describe each row."""

    quests: list[Quest]
    total: int
    page: int
    page_size: int
    filters: QuestFilters
    distances: dict[uuid.UUID, float] = field(default_factory=dict)
    viewer_applications: dict[uuid.UUID, QuestApplication] = field(default_factory=dict)
    pending_counts: dict[uuid.UUID, int] = field(default_factory=dict)


def browse_quests(user: User, params: Mapping[str, Any]) -> QuestPage:
    """List quests for the Guild, the caller's own, or those assigned to them."""
    filters = parse_quest_filters(params)
    queryset: QuerySet[Quest] = Quest.objects.select_related("quest_giver", "tip")

    if filters.scope == "mine":
        queryset = queryset.filter(quest_giver=user)
        if filters.statuses:
            queryset = queryset.filter(status__in=filters.statuses)
    elif filters.scope == "assigned":
        # The Adventurer's half of the history: the quests whose accepted
        # application is the caller's. `accepted` is the only application status
        # a live or finished assignment keeps — it survives `in_progress`,
        # `completed` and `paid` — while a withdrawal or a timeout ends the
        # assignment and hands the quest back, so those quests are not this
        # caller's any more.
        #
        # No `distinct()`: one accepted application per quest is a database
        # constraint, so joining on it cannot repeat a row.
        queryset = queryset.filter(
            applications__adventurer=user,
            applications__status__in=LIVE_APPLICATION_STATUSES,
        )
        if filters.statuses:
            queryset = queryset.filter(status__in=filters.statuses)
    else:
        # The Guild shows only what can still be applied for: open, not expired,
        # and not the caller's own quest.
        queryset = queryset.filter(
            status=QuestStatus.OPEN,
            expires_at__gt=timezone.now(),
        ).exclude(quest_giver=user)

    if filters.categories:
        queryset = queryset.filter(category__in=filters.categories)
    if filters.payment_min is not None:
        queryset = queryset.filter(payment_amount__gte=filters.payment_min)
    if filters.payment_max is not None:
        queryset = queryset.filter(payment_amount__lte=filters.payment_max)
    if filters.minimum_level_max is not None:
        queryset = queryset.filter(minimum_level__lte=filters.minimum_level_max)

    rows = list(queryset)
    distances = _distances(filters, rows)

    if filters.has_position:
        limit = (
            filters.distance_max_km
            if filters.distance_max_km is not None
            else GUILD_RADIUS_KM
        )
        rows = [quest for quest in rows if distances[quest.id] <= limit]

    rows = _sorted(filters.sort, rows, distances)

    start = (filters.page - 1) * filters.page_size
    window = rows[start : start + filters.page_size]
    window_ids = [quest.id for quest in window]

    return QuestPage(
        quests=window,
        total=len(rows),
        page=filters.page,
        page_size=filters.page_size,
        filters=filters,
        # Empty when the caller gave no position, which is the normal case for
        # `scope=mine` and `scope=assigned`: neither has a radius to measure
        # from.
        distances={
            quest.id: distances[quest.id] for quest in window if quest.id in distances
        },
        viewer_applications=_viewer_applications(user, window_ids),
        pending_counts=_pending_counts(window_ids),
    )


def read_quest(
    user: User, quest_id: uuid.UUID
) -> tuple[Quest, QuestApplication | None]:
    """One quest and the caller's own application, if any.

    A quest that is no longer open is visible to its owner and to anyone who
    applied: an applicant must be able to read the quest they applied to, even
    after the first application moved it out of the Guild. Everyone else gets a
    refusal rather than a hint that a private quest exists.
    """
    quest = (
        Quest.objects.select_related("quest_giver", "tip").filter(id=quest_id).first()
    )
    if quest is None:
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

    application = QuestApplication.objects.filter(quest=quest, adventurer=user).first()

    is_participant = quest.quest_giver.id == user.id or application is not None
    if quest.status != QuestStatus.OPEN and not is_participant:
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

    return quest, application


def _distances(filters: QuestFilters, rows: list[Quest]) -> dict[uuid.UUID, float]:
    """Distance from the caller to each quest, when the caller gave a position.

    Computed in Python because the database image has no PostGIS extension. The
    response shape does not change when a spatial index replaces this.
    """
    if filters.latitude is None or filters.longitude is None:
        return {}
    return {
        quest.id: haversine_km(
            filters.latitude,
            filters.longitude,
            float(quest.latitude),
            float(quest.longitude),
        )
        for quest in rows
    }


def _sorted(
    sort: str,
    rows: list[Quest],
    distances: dict[uuid.UUID, float],
) -> list[Quest]:
    # Every key falls back to the id, so two rows never swap places between
    # pages of the same listing.
    if sort == "distance":
        return sorted(rows, key=lambda q: (distances[q.id], str(q.id)))
    if sort == "-distance":
        return sorted(rows, key=lambda q: (-distances[q.id], str(q.id)))

    field = sort.lstrip("-")
    return sorted(
        rows,
        key=lambda q: (getattr(q, field), str(q.id)),
        reverse=sort.startswith("-"),
    )


def _viewer_applications(
    user: User, quest_ids: list[uuid.UUID]
) -> dict[uuid.UUID, QuestApplication]:
    if not quest_ids:
        return {}
    return {
        application.quest_id: application
        for application in QuestApplication.objects.filter(
            adventurer=user, quest_id__in=quest_ids
        )
    }


def _pending_counts(quest_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not quest_ids:
        return {}
    return dict(
        QuestApplication.objects.filter(
            quest_id__in=quest_ids,
            status=ApplicationStatus.APPLIED,
            adventurer__account_status=AccountStatus.ACTIVE,
        )
        .values_list("quest_id")
        .annotate(total=Count("id"))
    )
