"""Push-device registration over HTTP (E-50, E-51).

Rate limited, because registration writes a row and is reachable by any signed-in
account. The limit is generous — a real client registers once per launch — and
keyed on the authenticated user, which is what `ScopedRateThrottle` does.
"""

from typing import Any, cast

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.notifications import services
from apps.notifications.serializers import device_payload
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse
from config.throttling import throttled


@throttled("device", methods=("POST",))
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def register(request: Request) -> Response:
    """E-50: register this device for the caller.

    A token already registered to another account is reassigned to the caller —
    the device changed hands — which is what stops one account's notifications
    reaching another (contract §16.6).
    """
    try:
        device = services.register_device(
            request.user, cast(dict[str, Any], request.data)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Device registered",
        data=device_payload(device),
        status_code=status.HTTP_201_CREATED,
    )


@throttled("device", methods=("DELETE",))
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def remove(request: Request, expo_push_token: str) -> Response:
    """E-51: forget one device. `204`, because there is nothing to return."""
    try:
        services.remove_device(request.user, expo_push_token)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return Response(status=status.HTTP_204_NO_CONTENT)
