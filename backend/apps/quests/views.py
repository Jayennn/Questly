"""HTTP surface for quests.

Every handler here does the same three things: read the request, call one
service function, and turn the result into the response envelope. Rules live in
`apps.quests.services`, so nothing in this module decides whether an operation
is allowed.
"""

import uuid
from typing import Any, cast

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.quests import services
from apps.quests.enums import QuestStatus
from apps.quests.serializers import (
    application_payload,
    confirmation_deadline,
    money,
    quest_payload,
)
from config.errors import ServiceError
from config.responses import (
    errorResponse,
    serviceErrorResponse,
    successResponse,
)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def index(request: Request) -> Response:
    """List quests, or publish one."""
    if request.method == "POST":
        return _publish(request)
    return _browse(request)


def _publish(request: Request) -> Response:
    try:
        quest = services.publish_quest(request.user, cast(dict[str, Any], request.data))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Quest published successfully",
        data=quest_payload(quest, request.user.id),
        status_code=status.HTTP_201_CREATED,
    )


def _browse(request: Request) -> Response:
    try:
        page = services.browse_quests(request.user, request.query_params)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Quests retrieved successfully",
        data={
            "count": page.total,
            "page": page.page,
            "page_size": page.page_size,
            "applied_filters": {
                "scope": page.filters.scope,
                "radius_km": page.filters.radius_km,
                "category": page.filters.categories,
                "sort": page.filters.sort,
            },
            "results": [
                quest_payload(
                    quest,
                    request.user.id,
                    page.distances.get(quest.id),
                    my_application=page.viewer_applications.get(quest.id),
                    application_count=page.pending_counts.get(quest.id, 0),
                )
                for quest in page.quests
            ],
        },
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def detail(request: Request, quest_id: uuid.UUID) -> Response:
    """One quest, as this viewer may see it."""
    try:
        quest, application = services.read_quest(request.user, quest_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Quest retrieved successfully",
        data=quest_payload(
            quest,
            request.user.id,
            my_application=application,
            application_count=services.pending_application_count(quest),
        ),
    )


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
        result = services.list_applicants(request.user, quest_id, request.query_params)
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
                "decided_at": _isoformat(result.application.decided_at),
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
                "decided_at": _isoformat(result.application.decided_at),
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
            message="application_id is required",
            errors={"application_id": ["is required"]},
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        return uuid.UUID(raw), None
    except ValueError:
        return None, errorResponse(
            message="application_id is malformed",
            errors={"application_id": ["must be a UUID"]},
            status_code=status.HTTP_400_BAD_REQUEST,
        )


def _isoformat(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def start(request: Request, quest_id: uuid.UUID) -> Response:
    """Start work on an accepted quest."""
    try:
        result = services.start_work(request.user, quest_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Work started",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
                "started_at": _isoformat(result.quest.started_at),
            }
        },
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def complete(request: Request, quest_id: uuid.UUID) -> Response:
    """Mark the work done.

    There is no evidence upload in this build: the contract reaches `completed`
    through a moderated photo, and neither private storage nor image moderation
    exists yet. The Adventurer states the work is done instead.

    The response carries `confirmation_deadline` beside the quest, so a client
    learns when the platform will confirm on the Quest Giver's behalf without a
    second read or a hard-coded 24 hours.
    """
    try:
        result = services.complete_work(request.user, quest_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Work marked complete",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
                "completed_at": _isoformat(result.quest.completed_at),
            },
            "confirmation_deadline": confirmation_deadline(result.quest),
        },
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def confirm(request: Request, quest_id: uuid.UUID) -> Response:
    """Accept the completed work, release escrow, and award XP.

    The response carries what moved, not just the status: a client that had to
    make three more calls to learn the payout split and whether the Adventurer
    levelled up would show the Quest Giver a quest that silently became `paid`
    with no explanation of what it cost.
    """
    try:
        result = services.confirm_completion(request.user, quest_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    release = result.payout
    state = result.gamification
    return successResponse(
        message="Quest confirmed",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
                "paid_at": _isoformat(result.quest.paid_at),
            },
            "payout": {
                "payment_amount": result.quest.payment_amount,
                "platform_commission": money(release.commission),
                "adventurer_net": money(release.net),
                "escrow_status": "released",
            },
            "gamification": {
                "adventurer_xp": state.experience,
                "adventurer_level": state.level,
                "trust_score": str(state.trust.score),
                "completion_rate": str(state.trust.completion_rate),
            },
        },
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def cancel(request: Request, quest_id: uuid.UUID) -> Response:
    """Cancel a quest nobody has been accepted for."""
    payload = cast(dict[str, Any], request.data)

    try:
        result = services.cancel_quest(
            request.user, quest_id, payload.get("reason", "")
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Quest cancelled",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
                "cancelled_at": _isoformat(result.quest.cancelled_at),
            },
            "closed_applications": result.closed_applications,
        },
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
            "Assignment not found", status_code=status.HTTP_409_CONFLICT
        )

    return successResponse(
        message="Assignment cancelled",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
                "reopened": result.quest.status == QuestStatus.OPEN,
            },
            "application": {
                "id": str(application.id),
                "status": application.status,
                "decided_at": _isoformat(application.decided_at),
            },
            "gamification": {
                "trust_score": str(state.trust.score),
                "completion_rate": str(state.trust.completion_rate),
                "level": state.level,
                "xp": state.experience,
            },
        },
    )
