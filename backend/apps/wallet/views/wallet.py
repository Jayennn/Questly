"""The caller's balance and statement."""

from typing import Any, cast

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.wallet.serializers import wallet_payload
from apps.wallet.services import read_statement, read_wallet
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def index(request: Request) -> Response:
    """The caller's balance, derived from the ledger."""
    try:
        balance = read_wallet(request.user)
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
        statement = read_statement(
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
