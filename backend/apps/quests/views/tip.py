import uuid
from typing import Any, cast

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.quests.serializers.tip import TipInput
from apps.quests.services.tips import send_tip
from config.errors import ErrorCode, ServiceError
from config.responses import serviceErrorResponse, successResponse


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def tip(request: Request, quest_id: uuid.UUID) -> Response:
    body = TipInput(data=request.data)
    if not body.is_valid():
        return serviceErrorResponse(
            ServiceError(
                "Invalid tip",
                400,
                cast(dict[str, Any], body.errors),
                code=ErrorCode.VALIDATION_ERROR,
            )
        )
    data = cast(dict[str, Any], body.validated_data)
    try:
        receipt = send_tip(
            request.user,
            quest_id,
            key=request.headers.get("Idempotency-Key", ""),
            amount=data["amount"],
            note=data["note"],
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)
    return successResponse(
        message="Tip sent",
        data={
            "quest_id": str(quest_id),
            "amount": receipt.amount,
            "note": receipt.note,
            "created_at": receipt.created_at.isoformat(),
        },
    )
