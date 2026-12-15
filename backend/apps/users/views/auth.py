"""Registration, sessions and logout."""

from typing import Any, cast

from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.users import services
from apps.users.serializers import ProfileSerializer
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse
from config.throttling import throttled


@throttled("register")
@api_view(["POST"])
@authentication_classes([])
def register(request: Request) -> Response:
    try:
        user = services.register_user(cast(dict[str, Any], request.data))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="User registered successfully",
        data={"email": user.email, "verification_required": True},
        status_code=status.HTTP_201_CREATED,
    )


@throttled("otp-verify")
@api_view(["POST"])
@authentication_classes([])
def verify_otp(request: Request) -> Response:
    try:
        user, tokens = services.verify_email_otp(cast(dict[str, Any], request.data))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Email verified successfully",
        data={
            "user": ProfileSerializer(user).data,
            "tokens": tokens,
        },
    )


@throttled("otp-resend")
@api_view(["POST"])
@authentication_classes([])
def resend_otp(request: Request) -> Response:
    try:
        services.resend_email_otp(cast(dict[str, Any], request.data))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="If the account needs verification, a new code has been sent.",
    )


@throttled("login")
@api_view(["POST"])
@authentication_classes([])
def login(request: Request) -> Response:
    try:
        user, tokens = services.login(cast(dict[str, Any], request.data))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Login successful",
        data={
            "user": ProfileSerializer(user).data,
            "tokens": tokens,
        },
    )


@api_view(["POST"])
@authentication_classes([])
def refresh(request: Request) -> Response:
    payload = cast(dict[str, Any], request.data)

    try:
        access = services.refresh_access_token(payload.get("refresh"))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Token refreshed successfully",
        data={"access": access},
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout(request: Request) -> Response:
    payload = cast(dict[str, Any], request.data)

    try:
        services.logout(request.user, request.auth, payload.get("refresh"))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(message="Logout successful")
