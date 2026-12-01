"""The account listing an Admin reads.

`listing.index` serves the public shape to any authenticated account. This one is
`IsAdmin` and serves the moderation shape, because an operator needs the status a
row is filtered by — and widening the public serializer to supply it would hand
every logged-in user every other account's moderation state.

The query itself is not duplicated: `services.list_accounts` already owns the
filters, the closed vocabularies and the pagination, so the two listings can only
differ in what they serialise.
"""

from typing import Any, cast

from rest_framework.decorators import api_view, permission_classes
from rest_framework.request import Request
from rest_framework.response import Response

from apps.users import services
from apps.users.permissions import IsAdmin
from apps.users.serializers import AdminAccountSerializer
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse


@api_view(["GET"])
@permission_classes([IsAdmin])
def admin_index(request: Request) -> Response:
    """E-57's other half: every account, filterable, for an operator."""
    try:
        page = services.list_accounts(cast(dict[str, Any], request.query_params))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Accounts retrieved successfully",
        data={
            "count": page.total,
            "page": page.page,
            "page_size": page.page_size,
            # Same envelope as every other admin listing, so the console's
            # pagination control does not need a per-screen special case.
            "total_pages": page.total_pages,
            "results": AdminAccountSerializer(page.users, many=True).data,
        },
    )
