import uuid
from typing import Any, cast

from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.users.permissions import IsAdmin
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse
from config.throttling import throttled

from . import reading, services
from .serializers import ChatQuery, RemovalInput, SendInput


@never_cache
@throttled("chat", methods=("POST",))
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def chat(request: Request, quest_id: uuid.UUID) -> Response:
    try:
        if request.method == "POST":
            body = SendInput(data=request.data)
            body.is_valid(raise_exception=True)
            result = services.send(
                request.user, quest_id, cast(dict[str, Any], body.validated_data)
            )
            return successResponse(message="Message sent", data=result, status_code=201)
        query = ChatQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        page = reading.read_chat(
            request.user, quest_id, cast(dict[str, Any], query.validated_data)
        )
        return successResponse(message="Chat retrieved", data=page)
    except ServiceError as exc:
        return serviceErrorResponse(exc)


@never_cache
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def history(request: Request, quest_id: uuid.UUID) -> Response:
    try:
        return successResponse(
            message="Closed conversations", data=reading.history(request.user, quest_id)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)


@api_view(["DELETE"])
@permission_classes([IsAdmin])
def remove(request: Request, message_id: uuid.UUID) -> Response:
    body = RemovalInput(data=request.data)
    body.is_valid(raise_exception=True)
    data = cast(dict[str, Any], body.validated_data)
    try:
        result = services.remove(
            request.user, message_id, data["reason"], data.get("report_id")
        )
        return successResponse(message="Message removed", data=result)
    except ServiceError as exc:
        return serviceErrorResponse(exc)
