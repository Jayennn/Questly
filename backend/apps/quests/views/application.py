"""Applying to a quest, the Quest Giver's decisions, and the Adventurer's exit."""

import uuid
from typing import Any, cast

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.quests import selectors, services
from apps.quests.enums import QuestStatus
from apps.quests.serializers import application_payload
from apps.users.permissions import IsAdmin
from config.errors import ErrorCode, ServiceError
from config.responses import (
    errorResponse,
    serviceErrorResponse,
    successResponse,
)

from .helpers import isoformat


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def apply_to_quest(request: Request, quest_id: uuid.UUID) -> Response:
    """Apply for a quest."""
    payload = cast(dict[str, Any], request.data)

    try:
        result = services.apply_to_quest(
            request.user, quest_id, payload.get("message", "")
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Application submitted successfully",
        data={
            "application": {
                "id": str(result.application.id),
                "status": result.application.status,
                "applied_at": result.application.applied_at.isoformat(),
            },
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
                "my_role": "applicant",
                "application_count": services.pending_application_count(result.quest),
            },
        },
        status_code=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def applicants(request: Request, quest_id: uuid.UUID) -> Response:
    """List the applicants of a quest. Quest Giver only."""
    try:
        result = selectors.list_applicants(request.user, quest_id, request.query_params)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Applicants retrieved successfully",
        data={
            "results": [
                application_payload(row, include_moderation_state=True)
                for row in result.applications
            ],
            "pending_decision": result.pending_decision,
        },
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def approve(request: Request, quest_id: uuid.UUID) -> Response:
    """Accept one applicant and reject the rest."""
    application_id, error = _decision_target(request)
    if error is not None:
        return error

    try:
        result = services.approve_application(
            request.user, quest_id, cast(uuid.UUID, application_id)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Applicant approved successfully",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
            },
            "application": {
                "id": str(result.application.id),
                "status": result.application.status,
                "decided_at": isoformat(result.application.decided_at),
            },
            "rejected_application_count": result.decided_count,
        },
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def reject(request: Request, quest_id: uuid.UUID) -> Response:
    """Reject one applicant."""
    application_id, error = _decision_target(request)
    if error is not None:
        return error

    try:
        result = services.reject_application(
            request.user, quest_id, cast(uuid.UUID, application_id)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Applicant rejected successfully",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
                "reopened": result.quest.status == QuestStatus.OPEN,
            },
            "application": {
                "id": str(result.application.id),
                "status": result.application.status,
                "decided_at": isoformat(result.application.decided_at),
            },
            "remaining_applications": result.decided_count,
        },
    )


def _decision_target(request: Request) -> tuple[uuid.UUID | None, Response | None]:
    """Read and validate `application_id` from an approve/reject body."""
    payload = cast(dict[str, Any], request.data)
    raw = payload.get("application_id")

    if not isinstance(raw, str) or not raw:
        return None, errorResponse(
            code=ErrorCode.VALIDATION_ERROR,
            message="application_id is required",
            details={"application_id": ["is required"]},
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        return uuid.UUID(raw), None
    except ValueError:
        return None, errorResponse(
            code=ErrorCode.VALIDATION_ERROR,
            message="application_id is malformed",
            details={"application_id": ["must be a UUID"]},
            status_code=status.HTTP_400_BAD_REQUEST,
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def withdraw(request: Request, quest_id: uuid.UUID) -> Response:
    """Give up an assignment the caller was accepted for (E-30).

    The quest reopens, so the Quest Giver is not punished for an Adventurer who
    changed their mind — but the withdrawal counts against the Adventurer's
    completion rate, which is what makes accepting a quest mean anything.

    No conversation block: chat does not exist in this build, so there is nothing
    to close. The precise location is revoked implicitly, because it is only
    served while the quest is `accepted` or `in_progress`.
    """
    payload = cast(dict[str, Any], request.data)

    try:
        result = services.withdraw_assignment(
            request.user, quest_id, payload.get("reason", "")
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    state = result.gamification
    application = result.application
    if application is None:
        # Unreachable: `withdraw_assignment` either raises or closes an
        # assignment, so it always carries one. The branch exists so the type is
        # narrowed here rather than every caller asserting.
        return errorResponse(
            code=ErrorCode.APPLICATION_NOT_FOUND,
            message="Assignment not found",
            status_code=status.HTTP_409_CONFLICT,
        )

    gamification_payload = (
        {
            "trust_score": str(state.trust.score),
            "completion_rate": str(state.trust.completion_rate),
            "level": state.level,
            "xp": state.experience,
        }
        if state is not None
        else None
    )

    return successResponse(
        message="Application cancelled" if state is None else "Assignment cancelled",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
                "reopened": result.quest.status == QuestStatus.OPEN,
            },
            "application": {
                "id": str(application.id),
                "status": application.status,
                "decided_at": isoformat(application.decided_at),
            },
            "gamification": gamification_payload,
        },
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def reassign(request: Request, quest_id: uuid.UUID) -> Response:
    """Undo an accidental acceptance within the 15-minute grace period (max 1x)."""
    try:
        result = services.reassign_applicant(request.user, quest_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Applicant unassigned; quest reopened for selection",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
                "reassign_count": result.quest.reassign_count,
            },
            "application": {
                "id": str(result.application.id),
                "status": result.application.status,
                "decided_at": isoformat(result.application.decided_at),
            },
            "restored_applications": result.decided_count,
        },
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def release_suspended_assignee(request: Request, quest_id: uuid.UUID) -> Response:
    """Release a suspended Adventurer and reopen the quest to `open` (Quest Giver)."""
    try:
        result = services.release_suspended_assignee(
            request.user, quest_id, as_admin=False
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Suspended assignee released; quest reopened",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
            },
            "application": {
                "id": str(result.application.id),
                "status": result.application.status,
                "decided_at": isoformat(result.application.decided_at),
            },
            "resolved_reports": result.decided_count,
        },
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdmin])
def admin_release_suspended_assignee(request: Request, quest_id: uuid.UUID) -> Response:
    """Admin quick action: release a suspended Adventurer and reopen the quest."""
    try:
        result = services.release_suspended_assignee(
            request.user, quest_id, as_admin=True
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Suspended assignee released by administrator; quest reopened",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
            },
            "application": {
                "id": str(result.application.id),
                "status": result.application.status,
                "decided_at": isoformat(result.application.decided_at),
            },
            "resolved_reports": result.decided_count,
        },
    )
