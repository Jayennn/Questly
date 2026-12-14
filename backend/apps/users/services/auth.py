"""Registration, login, token refresh, and logout.

The rules that decide whether a caller may authenticate belong here rather than
in the view: a login attempt is a domain question ("is this account allowed to
operate?"), not an HTTP one.
"""

from collections.abc import Mapping
from typing import Any, cast

from django.contrib.auth.hashers import check_password
from django.db import IntegrityError, transaction
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken, Token

from apps.users.enums import AccountStatus
from apps.users.models import User
from apps.users.serializers import LoginSerializer, RegisterSerializer
from apps.users.tokens import is_token_revoked, issue_tokens, revoke_token
from config.errors import ErrorCode, ServiceError


def register_user(data: Mapping[str, Any]) -> User:
    """Create an account.

    Registration deliberately issues no tokens: the client logs in afterwards,
    which keeps one code path responsible for creating a session.
    """
    serializer = RegisterSerializer(data=data)
    if not serializer.is_valid():
        raise ServiceError(
            "User registration failed",
            400,
            cast(Any, serializer.errors),
            code=ErrorCode.VALIDATION_ERROR,
        )

    validated = cast(dict[str, Any], serializer.validated_data)
    try:
        with transaction.atomic():
            return cast(User, serializer.save())
    except IntegrityError as exc:
        # The uniqueness checks and the INSERT are not one statement, so two
        # registrations racing for the same identifier both pass validation and
        # the second lands on a constraint. That is the same refusal a duplicate
        # gets, not a 500 — and it names the field that actually collided.
        conflicts = {
            field: ["is already taken"]
            for field, lookup, value in (
                ("username", "username__iexact", validated.get("username")),
                # `iexact`, because the serializer normalises to lowercase and a
                # row stored before that rule existed may still be mixed case.
                ("email", "email__iexact", validated.get("email")),
                ("phone_number", "phone_number", validated.get("phone_number")),
            )
            if value and User.objects.filter(**{lookup: value}).exists()
        }
        if not conflicts:
            raise
        raise ServiceError(
            "User registration failed",
            400,
            cast(Any, conflicts),
            code=ErrorCode.VALIDATION_ERROR,
        ) from exc


def login(data: Mapping[str, Any]) -> tuple[User, dict[str, str]]:
    """Authenticate and issue a token pair."""
    serializer = LoginSerializer(data=data)
    if not serializer.is_valid():
        raise ServiceError(
            "Invalid request body",
            400,
            cast(Any, serializer.errors),
            code=ErrorCode.VALIDATION_ERROR,
        )

    validated = cast(dict[str, Any], serializer.validated_data)
    user = _authenticate(
        str(validated["email"]).strip(),
        str(validated["password"]),
    )
    return user, issue_tokens(user)


def refresh_access_token(raw: Any) -> str:
    """Exchange a refresh token for a fresh access token."""
    token = _read_refresh_token(raw)

    if is_token_revoked(token):
        raise ServiceError(
            "Refresh token has been revoked", 401, code=ErrorCode.REFRESH_TOKEN_REVOKED
        )

    user = User.objects.filter(id=token.get("user_id")).first()
    if user is None or user.account_status != AccountStatus.ACTIVE:
        raise ServiceError(
            "Refresh token is invalid or expired",
            401,
            code=ErrorCode.REFRESH_TOKEN_INVALID,
        )

    return str(token.access_token)


def logout(user: User, access_token: Any, raw_refresh: Any) -> None:
    """Revoke the presented access and refresh tokens.

    Both are required: revoking the access token alone would leave the refresh
    token able to mint new ones, which is a half-finished logout.
    """
    token = _read_refresh_token(raw_refresh)

    if token.get("user_id") != str(user.id):
        raise ServiceError(
            "Refresh token does not belong to this user",
            403,
            code=ErrorCode.REFRESH_TOKEN_WRONG_USER,
        )

    revoke_token(cast(Token, access_token))
    revoke_token(token)


def _authenticate(email: str, password: str) -> User:
    user = User.objects.filter(email__iexact=email).first()

    if user is None or not check_password(password, user.password):
        # One message for both cases, so the endpoint cannot be used to discover
        # which email addresses are registered.
        raise ServiceError(
            "Invalid credentials", 401, code=ErrorCode.INVALID_CREDENTIALS
        )

    if user.account_status == AccountStatus.SUSPENDED:
        raise ServiceError(
            "Account is suspended. Please contact support.",
            403,
            code=ErrorCode.ACCOUNT_SUSPENDED,
        )

    if user.account_status == AccountStatus.BANNED:
        raise ServiceError(
            "Account has been banned.", 403, code=ErrorCode.ACCOUNT_BANNED
        )

    if user.account_status == AccountStatus.DEACTIVATED:
        # Closed by its owner. Distinct from a sanction: there is no support
        # conversation to reopen it, and the account row still exists only
        # because the history it owns does.
        raise ServiceError(
            "Account is deactivated.", 403, code=ErrorCode.ACCOUNT_DEACTIVATED
        )

    return user


def _read_refresh_token(raw: Any) -> RefreshToken:
    if not isinstance(raw, str) or not raw:
        raise ServiceError(
            "Refresh token is required", 400, code=ErrorCode.REFRESH_TOKEN_REQUIRED
        )

    try:
        return RefreshToken(cast(Any, raw))
    except TokenError:
        raise ServiceError(
            "Refresh token is invalid or expired",
            401,
            code=ErrorCode.REFRESH_TOKEN_INVALID,
        ) from None
