"""Saved bank accounts: the collection, and removing one."""

import uuid
from typing import Any, cast

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.wallet import services
from apps.wallet.selectors import get_user_bank_accounts
from apps.wallet.serializers import (
    bank_account_payload,
    bank_directory_payload,
)
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse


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
        accounts = get_user_bank_accounts(request.user)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Bank accounts retrieved successfully",
        data={"results": [bank_account_payload(row) for row in accounts]},
    )


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def bank_account_default(request: Request, account_id: uuid.UUID) -> Response:
    """Name one saved destination the default.

    The withdrawal screen starts from this account. The request itself still
    names its destination by id — a default is a starting point the user can
    change, never a decision the API makes on its own.
    """
    # `is_default: false` is the switch's off position. Anything else — an
    # absent body, `true`, a client that sends the field by the account's
    # name — means "make this one the default", which is the action the path
    # names.
    requested = request.data
    is_default = not (
        isinstance(requested, dict) and requested.get("is_default") is False
    )

    try:
        account = services.set_default_bank_account(
            request.user, account_id, is_default=is_default
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Default bank account updated",
        data=bank_account_payload(account),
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


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def banks(request: Request) -> Response:
    """The banks the platform can pay out to, as the picker renders them.

    Read straight from the same catalogue the withdrawal service validates
    against, so a bank the gateway accepts cannot be missing from the list and
    a bank the client shows cannot be one the payout would refuse.
    """
    return successResponse(
        message="Supported banks retrieved successfully",
        data={"results": bank_directory_payload()},
    )
