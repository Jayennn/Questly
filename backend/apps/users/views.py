from typing import Any, cast

from django.contrib.auth.hashers import check_password
from django.db import transaction
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken, Token

from apps.users.enums import AccountStatus
from apps.users.tokens import is_token_revoked, issue_tokens, revoke_token
from config.responses import errorResponse, successResponse

from .models import User
from .serializers import LoginSerializer, RegisterSerializer, UserSerializer


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def index(request: Request) -> Response:
    users = User.objects.all()
    serializer = UserSerializer(users, many=True)
    return successResponse(
        message="Users retrieved successfully",
        data=serializer.data,
    )


@api_view(["POST"])
@authentication_classes([])
def register(request: Request) -> Response:
    serializer = RegisterSerializer(data=request.data)
    if not serializer.is_valid():
        return errorResponse(
            message="User registration failed",
            errors=serializer.errors,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():
        user = serializer.save()

    return successResponse(
        message="User registered successfully",
        data=UserSerializer(user).data,
        status_code=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@authentication_classes([])
def login(request: Request) -> Response:
    serializer = LoginSerializer(data=request.data)
    if not serializer.is_valid():
        return errorResponse(
            message="Invalid request body",
            errors=serializer.errors,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    validated_data = cast(dict[str, Any], serializer.validated_data)
    email = str(validated_data["email"]).strip()
    password = str(validated_data["password"])

    user = User.objects.filter(email__iexact=email).first()

    if user is None or not check_password(password, user.password):
        return errorResponse(
            message="Invalid credentials",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if user.account_status == AccountStatus.SUSPENDED:
        return errorResponse(
            message="Account is suspended. Please contact support.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if user.account_status == AccountStatus.BANNED:
        return errorResponse(
            message="Account has been banned.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    return successResponse(
        message="Login successful",
        data={
            "user": UserSerializer(user).data,
            "tokens": issue_tokens(user),
        },
    )

@api_view(["POST"])
@authentication_classes([])
def refresh(request: Request) -> Response:
    payload = cast(dict[str, Any], request.data)
    raw_token = payload.get("refresh")

    if not isinstance(raw_token, str) or not raw_token:
        return errorResponse(
            message="Refresh token is required",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        refresh_token = RefreshToken(cast(Any, raw_token))
    except TokenError:
        return errorResponse(
            message="Refresh token is invalid or expired",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if is_token_revoked(refresh_token):
        return errorResponse(
            message="Refresh token has been revoked",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user = User.objects.filter(id=refresh_token.get("user_id")).first()
    if user is None or user.account_status != AccountStatus.ACTIVE:
        return errorResponse(
            message="Refresh token is invalid or expired",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    return successResponse(
        message="Token refreshed successfully",
        data={"access": str(refresh_token.access_token)},
    )

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout(request: Request) -> Response:
    payload = cast(dict[str, Any], request.data)
    raw_refresh = payload.get("refresh")

    if not isinstance(raw_refresh, str) or not raw_refresh:
        return errorResponse(
            message="Refresh token is required",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        refresh_token = RefreshToken(cast(Any, raw_refresh))
    except TokenError:
        return errorResponse(
            message="Refresh token is invalid or expired",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if refresh_token.get("user_id") != str(request.user.id):
        return errorResponse(
            message="Refresh token does not belong to this user",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    revoke_token(cast(Token, request.auth))
    revoke_token(refresh_token)

    return successResponse(message="Logout successful")
