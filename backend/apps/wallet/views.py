"""HTTP surface for the wallet."""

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
from apps.wallet.serializers import (
    bank_account_payload,
    top_up_payload,
    wallet_payload,
    withdrawal_payload,
)
from apps.wallet.services import xendit
from config.errors import ServiceError
from config.responses import (
    errorResponse,
    serviceErrorResponse,
    successResponse,
)
from config.throttling import throttled


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def index(request: Request) -> Response:
    """The caller's balance, derived from the ledger."""
    try:
        balance = services.read_wallet(request.user)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Wallet retrieved successfully",
        data=wallet_payload(balance),
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def transactions(request: Request) -> Response:
    """The caller's ledger statement, newest first."""
    try:
        statement = services.read_statement(
            request.user, cast(dict[str, Any], request.query_params)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Statement retrieved successfully",
        data={
            "count": statement.total,
            "page": statement.page,
            "page_size": statement.page_size,
            "results": [
                {
                    "seq": row.seq,
                    "transaction_id": str(row.transaction_id),
                    "event_type": row.event_type,
                    "direction": row.direction,
                    "amount": str(row.amount),
                    "signed_amount": str(row.signed_amount),
                    "balance_after": str(row.balance_after),
                    "created_at": row.created_at,
                }
                for row in statement.rows
            ],
        },
    )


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
        top_up = services.read_top_up(request.user, top_up_id)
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
        return errorResponse("Not found", status_code=status.HTTP_404_NOT_FOUND)

    try:
        top_up = services.simulate_payment(request.user, top_up_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Payment simulated; waiting for the gateway to settle it",
        data=top_up_payload(top_up),
    )


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def bank_accounts(request: Request) -> Response:
    """The caller's saved destinations, and the way to add one.

    One path for the collection, because there is no such thing as reading a
    single saved account: a picker needs all of them, and nothing needs one.
    """
    if request.method == "POST":
        try:
            account = services.add_bank_account(
                request.user, cast(dict[str, Any], request.data)
            )
        except ServiceError as exc:
            return serviceErrorResponse(exc)

        return successResponse(
            message="Bank account saved",
            data=bank_account_payload(account),
            status_code=status.HTTP_201_CREATED,
        )

    try:
        accounts = services.list_bank_accounts(request.user)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Bank accounts retrieved successfully",
        data={"results": [bank_account_payload(row) for row in accounts]},
    )


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def bank_account_detail(request: Request, account_id: uuid.UUID) -> Response:
    """Remove a saved destination.

    Allowed even while a payout is in flight, because the payout does not depend
    on this row: its destination was copied when it was created.
    """
    try:
        deleted_id = services.delete_bank_account(request.user, account_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Bank account removed",
        data={"id": str(deleted_id)},
    )


@throttled("withdrawal")
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_withdrawal(request: Request) -> Response:
    """Send money to a saved bank account.

    Reserves the funds and asks the gateway, in that order: a payout requested
    before the money was committed would let the same rupiah be spent twice.

    The body is `amount` plus `bank_account_id` — never an inline destination. A
    destination the user saved, and had checked once, cannot be mistyped in a
    hurry, and the id makes it obvious which of their accounts the money leaves
    from.
    """
    try:
        withdrawal = services.request_withdrawal(
            request.user, cast(dict[str, Any], request.data)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Withdrawal requested",
        data=withdrawal_payload(withdrawal),
        status_code=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def withdrawal_detail(request: Request, withdrawal_id: uuid.UUID) -> Response:
    """The status of one withdrawal, for the app to poll."""
    try:
        withdrawal = services.read_withdrawal(request.user, withdrawal_id)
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
        return errorResponse("Not found", status_code=status.HTTP_404_NOT_FOUND)

    succeed = str(cast(dict[str, Any], request.data).get("outcome", "succeed")).lower()
    if succeed not in ("succeed", "fail"):
        return errorResponse(
            "outcome must be 'succeed' or 'fail'",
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
