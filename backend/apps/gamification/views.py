"""HTTP surface for XP, level, Trust Score, and the leaderboard."""

from typing import Any, cast

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.gamification import services
from config.responses import errorResponse, successResponse

PERIODS = ("weekly", "monthly")
MAX_LIMIT = 100
DEFAULT_LIMIT = 20


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request: Request) -> Response:
    """The caller's gamification profile, recomputed from stored events."""
    return successResponse(
        message="Gamification profile retrieved successfully",
        data=services.profile(request.user),
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def leaderboard(request: Request) -> Response:
    """The current week's or month's top earners."""
    params = cast(dict[str, Any], request.query_params)

    period = str(params.get("period") or "weekly")
    if period not in PERIODS:
        return errorResponse(
            message="Unknown period",
            errors={"period": [f"must be one of {list(PERIODS)}"]},
        )

    # `metric` exists so a future metric does not change the shape. Only `xp` is
    # implemented, and an unimplemented one is refused rather than silently
    # answered with XP numbers under a different name.
    metric = str(params.get("metric") or "xp")
    if metric != "xp":
        return errorResponse(
            message="Unsupported metric",
            errors={"metric": ["only 'xp' is available"]},
        )

    raw_limit = params.get("limit")
    try:
        limit = int(raw_limit) if raw_limit is not None else DEFAULT_LIMIT
    except (TypeError, ValueError):
        return errorResponse(
            message="Invalid limit", errors={"limit": ["must be an integer"]}
        )
    if not 1 <= limit <= MAX_LIMIT:
        return errorResponse(
            message="Invalid limit",
            errors={"limit": [f"must be between 1 and {MAX_LIMIT}"]},
        )

    return successResponse(
        message="Leaderboard retrieved successfully",
        data=services.leaderboard(period, limit),
    )
