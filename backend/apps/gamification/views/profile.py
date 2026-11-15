"""The caller's own profile."""

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.gamification import services
from config.responses import successResponse


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request: Request) -> Response:
    """The caller's gamification profile, recomputed from stored events."""
    return successResponse(
        message="Gamification profile retrieved successfully",
        data=services.profile(request.user),
    )
