"""Authentication and user profile views."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from typing import Any, cast

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import Token

from apps.accounts import services, verification_review
from apps.accounts.exceptions import ApiError
from apps.accounts.models import User
from apps.accounts.permissions import Capability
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
from apps.accounts.verification_review import (
    DEFAULT_QUEUE_STATUSES,
    QUEUE_SORTS,
    QUEUE_STATUSES,
    QueueFilters,
)
from apps.wallet.services import wallet_summary
from config.pagination import PageNumberPagination
from config.query_params import (
    invalid_param,
    parse_bool_param,
    parse_datetime_param,
    parse_sort_param,
    split_enum_param,
)


def _token_block(tokens: services.IssuedTokens) -> dict[str, Any]:
    """Format an issued token pair into the standard bearer token response fields."""
    return {
        "access_token": tokens.access_token,
        "refresh_token": tokens.refresh_token,
        "token_type": "Bearer",
        "expires_in": tokens.expires_in,
    }


def _caller(request: Request) -> User:
    """The authenticated account; the gate has already refused an anonymous one."""
    return cast(User, request.user)


# TODO: Enforce a rate limit of 10 requests per 15 minutes per IP + account
# identifier on POST /api/auth/login and POST /api/auth/register; mount a DRF
# throttle here alongside the per-identifier lockout in `services`. The
# per-identifier lockout in `services` is a different control and is not it.
class RegisterView(APIView):
    """Create an account, its wallet identity row, and its first session."""

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        """Validate registration input, create the account, and issue tokens."""
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        registration = services.register_user(**serializer.validated_data)
        body: dict[str, Any] = {
            "user": UserSerializer(registration.user).data,
            "wallet": WalletSerializer(registration.wallet).data,
            **_token_block(registration.tokens),
        }
        return Response(body, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    """Sign in an account, returning the response variant for its role."""

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        """Authenticate credentials and return the Admin or user sign-in payload."""
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        login = services.login_user(**serializer.validated_data)
        if login.user.is_admin:
            body: dict[str, Any] = {
                "admin": {
                    "id": str(login.user.id),
                    "full_name": login.user.full_name,
                    "role": login.user.role,
                },
                **_token_block(login.tokens),
            }
        else:
            summary = wallet_summary(login.user)
            body = {
                "user": UserSerializer(login.user).data,
                "wallet_available_balance": summary.available_balance,
                "wallet_ledger_range": asdict(summary.ledger_range),
                **_token_block(login.tokens),
            }
        return Response(body, status=status.HTTP_200_OK)


class RefreshView(APIView):
    """Rotate the refresh token, revoking the session on replay."""

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        """Rotate the presented refresh token and return a new token pair."""
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tokens = services.rotate_session(serializer.validated_data["refresh_token"])
        return Response(_token_block(tokens), status=status.HTTP_200_OK)


class LogoutView(APIView):
    """Delete the current session, or every session of the account.

    Logout is permitted for any authenticated account regardless of suspension
    status, so it declares the session capability, which the sanction gate
    never refuses. It is a session endpoint rather than a user endpoint, so an
    Admin token may call it too.
    """

    capability = Capability.SESSION
    allows_admin = True

    def post(self, request: Request) -> Response:
        """Delete the active session or all sessions for the caller's account."""
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.logout_session(
            cast(Token, request.auth),
            all_devices=serializer.validated_data["all_devices"],
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """Read or update the caller's own account profile."""

    def resolve_capability(self, request: Request) -> Capability:
        """Require read capability for GET and profile-write capability for PUT."""
        return Capability.READ if request.method == "GET" else Capability.PROFILE_WRITE

    def get(self, request: Request) -> Response:
        """Return the authenticated caller's private account profile."""
        return Response(UserSerializer(_caller(request)).data)

    def put(self, request: Request) -> Response:
        """Validate and update the caller's mutable profile fields."""
        serializer = ProfileUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.update_profile(_caller(request), **serializer.validated_data)
        return Response(UserSerializer(user).data)


class PublicProfileView(APIView):
    """Another account's public profile, never the caller's own."""

    capability = Capability.READ

    def get(self, request: Request, user_id: str) -> Response:
        """Return another participant's public profile, or 404 when unavailable."""
        try:
            account_id = uuid.UUID(user_id)
        except ValueError as exc:
            raise _profile_not_found() from exc
        user = User.objects.filter(id=account_id).first()
        if user is None or user.id == request.user.id:
            raise _profile_not_found()
        return Response(PublicProfileSerializer(user).data)


def _profile_not_found() -> ApiError:
    """A private resource answers 404 rather than confirming it exists."""
    return ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")


# --- identity verification: the owner's read and the Admin review flow -------


class MyVerificationView(APIView):
    """Read the caller's own identity verification state and history."""

    capability = Capability.READ

    def get(self, request: Request) -> Response:
        """Return the account's verification status, latest submission, and policy."""
        return Response(verification_review.status_payload(_caller(request)))


class VerificationQueueView(APIView):
    """List identity submissions for review, without their documents."""

    requires_admin = True
    allows_admin = True
    capability = Capability.READ

    def get(self, request: Request) -> Response:
        """Return one page of the review queue for the calling Admin."""
        filters = QueueFilters(
            statuses=split_enum_param(request, "status", QUEUE_STATUSES) or DEFAULT_QUEUE_STATUSES,
            claimed=parse_bool_param(request, "claimed"),
            submitted_from=parse_datetime_param(request, "submitted_from"),
            submitted_to=parse_datetime_param(request, "submitted_to"),
            sort=parse_sort_param(request, "sort", QUEUE_SORTS, "submitted_at"),
        )
        if (
            filters.submitted_from is not None
            and filters.submitted_to is not None
            and filters.submitted_from > filters.submitted_to
        ):
            raise invalid_param("submitted_from", "must not be after submitted_to")

        admin = _caller(request)
        queryset = verification_review.queue_submissions(filters, admin=admin)
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        rows = verification_review.serialize_queue_rows(page, admin=admin)
        return paginator.get_paginated_response(rows)


class VerificationClaimView(APIView):
    """Take the review claim that authorises one Admin to judge a submission."""

    requires_admin = True
    allows_admin = True
    capability = Capability.WRITE

    def post(self, request: Request, verification_id: str) -> Response:
        """Claim an undecided submission, or renew the caller's own claim."""
        claim = verification_review.claim_submission(
            admin=_caller(request), verification_id=verification_id
        )
        return Response(verification_review.serialize_claim(claim))


class VerificationApproveView(APIView):
    """Approve a claimed submission and open transaction access for the account."""

    requires_admin = True
    allows_admin = True
    capability = Capability.WRITE

    def post(self, request: Request, verification_id: str) -> Response:
        """Record an approval; the sanction state of the account is untouched."""
        decision = verification_review.approve_submission(
            admin=_caller(request), verification_id=verification_id
        )
        return Response(verification_review.serialize_decision(decision))


class VerificationRejectView(APIView):
    """Reject a claimed submission, recording the reason shown to the account."""

    requires_admin = True
    allows_admin = True
    capability = Capability.WRITE

    def post(self, request: Request, verification_id: str) -> Response:
        """Validate the reason, then record the rejection."""
        serializer = VerificationRejectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = verification_review.reject_submission(
            admin=_caller(request),
            verification_id=verification_id,
            reason=serializer.validated_data["rejection_reason"],
        )
        return Response(verification_review.serialize_decision(decision))
