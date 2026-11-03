"""OpenAPI documentation extensions for accounts and authentication views.

Provides schema annotations for registration, authentication, token refresh,
session revocation, profile management, and administrative identity review.
"""

from __future__ import annotations

from drf_spectacular.extensions import OpenApiViewExtension
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
    inline_serializer,
)
from rest_framework import serializers
from rest_framework.views import APIView

from apps.accounts.serializers import (
    LoginSerializer,
    LogoutSerializer,
    ProfileUpdateSerializer,
    PublicProfileSerializer,
    RefreshSerializer,
    RegisterSerializer,
    UserSerializer,
    VerificationRejectionSerializer,
    WalletSerializer,
)
from apps.accounts.verification_review import QUEUE_SORTS, QUEUE_STATUSES
from config.openapi import PAGE_PAGINATION_PARAMETERS, STANDARD_ERROR_RESPONSES


class RegisterViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for user account registration."""

    target_class = "apps.accounts.views.RegisterView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="auth_register",
                summary="Register new user account",
                description=(
                    "Register a new user account with phone number, full name, and "
                    "password, creating an associated wallet."
                ),
                request=RegisterSerializer,
                responses={
                    201: inline_serializer(
                        "RegisterResponse",
                        fields={
                            "user": UserSerializer(),
                            "wallet": WalletSerializer(),
                            "access_token": serializers.CharField(),
                            "refresh_token": serializers.CharField(),
                            "token_type": serializers.CharField(),
                            "expires_in": serializers.IntegerField(),
                        },
                    ),
                    **STANDARD_ERROR_RESPONSES,
                },
                auth=[],
            )
        )(Decorated)


class LoginViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for user authentication."""

    target_class = "apps.accounts.views.LoginView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="auth_login",
                summary="Authenticate with phone or email",
                description=(
                    "Authenticate using phone number or email and password, returning "
                    "JWT access and refresh tokens."
                ),
                request=LoginSerializer,
                responses={
                    200: inline_serializer(
                        "LoginResponse",
                        fields={
                            "user": UserSerializer(required=False),
                            "admin": serializers.DictField(required=False),
                            "wallet_available_balance": serializers.IntegerField(required=False),
                            "wallet_ledger_range": serializers.DictField(required=False),
                            "access_token": serializers.CharField(),
                            "refresh_token": serializers.CharField(),
                            "token_type": serializers.CharField(),
                            "expires_in": serializers.IntegerField(),
                        },
                    ),
                    **STANDARD_ERROR_RESPONSES,
                },
                auth=[],
            )
        )(Decorated)


class RefreshViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for JWT access token refresh."""

    target_class = "apps.accounts.views.RefreshView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="auth_refresh",
                summary="Refresh access token",
                description="Obtain a fresh access token using a valid refresh token.",
                request=RefreshSerializer,
                responses={
                    200: inline_serializer(
                        "TokenRefreshResponse",
                        fields={
                            "access_token": serializers.CharField(),
                            "refresh_token": serializers.CharField(),
                            "token_type": serializers.CharField(),
                            "expires_in": serializers.IntegerField(),
                        },
                    ),
                    **STANDARD_ERROR_RESPONSES,
                },
                auth=[],
            )
        )(Decorated)


class LogoutViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for session token revocation."""

    target_class = "apps.accounts.views.LogoutView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="auth_logout",
                summary="Revoke session tokens",
                description=(
                    "Revoke the current refresh token or all active sessions for the "
                    "authenticated account."
                ),
                request=LogoutSerializer,
                responses={
                    204: OpenApiResponse(
                        description="Session or refresh token successfully revoked."
                    ),
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class MeViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for current user profile operations."""

    target_class = "apps.accounts.views.MeView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="users_me_retrieve",
                summary="Retrieve current profile",
                description="Retrieve the authenticated user's profile and gamification summary.",
                responses={
                    200: UserSerializer,
                    **STANDARD_ERROR_RESPONSES,
                },
            ),
            put=extend_schema(
                operation_id="users_me_update",
                summary="Update current profile",
                description="Update profile fields for the authenticated user.",
                request=ProfileUpdateSerializer,
                responses={
                    200: UserSerializer,
                    **STANDARD_ERROR_RESPONSES,
                },
            ),
        )(Decorated)


class PublicProfileViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for public user profile retrieval."""

    target_class = "apps.accounts.views.PublicProfileView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="users_retrieve_public_profile",
                summary="Retrieve public profile",
                description="Retrieve another user's public profile and gamification summary.",
                parameters=[
                    OpenApiParameter(
                        name="user_id",
                        type=str,
                        location=OpenApiParameter.PATH,
                        description="Public user identifier.",
                    ),
                ],
                responses={
                    200: PublicProfileSerializer,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class MyVerificationViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for checking verification status."""

    target_class = "apps.accounts.views.MyVerificationView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="users_my_verification",
                summary="Retrieve verification status",
                description=(
                    "Retrieve the authenticated user's identity verification state and history."
                ),
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class VerificationQueueViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for the administrative verification review queue."""

    target_class = "apps.accounts.views.VerificationQueueView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="admin_verifications_list",
                summary="List verification queue",
                description=(
                    "Retrieve the paginated queue of submitted identity verifications for "
                    "administrative review."
                ),
                parameters=[
                    OpenApiParameter(
                        name="status",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=list(QUEUE_STATUSES),
                        description="Filter submissions by verification review status.",
                    ),
                    OpenApiParameter(
                        name="claimed",
                        type=bool,
                        location=OpenApiParameter.QUERY,
                        description="Filter submissions by whether they are actively claimed.",
                    ),
                    OpenApiParameter(
                        name="submitted_from",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        description=(
                            "Filter submissions created on or after this ISO 8601 timestamp."
                        ),
                    ),
                    OpenApiParameter(
                        name="submitted_to",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        description=(
                            "Filter submissions created on or before this ISO 8601 timestamp."
                        ),
                    ),
                    OpenApiParameter(
                        name="sort",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=list(QUEUE_SORTS),
                        description="Queue ordering field and direction.",
                    ),
                    *PAGE_PAGINATION_PARAMETERS,
                ],
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class VerificationClaimViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for claiming an identity verification for review."""

    target_class = "apps.accounts.views.VerificationClaimView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="admin_verifications_claim",
                summary="Claim verification for review",
                description=(
                    "Take or renew an administrative review claim on a pending "
                    "identity verification."
                ),
                parameters=[
                    OpenApiParameter(
                        name="verification_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique verification identifier.",
                    ),
                ],
                request=None,
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class VerificationApproveViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for approving an identity verification submission."""

    target_class = "apps.accounts.views.VerificationApproveView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="admin_verifications_approve",
                summary="Approve identity verification",
                description=(
                    "Record administrative approval for a claimed identity verification submission."
                ),
                parameters=[
                    OpenApiParameter(
                        name="verification_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique verification identifier.",
                    ),
                ],
                request=None,
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class VerificationRejectViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for rejecting an identity verification submission."""

    target_class = "apps.accounts.views.VerificationRejectView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="admin_verifications_reject",
                summary="Reject identity verification",
                description=(
                    "Record administrative rejection for a claimed identity verification "
                    "submission with a reason."
                ),
                parameters=[
                    OpenApiParameter(
                        name="verification_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique verification identifier.",
                    ),
                ],
                request=VerificationRejectionSerializer,
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)
