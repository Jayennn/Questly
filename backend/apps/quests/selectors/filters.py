"""Query-parameter parsing for the quest listings.

Parsing lives apart from the query itself because a bad parameter is a domain
refusal, not an HTTP accident: the view should not have to know that
`radius_km` is fixed at 2 km or that distance sorting needs a position.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from apps.quests.enums import QuestCategory, QuestStatus
from config.errors import ErrorCode, ServiceError

# The search radius is fixed by the product: 2 km, not a client choice.
GUILD_RADIUS_KM = 2.0
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

SCOPES = ("guild", "mine")

SORT_KEYS = {
    "payment_amount",
    "-payment_amount",
    "expires_at",
    "-expires_at",
    "created_at",
    "-created_at",
    "distance",
    "-distance",
}


@dataclass(frozen=True)
class QuestFilters:
    scope: str
    latitude: float | None
    longitude: float | None
    radius_km: float
    distance_max_km: float | None
    categories: list[str] = field(default_factory=list)
    statuses: list[str] = field(default_factory=list)
    payment_min: int | None = None
    payment_max: int | None = None
    minimum_level_max: int | None = None
    sort: str = "-created_at"
    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE

    @property
    def has_position(self) -> bool:
        return self.latitude is not None and self.longitude is not None


def _float(
    raw: Any,
    field: str,
    errors: dict[str, list[str]],
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        errors[field] = ["must be a number"]
        return None
    if minimum is not None and value < minimum:
        errors[field] = [f"must be at least {minimum}"]
        return None
    if maximum is not None and value > maximum:
        errors[field] = [f"must be at most {maximum}"]
        return None
    return value


def _int(
    raw: Any,
    field: str,
    errors: dict[str, list[str]],
    *,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        errors[field] = ["must be an integer"]
        return None
    if minimum is not None and value < minimum:
        errors[field] = [f"must be at least {minimum}"]
        return None
    if maximum is not None and value > maximum:
        errors[field] = [f"must be at most {maximum}"]
        return None
    return value


def _csv(raw: Any) -> list[str]:
    return [part for part in (raw or "").split(",") if part]


def parse_quest_filters(params: Mapping[str, Any]) -> QuestFilters:
    """Validate the listing parameters, or refuse the whole request.

    Every failure is collected before raising, so a client fixes the form in one
    pass rather than discovering one bad field per round trip.
    """
    errors: dict[str, list[str]] = {}

    scope = params.get("scope") or "guild"
    if scope == "assigned":
        # Deliberately absent rather than silently empty: an empty inbox and an
        # unimplemented feature must not look the same to a client.
        errors["scope"] = ["assigned is not available until assignments exist"]
    elif scope not in SCOPES:
        errors["scope"] = [f"must be one of {', '.join(SCOPES)}"]

    latitude = _float(
        params.get("latitude"), "latitude", errors, minimum=-90, maximum=90
    )
    longitude = _float(
        params.get("longitude"), "longitude", errors, minimum=-180, maximum=180
    )
    radius_km = _float(params.get("radius_km"), "radius_km", errors)
    distance_max_km = _float(params.get("distance_max_km"), "distance_max_km", errors)
    payment_min = _int(params.get("payment_min"), "payment_min", errors)
    payment_max = _int(params.get("payment_max"), "payment_max", errors)
    minimum_level_max = _int(
        params.get("minimum_level_max"), "minimum_level_max", errors
    )
    page = _int(params.get("page"), "page", errors, minimum=1) or 1
    page_size = (
        _int(
            params.get("page_size"),
            "page_size",
            errors,
            minimum=1,
            maximum=MAX_PAGE_SIZE,
        )
        or DEFAULT_PAGE_SIZE
    )

    # The radius is a product constant, not a preference: accepting another
    # value would make the 2 km boundary untestable.
    if radius_km is not None and radius_km != GUILD_RADIUS_KM:
        errors["radius_km"] = [f"must equal {GUILD_RADIUS_KM:g}"]
    if distance_max_km is not None and distance_max_km > GUILD_RADIUS_KM:
        errors["distance_max_km"] = [f"must be at most {GUILD_RADIUS_KM:g}"]
    if (
        payment_min is not None
        and payment_max is not None
        and payment_min > payment_max
    ):
        errors["payment_min"] = ["must not exceed payment_max"]

    if scope == "guild" and (latitude is None or longitude is None):
        errors["latitude"] = ["required for scope=guild"]
        errors["longitude"] = ["required for scope=guild"]

    categories = _csv(params.get("category"))
    unknown_categories = [c for c in categories if c not in QuestCategory.values]
    if unknown_categories:
        errors["category"] = [f"unknown: {', '.join(sorted(unknown_categories))}"]

    statuses = _csv(params.get("status"))
    unknown_statuses = [s for s in statuses if s not in QuestStatus.values]
    if unknown_statuses:
        errors["status"] = [f"unknown: {', '.join(sorted(unknown_statuses))}"]

    sort = params.get("sort") or ("distance" if scope == "guild" else "-created_at")
    if sort not in SORT_KEYS:
        errors["sort"] = [f"must be one of {sorted(SORT_KEYS)}"]
    if sort in {"distance", "-distance"} and (latitude is None or longitude is None):
        errors["sort"] = ["distance sorting requires latitude and longitude"]

    if errors:
        raise ServiceError(
            "Invalid query parameters",
            400,
            errors,
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )

    return QuestFilters(
        scope=scope,
        latitude=latitude,
        longitude=longitude,
        radius_km=GUILD_RADIUS_KM,
        distance_max_km=distance_max_km,
        categories=categories,
        statuses=statuses,
        payment_min=payment_min,
        payment_max=payment_max,
        minimum_level_max=minimum_level_max,
        sort=sort,
        page=page,
        page_size=page_size,
    )
