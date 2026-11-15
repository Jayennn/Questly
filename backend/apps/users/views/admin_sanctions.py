"""Sanctions: suspending, banning and lifting an account."""

import uuid
from typing import Any, cast

from rest_framework.decorators import api_view, permission_classes
from rest_framework.request import Request
from rest_framework.response import Response

from apps.users import services
from apps.users.permissions import IsAdmin
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse


def _sanction_payload(result: services.SanctionResult) -> dict[str, Any]:
    """The account as the acting Admin sees it after a sanction decision.

    `verification_status` is included next to `account_status` because the two are
    independent and a lift does not change the first — an Admin who restored an
    unverified account needs to see that it still cannot transact.
    """
    user = result.user
    return {
        "user": {
            "id": str(user.id),
            "username": user.username,
            "account_status": user.account_status,
            "verification_status": user.verification_status,
            "sanctioned_at": (
                user.sanctioned_at.isoformat() if user.sanctioned_at else None
            ),
            "sanction_expires_at": (
                user.sanction_expires_at.isoformat()
                if user.sanction_expires_at
                else None
            ),
        },
        "previous": {
            "account_status": result.previous_status,
            "sanctioned_at": (
                result.previous_sanctioned_at.isoformat()
                if result.previous_sanctioned_at
                else None
            ),
        },
    }


@api_view(["POST"])
@permission_classes([IsAdmin])
def suspend_user(request: Request, user_id: uuid.UUID) -> Response:
    """E-59: stop an account from transacting, reversibly."""
    try:
        result = services.suspend(
            request.user, user_id, cast(dict[str, Any], request.data)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Account suspended",
        data=_sanction_payload(result),
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def ban_user(request: Request, user_id: uuid.UUID) -> Response:
    """E-60: close the account and resolve everything other people wait on."""
    try:
        result = services.ban(request.user, user_id, cast(dict[str, Any], request.data))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    data = _sanction_payload(result)
    # Reported explicitly rather than omitted: a ban that quietly closed four
    # quests and released one assignment is a decision the Admin should see the
    # size of.
    data["resolved"] = {
        "cancelled_quests": result.cancelled_quests,
        "released_assignments": result.released_assignments,
        "closed_applications": result.closed_applications,
        # Every token stops authenticating because authentication refuses a
        # non-active account. There is no session table to count, so the count is
        # zero by construction rather than by nothing having happened.
        "sessions_revoked": 0,
    }
    return successResponse(message="Account banned", data=data)


@api_view(["POST"])
@permission_classes([IsAdmin])
def lift_sanction(request: Request, user_id: uuid.UUID) -> Response:
    """E-64: restore operating access, without verifying the account."""
    try:
        result = services.lift(
            request.user, user_id, cast(dict[str, Any], request.data)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    data = _sanction_payload(result)
    # Always 0: a lift restores the account, not the sessions. A banned user must
    # log in again, and the field exists so the response says so rather than
    # leaving it to be discovered.
    data["sessions_restored"] = 0
    return successResponse(message="Sanction lifted", data=data)
