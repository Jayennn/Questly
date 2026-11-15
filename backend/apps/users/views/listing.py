"""The account listing."""

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.users import services
from apps.users.serializers import PublicProfileSerializer
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def index(request: Request) -> Response:
    """List accounts, paginated, with optional filters."""
    try:
        page = services.list_accounts(request.query_params)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Users retrieved successfully",
        data={
            "count": page.total,
            "page": page.page,
            "page_size": page.page_size,
            # `PublicProfileSerializer`, not `ProfileSerializer`: the list is
            # reachable by any authenticated account, and the full shape carries
            # email and phone number. Serialising the whole table that way made
            # every logged-in user able to harvest every other user's contacts
            # by paging through it.
            "results": PublicProfileSerializer(page.users, many=True).data,
        },
    )
