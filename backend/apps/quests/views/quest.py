"""Listing, publishing and reading quests, and the lifecycle transitions."""

import uuid
from typing import Any, cast

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.quests import selectors, services
from apps.quests.serializers import (
    confirmation_deadline,
    money,
    quest_payload,
)
from config.errors import ServiceError
from config.responses import (
    serviceErrorResponse,
    successResponse,
)

from .helpers import isoformat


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
        page = selectors.browse_quests(request.user, request.query_params)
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
        quest, application = selectors.read_quest(request.user, quest_id)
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
                "started_at": isoformat(result.quest.started_at),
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
                "completed_at": isoformat(result.quest.completed_at),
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
                "paid_at": isoformat(result.quest.paid_at),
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
                "cancelled_at": isoformat(result.quest.cancelled_at),
            },
            "closed_applications": result.closed_applications,
        },
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def revision(request: Request, quest_id: uuid.UUID) -> Response:
    """EC-17: Request evidence revision from the Adventurer (max 2x per quest)."""
    payload = cast(dict[str, Any], request.data)

    try:
        result = services.request_revision(
            request.user, quest_id, payload.get("reason", "")
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Revision requested",
        data={
            "quest": {
                "id": str(result.quest.id),
                "status": result.quest.status,
                "revision_count": result.quest.revision_count,
                "revision_note": result.quest.revision_note,
            },
        },
    )
