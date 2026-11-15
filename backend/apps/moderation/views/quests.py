"""Quest moderation: the reported quests queue, and the one-quest resource."""

import uuid
from typing import Any, cast

from rest_framework.decorators import api_view, permission_classes
from rest_framework.request import Request
from rest_framework.response import Response

from apps.moderation import selectors, services
from apps.users.permissions import IsAdmin
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse


@api_view(["GET"])
@permission_classes([IsAdmin])
def reported_quests(request: Request) -> Response:
    """E-54: quests with live reports, grouped."""
    try:
        page = selectors.list_reported_quests(
            cast(dict[str, Any], request.query_params)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Reported quests retrieved successfully",
        data=page,
    )


@api_view(["GET", "DELETE"])
@permission_classes([IsAdmin])
def quest_moderation(request: Request, quest_id: uuid.UUID) -> Response:
    """E-55 and E-56 on one path, because the contract puts them on one path.

    A read and a delete are different operations but the same resource, and
    splitting them across `/quests/{id}` and `/quests/{id}/delete` would be a
    second convention for no gain — the collection already documents `/cancel/`
    for the Quest Giver's own action, which is a different verb on the same noun.
    """
    if request.method == "DELETE":
        try:
            data = services.delete_quest(
                request.user, quest_id, cast(dict[str, Any], request.data)
            )
        except ServiceError as exc:
            return serviceErrorResponse(exc)
        return successResponse(message="Quest deleted", data=data)

    try:
        data = services.read_quest_for_moderation(quest_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(message="Quest retrieved for moderation", data=data)
