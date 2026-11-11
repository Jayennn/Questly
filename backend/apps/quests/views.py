import uuid
from typing import Any, cast

from django.db.models import Count, QuerySet
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.quests import services
from apps.quests.enums import ApplicationStatus, QuestCategory, QuestStatus
from apps.quests.geo import haversine_km
from apps.quests.models import Quest, QuestApplication
from apps.quests.serializers import (
    QuestCreateSerializer,
    application_payload,
    quest_payload,
)
from apps.users.enums import VerificationStatus
from config.responses import errorResponse, successResponse

# The search radius is fixed by the product: 2 km, not a client choice.
GUILD_RADIUS_KM = 2.0
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

MAX_APPLICATION_MESSAGE = 300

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


def _parse_float(
    raw: Any,
    field: str,
    errors: dict[str, list[str]],
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float | None:
    """Parse an optional float query parameter, recording a per-field error."""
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


def _parse_int(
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


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def index(request: Request) -> Response:
    """List quests, or publish one."""
    if request.method == "POST":
        return _publish(request)
    return _browse(request)


def _publish(request: Request) -> Response:
    # Publishing is a money-moving capability in the product, so it is gated on
    # verification even though escrow does not exist yet: the gate is the rule,
    # not an artefact of the payment implementation.
    if request.user.verification_status != VerificationStatus.VERIFIED:
        return errorResponse(
            message="Only verified accounts can publish a quest",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    serializer = QuestCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return errorResponse(
            message="Quest validation failed",
            errors=serializer.errors,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    quest = cast(Quest, serializer.save(quest_giver=request.user))

    return successResponse(
        message="Quest published successfully",
        data=quest_payload(quest, request.user.id),
        status_code=status.HTTP_201_CREATED,
    )


def _browse(request: Request) -> Response:
    params = cast(Any, request.query_params)
    errors: dict[str, list[str]] = {}

    scope = params.get("scope") or "guild"
    if scope not in {"guild", "mine", "assigned"}:
        errors["scope"] = ["must be one of guild, mine, assigned"]
    elif scope == "assigned":
        # Assignments arrive with applications; until then this scope has no
        # meaning, and answering "no results" would look like an empty inbox.
        errors["scope"] = ["assigned is not available until quest applications exist"]

    latitude = _parse_float(
        params.get("latitude"), "latitude", errors, minimum=-90, maximum=90
    )
    longitude = _parse_float(
        params.get("longitude"), "longitude", errors, minimum=-180, maximum=180
    )
    radius_km = _parse_float(params.get("radius_km"), "radius_km", errors)
    distance_max_km = _parse_float(
        params.get("distance_max_km"), "distance_max_km", errors
    )
    payment_min = _parse_int(params.get("payment_min"), "payment_min", errors)
    payment_max = _parse_int(params.get("payment_max"), "payment_max", errors)
    minimum_level_max = _parse_int(
        params.get("minimum_level_max"), "minimum_level_max", errors
    )
    page = _parse_int(params.get("page"), "page", errors, minimum=1) or 1
    page_size = (
        _parse_int(
            params.get("page_size"),
            "page_size",
            errors,
            minimum=1,
            maximum=MAX_PAGE_SIZE,
        )
        or DEFAULT_PAGE_SIZE
    )

    # The radius is a product constant, not a preference. Accepting any other
    # value would make the 2 km boundary untestable and meaningless.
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

    category_values = [c for c in (params.get("category") or "").split(",") if c]
    unknown_categories = [
        c for c in category_values if c not in QuestCategory.values
    ]
    if unknown_categories:
        errors["category"] = [f"unknown: {', '.join(sorted(unknown_categories))}"]

    requested_status = [
        s for s in (params.get("status") or "").split(",") if s
    ]
    unknown_statuses = [s for s in requested_status if s not in QuestStatus.values]
    if unknown_statuses:
        errors["status"] = [f"unknown: {', '.join(sorted(unknown_statuses))}"]

    sort = params.get("sort") or (
        "distance" if scope == "guild" else "-created_at"
    )
    if sort not in SORT_KEYS:
        errors["sort"] = [f"must be one of {sorted(SORT_KEYS)}"]
    if sort in {"distance", "-distance"} and (
        latitude is None or longitude is None
    ):
        errors["sort"] = ["distance sorting requires latitude and longitude"]

    if errors:
        return errorResponse(
            message="Invalid query parameters",
            errors=errors,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    now = timezone.now()
    queryset: QuerySet[Quest] = Quest.objects.select_related("quest_giver")

    if scope == "mine":
        queryset = queryset.filter(quest_giver=request.user)
        if requested_status:
            queryset = queryset.filter(status__in=requested_status)
    else:
        # The Guild shows only what can still be applied for: open, not expired,
        # and not the caller's own quest.
        queryset = queryset.filter(
            status=QuestStatus.OPEN,
            expires_at__gt=now,
        ).exclude(quest_giver=request.user)

    if category_values:
        queryset = queryset.filter(category__in=category_values)
    if payment_min is not None:
        queryset = queryset.filter(payment_amount__gte=payment_min)
    if payment_max is not None:
        queryset = queryset.filter(payment_amount__lte=payment_max)
    if minimum_level_max is not None:
        queryset = queryset.filter(minimum_level__lte=minimum_level_max)

    rows = list(queryset)

    # Distance is computed here rather than in the database because there is no
    # spatial index yet; the dataset is small enough that this is correct, and
    # PostGIS replaces it without changing the response shape.
    distances: dict[uuid.UUID, float] = {}
    if latitude is not None and longitude is not None:
        for quest in rows:
            distances[quest.id] = haversine_km(
                latitude,
                longitude,
                float(quest.latitude),
                float(quest.longitude),
            )
        limit = distance_max_km if distance_max_km is not None else GUILD_RADIUS_KM
        rows = [q for q in rows if distances[q.id] <= limit]

    if sort == "distance":
        rows.sort(key=lambda q: (distances[q.id], str(q.id)))
    elif sort == "-distance":
        rows.sort(key=lambda q: (-distances[q.id], str(q.id)))
    else:
        reverse = sort.startswith("-")
        field = sort.lstrip("-")
        rows.sort(key=lambda q: getattr(q, field), reverse=reverse)

    total = len(rows)
    start = (page - 1) * page_size
    window = rows[start : start + page_size]

    window_ids = [quest.id for quest in window]
    counts = dict(
        QuestApplication.objects.filter(
            quest_id__in=window_ids, status=ApplicationStatus.APPLIED
        )
        .values_list("quest_id")
        .annotate(total=Count("id"))
    )
    mine = {
        application.quest_id: application
        for application in QuestApplication.objects.filter(
            adventurer=request.user, quest_id__in=window_ids
        )
    }

    return successResponse(
        message="Quests retrieved successfully",
        data={
            "count": total,
            "page": page,
            "page_size": page_size,
            "applied_filters": {
                "scope": scope,
                "radius_km": GUILD_RADIUS_KM,
                "category": category_values,
                "sort": sort,
            },
            "results": [
                quest_payload(
                    quest,
                    request.user.id,
                    distances.get(quest.id),
                    my_application=mine.get(quest.id),
                    application_count=counts.get(quest.id, 0),
                )
                for quest in window
            ],
        },
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def detail(request: Request, quest_id: uuid.UUID) -> Response:
    """One quest, as this viewer may see it."""
    quest = (
        Quest.objects.select_related("quest_giver")
        .filter(id=quest_id)
        .first()
    )

    if quest is None:
        return errorResponse(
            message="Quest not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    my_application = QuestApplication.objects.filter(
        quest=quest, adventurer=request.user
    ).first()

    # A quest that is no longer open is visible to its owner and to anyone who
    # applied: an applicant must be able to read the quest they applied to, even
    # after the first application moved it out of the Guild. Answering 404 for
    # everyone else keeps the API from confirming that a private quest exists.
    is_participant = (
        quest.quest_giver.id == request.user.id or my_application is not None
    )
    if quest.status != QuestStatus.OPEN and not is_participant:
        return errorResponse(
            message="Quest not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    return successResponse(
        message="Quest retrieved successfully",
        data=quest_payload(
            quest,
            request.user.id,
            my_application=my_application,
            application_count=QuestApplication.objects.filter(
                quest=quest, status=ApplicationStatus.APPLIED
            ).count(),
        ),
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def apply_to_quest(request: Request, quest_id: uuid.UUID) -> Response:
    """Apply for a quest."""
    payload = cast(dict[str, Any], request.data)
    message = payload.get("message", "")

    if not isinstance(message, str):
        return errorResponse(
            message="Application validation failed",
            errors={"message": ["must be a string"]},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if len(message) > MAX_APPLICATION_MESSAGE:
        return errorResponse(
            message="Application validation failed",
            errors={
                "message": [f"must not exceed {MAX_APPLICATION_MESSAGE} characters"]
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        result = services.apply_to_quest(request.user, quest_id, message)
    except services.TransitionError as exc:
        return errorResponse(message=exc.message, status_code=exc.status_code)

    return successResponse(
        message="Application submitted successfully",
        data={
            "application": {
                "id": str(result.application.id),
                "status": result.application.status,
                "applied_at": result.application.applied_at.isoformat(),
            },
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
                "my_role": "applicant",
                "application_count": QuestApplication.objects.filter(
                    quest=result.quest, status=ApplicationStatus.APPLIED
                ).count(),
            },
        },
        status_code=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def applicants(request: Request, quest_id: uuid.UUID) -> Response:
    """List the applicants of a quest. Quest Giver only."""
    quest = Quest.objects.filter(id=quest_id).first()

    if quest is None:
        return errorResponse(
            message="Quest not found", status_code=status.HTTP_404_NOT_FOUND
        )
    if quest.quest_giver.id != request.user.id:
        return errorResponse(
            message="Only the quest giver can read the applicant list",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    params = cast(Any, request.query_params)
    queryset = QuestApplication.objects.filter(quest=quest).select_related(
        "adventurer"
    )

    statuses = [s for s in (params.get("status") or "").split(",") if s]
    if statuses:
        unknown = [s for s in statuses if s not in ApplicationStatus.values]
        if unknown:
            return errorResponse(
                message="Invalid query parameters",
                errors={"status": [f"unknown: {', '.join(sorted(unknown))}"]},
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        queryset = queryset.filter(status__in=statuses)
    else:
        # A rejected application is history, not a decision waiting to be made,
        # so it is excluded unless explicitly asked for.
        queryset = queryset.exclude(status=ApplicationStatus.REJECTED)

    errors: dict[str, list[str]] = {}
    trust_min = _parse_float(
        params.get("trust_score_min"), "trust_score_min", errors, minimum=0, maximum=100
    )
    trust_max = _parse_float(
        params.get("trust_score_max"), "trust_score_max", errors, minimum=0, maximum=100
    )
    if trust_min is not None:
        queryset = queryset.filter(adventurer__trust_score__gte=trust_min)
    if trust_max is not None:
        queryset = queryset.filter(adventurer__trust_score__lte=trust_max)

    sort = params.get("sort") or "applied_at"
    sort_map = {
        "applied_at": "applied_at",
        "-applied_at": "-applied_at",
        "-trust_score": "-adventurer__trust_score",
        "-level": "-adventurer__level",
    }
    if sort not in sort_map:
        errors["sort"] = [f"must be one of {sorted(sort_map)}"]
    if errors:
        return errorResponse(
            message="Invalid query parameters",
            errors=errors,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    rows = list(queryset.order_by(sort_map[sort], "id"))

    return successResponse(
        message="Applicants retrieved successfully",
        data={
            "results": [
                application_payload(row, include_moderation_state=True)
                for row in rows
            ],
            "pending_decision": sum(
                1 for row in rows if row.status == ApplicationStatus.APPLIED
            ),
        },
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def approve(request: Request, quest_id: uuid.UUID) -> Response:
    """Accept one applicant and reject the rest."""
    application_id, error = _decision_target(request)
    if error is not None:
        return error

    try:
        result = services.approve_application(
            request.user, quest_id, cast(uuid.UUID, application_id)
        )
    except services.TransitionError as exc:
        return errorResponse(message=exc.message, status_code=exc.status_code)

    return successResponse(
        message="Applicant approved successfully",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
            },
            "application": {
                "id": str(result.application.id),
                "status": result.application.status,
                "decided_at": (
                    result.application.decided_at.isoformat()
                    if result.application.decided_at
                    else None
                ),
            },
            "rejected_application_count": result.decided_count,
        },
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def reject(request: Request, quest_id: uuid.UUID) -> Response:
    """Reject one applicant."""
    application_id, error = _decision_target(request)
    if error is not None:
        return error

    try:
        result = services.reject_application(
            request.user, quest_id, cast(uuid.UUID, application_id)
        )
    except services.TransitionError as exc:
        return errorResponse(message=exc.message, status_code=exc.status_code)

    return successResponse(
        message="Applicant rejected successfully",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
                "reopened": result.quest.status == QuestStatus.OPEN,
            },
            "application": {
                "id": str(result.application.id),
                "status": result.application.status,
                "decided_at": (
                    result.application.decided_at.isoformat()
                    if result.application.decided_at
                    else None
                ),
            },
            "remaining_applications": result.decided_count,
        },
    )


def _decision_target(request: Request) -> tuple[uuid.UUID | None, Response | None]:
    """Read and validate `application_id` from an approve/reject body."""
    payload = cast(dict[str, Any], request.data)
    raw = payload.get("application_id")

    if not isinstance(raw, str) or not raw:
        return None, errorResponse(
            message="application_id is required",
            errors={"application_id": ["is required"]},
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        return uuid.UUID(raw), None
    except ValueError:
        return None, errorResponse(
            message="application_id is malformed",
            errors={"application_id": ["must be a UUID"]},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
