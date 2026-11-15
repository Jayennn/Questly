"""HTTP surface for ratings."""

import uuid
from typing import Any, cast

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.ratings import services
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def submit(request: Request, quest_id: uuid.UUID) -> Response:
    """Rate the counterparty on a paid quest."""
    try:
        result = services.submit(
            request.user, quest_id, cast(dict[str, Any], request.data)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Rating submitted",
        data={
            "rating": {
                "id": str(result.rating.id),
                "score": result.rating.score,
                "review": result.rating.review,
                "created_at": result.rating.created_at.isoformat(),
            },
            # Both scores are returned because the change is the point: a
            # client that only showed the new one would make the number look
            # like it had always been there.
            "reviewee": {
                "id": str(result.reviewee.id),
                "trust_score_before": str(result.trust_before),
                "trust_score_after": str(result.state.trust.score),
                "rating_average": str(result.state.trust.rating_average),
                "completion_rate": str(result.state.trust.completion_rate),
            },
            "window": {
                "closes_at": result.window.closes_at.isoformat(),
                "rating_submitted": True,
            },
        },
        status_code=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def read(request: Request, quest_id: uuid.UUID) -> Response:
    """The ratings on one quest, oldest first."""
    try:
        data = services.read(request.user, quest_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Ratings retrieved successfully",
        data=data,
    )
