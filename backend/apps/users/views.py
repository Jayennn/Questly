from typing import Any, cast

from django.contrib.auth.hashers import check_password
from django.db import transaction
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from apps.users.enums import AccountStatus
from config.responses import errorResponse, successResponse

from .models import User
from .serializers import LoginSerializer, RegisterSerializer, UserSerializer


@api_view(["GET"])
def index(request: Request) -> Response:
    users = User.objects.all()
    serializer = UserSerializer(users, many=True)
    return successResponse(
        message="Users retrieved successfully",
        data=serializer.data,
    )


@api_view(["POST"])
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
        data=UserSerializer(user).data,
    )
