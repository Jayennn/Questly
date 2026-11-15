"""Top-ups: opening an invoice, reading it, and the gateway's callback."""

import uuid
from typing import Any, cast

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.wallet import services
from apps.wallet.selectors import get_top_up
from apps.wallet.serializers import top_up_payload
from apps.wallet.services import xendit
from config.errors import ErrorCode, ServiceError
from config.responses import errorResponse, serviceErrorResponse, successResponse
from config.throttling import throttled


@throttled("top-up")
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_top_up(request: Request) -> Response:
    """Open an invoice for a top-up and hand back the page to pay on."""
    payload = cast(dict[str, Any], request.data)
    try:
        top_up = services.create_top_up(request.user, payload.get("amount"))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Top-up created",
        data=top_up_payload(top_up),
        status_code=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def top_up_detail(request: Request, top_up_id: uuid.UUID) -> Response:
    """The status of one top-up, for the app to poll after payment."""
    try:
        top_up = get_top_up(request.user, top_up_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Top-up retrieved successfully",
        data=top_up_payload(top_up),
    )


@throttled("webhook")
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def top_up_webhook(request: Request) -> Response:
    """The gateway's callback: the only path that credits a top-up.

    Deliberately unauthenticated — the caller is Xendit, which has no account
    here — and verified by the shared token instead. That token is the whole
    security of this endpoint: without it, anyone who can name an invoice could
    credit any wallet.

    Always answers 2xx for a verified callback it does not act on, because a
    non-2xx triggers six retries of a message we will never handle differently.
    """
    try:
        # DRF types `headers` as an opaque class; it is a mapping at runtime.
        xendit.verify_callback(cast(Any, request.headers))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    try:
        top_up = services.apply_callback(cast(dict[str, Any], request.data))
    except ServiceError as exc:
        # An unknown invoice is worth a 404 to the gateway's log but not a retry
        # storm: it will not become known on the second attempt.
        return serviceErrorResponse(exc)

    return successResponse(
        message="Callback accepted",
        data={"id": str(top_up.id), "status": top_up.status},
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def simulate_top_up(request: Request, top_up_id: uuid.UUID) -> Response:
    """Pay a top-up without money moving. Sandbox only.

    A 404 rather than a 403 in live mode: the route does not exist as a capability
    there, and a client should not be able to discover a money-creating endpoint
    by probing it.
    """
    if settings.XENDIT_MODE != "test":
        return errorResponse(
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="Not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    try:
        top_up = services.simulate_payment(request.user, top_up_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Payment simulated; waiting for the gateway to settle it",
        data=top_up_payload(top_up),
    )
