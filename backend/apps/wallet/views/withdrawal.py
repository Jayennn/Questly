"""Withdrawals: requesting a payout, reading it, and the gateway's callback."""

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

from apps.wallet import selectors, services
from apps.wallet.selectors import get_withdrawal
from apps.wallet.serializers import withdrawal_payload
from apps.wallet.services import xendit
from config.errors import ErrorCode, ServiceError
from config.responses import errorResponse, serviceErrorResponse, successResponse
from config.throttling import throttled


@throttled("withdrawal", methods=("POST",))
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def withdrawals(request: Request) -> Response:
    """The caller's withdrawals: list them, or request one.

    `POST` sends money to a saved bank account. It reserves the funds and asks
    the gateway, in that order: a payout requested before the money was committed
    would let the same rupiah be spent twice.

    The body is `amount` plus `bank_account_id` — never an inline destination. A
    destination the user saved, and had checked once, cannot be mistyped in a
    hurry, and the id makes it obvious which of their accounts the money leaves
    from.

    `201` for a withdrawal this call created, `200` when an identical one is
    already in flight and is being returned instead. The second case is a retry:
    the client never learned whether its first request worked, and answering with
    the row it already has is what stops a second payout being requested.

    `GET` is the same collection, newest first, scoped to the caller in the
    queryset. It carries no `state_history` and no reconciliation metadata: this
    build records neither, and a synthesised history would be a claim about when
    the gateway answered that nothing stored can support.

    The rate limit covers `POST` only. Requesting a payout calls the gateway and
    costs money; reading the list is a query a client makes every time the screen
    opens, and spending a 10-per-hour budget on it would lock a user out of
    seeing their own money.
    """
    if request.method == "GET":
        try:
            page = selectors.list_withdrawals(
                request.user, cast(dict[str, Any], request.query_params)
            )
        except ServiceError as exc:
            return serviceErrorResponse(exc)

        return successResponse(
            message="Withdrawals retrieved successfully",
            data={
                "count": page.count,
                "page": page.page,
                "page_size": page.page_size,
                "total_pages": page.total_pages,
                "results": [withdrawal_payload(row) for row in page.results],
            },
        )

    try:
        withdrawal, created = services.request_withdrawal(
            request.user, cast(dict[str, Any], request.data)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Withdrawal requested" if created else "Withdrawal already in flight",
        data=withdrawal_payload(withdrawal),
        status_code=(status.HTTP_201_CREATED if created else status.HTTP_200_OK),
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def withdrawal_detail(request: Request, withdrawal_id: uuid.UUID) -> Response:
    """The status of one withdrawal, for the app to poll."""
    try:
        withdrawal = get_withdrawal(request.user, withdrawal_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Withdrawal retrieved successfully",
        data=withdrawal_payload(withdrawal),
    )


@throttled("webhook")
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def withdrawal_webhook(request: Request) -> Response:
    """The gateway's payout callback: the only path that settles a withdrawal.

    Unauthenticated by design — the caller is Xendit, which has no account here —
    and verified by the same shared token the payment callback uses.
    """
    try:
        xendit.verify_callback(cast(Any, request.headers))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    try:
        withdrawal = services.apply_withdrawal_callback(
            cast(dict[str, Any], request.data)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Callback accepted",
        data={"id": str(withdrawal.id), "status": withdrawal.status},
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def simulate_withdrawal(request: Request, withdrawal_id: uuid.UUID) -> Response:
    """Finish a withdrawal without a real payout. Sandbox only.

    404 rather than 403 in live mode: the route does not exist as a capability
    there, and a client should not be able to discover a money-moving endpoint by
    probing it.
    """
    if settings.XENDIT_MODE != "test":
        return errorResponse(
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="Not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    succeed = str(cast(dict[str, Any], request.data).get("outcome", "succeed")).lower()
    if succeed not in ("succeed", "fail"):
        return errorResponse(
            code=ErrorCode.VALIDATION_ERROR,
            message="outcome must be 'succeed' or 'fail'",
            details={"outcome": ["must be 'succeed' or 'fail'"]},
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        withdrawal = services.simulate_payout(
            request.user, withdrawal_id, succeed=succeed == "succeed"
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Payout simulated",
        data=withdrawal_payload(withdrawal),
    )
