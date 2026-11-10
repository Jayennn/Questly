import uuid
from typing import Any, cast

from django.contrib.auth.hashers import check_password
from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken, Token

from apps.users.enums import AccountStatus, VerificationStatus
from apps.users.tokens import is_token_revoked, issue_tokens, revoke_token
from config.responses import errorResponse, successResponse

from .models import User
from .serializers import (
    LoginSerializer,
    ProfileSerializer,
    ProfileUpdateSerializer,
    PublicProfileSerializer,
    RegisterSerializer,
)


@api_view(["GET", "PUT", "PATCH"])
@permission_classes([IsAuthenticated])
def me(request: Request) -> Response:
    """Read or update the caller's own profile."""
    if request.method == "GET":
        return successResponse(
            message="Profile retrieved successfully",
            data=ProfileSerializer(request.user).data,
        )

    payload = cast(dict[str, Any], request.data)
    serializer = ProfileUpdateSerializer(
        request.user,
        data=payload,
        partial=request.method == "PATCH",
    )

    if not serializer.is_valid():
        return errorResponse(
            message="Profile update failed",
            errors=serializer.errors,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    validated = cast(dict[str, Any], serializer.validated_data)
    phone_number = validated.get("phone_number")
    if phone_number is not None and User.objects.filter(
        phone_number=phone_number
    ).exclude(pk=request.user.pk).exists():
        return errorResponse(
            message="Phone number is already registered",
            errors={"phone_number": ["is already registered"]},
            status_code=status.HTTP_409_CONFLICT,
        )

    with transaction.atomic():
        serializer.save()

    return successResponse(
        message="Profile updated successfully",
        data=ProfileSerializer(request.user).data,
    )


class UserPagination(PageNumberPagination):
    """Page-number pagination with a bounded page size.

    A default is required: without ``page_size`` DRF returns ``None`` from
    ``paginate_queryset`` and every request would silently be unpaginated.
    """

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def index(request: Request) -> Response:
    """List accounts, paginated, with optional filters.

    Exposes contact details, so it is authenticated-only and paginated. Filters
    exist because the useful questions ("which accounts are verified?", "which
    are banned?") are otherwise answered by paging through everything.
    """
    queryset = User.objects.all().order_by("created_at", "id")

    filters = cast(Any, request.query_params)
    verification_status = filters.get("verification_status")
    account_status = filters.get("account_status")
    search = filters.get("search")

    # An unrecognised value would otherwise filter to nothing and look like
    # "no such account" rather than "no such status".
    if verification_status and verification_status not in VerificationStatus.values:
        return errorResponse(
            message="Unknown verification_status",
            errors={
                "verification_status": [f"must be one of {VerificationStatus.values}"]
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if account_status and account_status not in AccountStatus.values:
        return errorResponse(
            message="Unknown account_status",
            errors={"account_status": [f"must be one of {AccountStatus.values}"]},
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if verification_status:
        queryset = queryset.filter(verification_status=verification_status)
    if account_status:
        queryset = queryset.filter(account_status=account_status)
    if search:
        queryset = queryset.filter(
            Q(username__icontains=search) | Q(email__icontains=search)
        )

    paginator = UserPagination()
    page = paginator.paginate_queryset(queryset, request)

    return successResponse(
        message="Users retrieved successfully",
        data={
            "count": paginator.page.paginator.count,
            "page": paginator.page.number,
            # The effective size, not the configured default: a request may
            # have overridden it, and the two must not disagree with the rows.
            "page_size": paginator.page.paginator.per_page,
            "results": ProfileSerializer(page, many=True).data,
        },
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def public_profile(request: Request, user_id: uuid.UUID) -> Response:
    """Another account's public profile, used by applicant lists and reports."""
    if user_id == request.user.id:
        return errorResponse(
            message="Use the profile endpoint for your own account",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    user = User.objects.filter(id=user_id).first()
    if user is None:
        return errorResponse(
            message="User not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    return successResponse(
        message="Profile retrieved successfully",
        data=PublicProfileSerializer(user).data,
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
        data=ProfileSerializer(user).data,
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
            "user": ProfileSerializer(user).data,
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
