"""Queryset builders and PostGIS spatial filters for the Guild.

Encapsulates 2-kilometre geographic boundary queries, Guild scoping, and
privacy-safe distance measurement. Distance in the Guild is always measured
against the fuzzy area centroid rather than the precise coordinate, ensuring
the computed figure cannot be used to reconstruct the private point.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.quests.models import (
    ApplicationStatus,
    Quest,
    QuestCategory,
    QuestStatus,
)
from config.query_params import invalid_param

#: The immutable Guild search radius in kilometres.
GUILD_SEARCH_RADIUS_KM = 2.0

#: Supported scope values for quest queries.
VALID_SCOPES = frozenset({"guild", "mine", "assigned"})

#: Allowed sort orders across quest listings.
VALID_SORTS = frozenset(
    {
        "distance",
        "-distance",
        "payment_amount",
        "-payment_amount",
        "expires_at",
        "-expires_at",
        "created_at",
        "-created_at",
    }
)


def build_quest_queryset(
    *,
    caller: User,
    scope: str = "guild",
    latitude: float | None = None,
    longitude: float | None = None,
    radius_km: float | None = None,
    distance_max_km: float | None = None,
    categories: list[str] | None = None,
    payment_min: int | None = None,
    payment_max: int | None = None,
    minimum_level_max: int | None = None,
    statuses: list[str] | None = None,
    sort: str | None = None,
    now: datetime | None = None,
) -> tuple[QuerySet[Quest], dict[str, Any]]:
    """Build, filter, and order the quest queryset based on query parameters.

    Returns a tuple of (filtered_queryset, applied_filters_dict).
    Raises `ApiError("VALIDATION_ERROR", ...)` on any invalid filter combination.
    """
    moment = now or timezone.now()
    applied_filters: dict[str, Any] = {"scope": scope}

    if scope not in VALID_SCOPES:
        raise invalid_param("scope", f"Invalid scope {scope!r}.")

    if radius_km is not None and radius_km != GUILD_SEARCH_RADIUS_KM:
        raise invalid_param("radius_km", f"radius_km must equal {GUILD_SEARCH_RADIUS_KM}.")

    if distance_max_km is not None and not (0.0 <= distance_max_km <= GUILD_SEARCH_RADIUS_KM):
        raise invalid_param(
            "distance_max_km", f"distance_max_km must be between 0 and {GUILD_SEARCH_RADIUS_KM}."
        )

    if payment_min is not None and payment_max is not None and payment_min > payment_max:
        raise invalid_param("payment_min", "payment_min cannot exceed payment_max.")

    user_point: Point | None = None
    if latitude is not None and longitude is not None:
        if not (-90.0 <= latitude <= 90.0):
            raise invalid_param("latitude", "latitude must be between -90 and 90.")
        if not (-180.0 <= longitude <= 180.0):
            raise invalid_param("longitude", "longitude must be between -180 and 180.")
        user_point = Point(longitude, latitude, srid=4326)

    resolved_sort = sort or ("distance" if scope == "guild" else "-created_at")
    if resolved_sort not in VALID_SORTS:
        raise invalid_param("sort", f"Invalid sort {resolved_sort!r}.")

    if resolved_sort in ("distance", "-distance") and user_point is None:
        raise invalid_param("sort", "Coordinates are required when sorting by distance.")

    queryset = (
        Quest.objects.filter(deleted_at__isnull=True)
        .select_related("quest_giver", "location")
        .prefetch_related("applications", "applications__adventurer")
    )

    if user_point is not None:
        queryset = queryset.annotate(distance=Distance("location__fuzzy_area", user_point))

    if scope == "guild":
        if user_point is None:
            raise invalid_param("latitude", "latitude and longitude are required for scope=guild.")
        if statuses and statuses != [QuestStatus.OPEN]:
            raise invalid_param("status", "Only open quests are available in scope=guild.")
        effective_distance_km = (
            distance_max_km if distance_max_km is not None else GUILD_SEARCH_RADIUS_KM
        )
        queryset = queryset.filter(
            status=QuestStatus.OPEN,
            expires_at__gt=moment,
            location__fuzzy_area__isnull=False,
            location__fuzzy_area__distance_lte=(user_point, D(km=effective_distance_km)),
        ).exclude(quest_giver=caller)
        applied_filters["radius_km"] = GUILD_SEARCH_RADIUS_KM
        applied_filters["sort"] = resolved_sort

    elif scope == "mine":
        queryset = queryset.filter(quest_giver=caller)
        if statuses:
            queryset = queryset.filter(status__in=statuses)
        applied_filters["sort"] = resolved_sort

    elif scope == "assigned":
        queryset = queryset.filter(
            applications__adventurer=caller,
            applications__status=ApplicationStatus.ACCEPTED,
        )
        if statuses:
            queryset = queryset.filter(status__in=statuses)
        applied_filters["sort"] = resolved_sort

    if categories:
        valid_cats = set(QuestCategory.values)
        for cat in categories:
            if cat not in valid_cats:
                raise invalid_param("category", f"Invalid category {cat!r}.")
        queryset = queryset.filter(category__in=categories)
        applied_filters["category"] = categories

    if payment_min is not None:
        queryset = queryset.filter(payment_amount__gte=payment_min)
        applied_filters["payment_min"] = payment_min

    if payment_max is not None:
        queryset = queryset.filter(payment_amount__lte=payment_max)
        applied_filters["payment_max"] = payment_max

    if minimum_level_max is not None:
        queryset = queryset.filter(minimum_level__lte=minimum_level_max)
        applied_filters["minimum_level_max"] = minimum_level_max

    if resolved_sort == "distance":
        queryset = queryset.order_by("distance", "id")
    elif resolved_sort == "-distance":
        queryset = queryset.order_by("-distance", "id")
    elif resolved_sort == "payment_amount":
        queryset = queryset.order_by("payment_amount", "id")
    elif resolved_sort == "-payment_amount":
        queryset = queryset.order_by("-payment_amount", "id")
    elif resolved_sort == "expires_at":
        queryset = queryset.order_by("expires_at", "id")
    elif resolved_sort == "-expires_at":
        queryset = queryset.order_by("-expires_at", "id")
    elif resolved_sort == "created_at":
        queryset = queryset.order_by("created_at", "id")
    elif resolved_sort == "-created_at":
        queryset = queryset.order_by("-created_at", "id")

    return queryset, applied_filters
