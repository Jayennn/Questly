"""Registration, login, token refresh, and logout.

The rules that decide whether a caller may authenticate belong here rather than
in the view: a login attempt is a domain question ("is this account allowed to
operate?"), not an HTTP one.
"""

from collections.abc import Mapping
from typing import Any, cast

from django.contrib.auth.hashers import check_password, make_password
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken, Token

from apps.users.enums import AccountStatus
from apps.users.models import User
from apps.users.serializers import (
    LoginSerializer,
    RegisterSerializer,
    ResendOTPSerializer,
    VerifyOTPSerializer,
)
from apps.users.services.email_otp import (
    cooldown_active,
    issue_otp,
    verify_otp_code,
)
from apps.users.tokens import is_token_revoked, issue_tokens, revoke_token
from config.errors import ErrorCode, ServiceError


def register_user(data: Mapping[str, Any]) -> User:
    """Create an account — or revive an abandoned signup on the same details.

    A signup whose OTP never arrived is a half-written row, not a customer. If
    the caller comes back with the same address, that row is *theirs*: its
    username, phone and password are replaced with what this request carries and
    a fresh code is sent. A caller with a *new* address who reuses a name or
    number a stale row holds gets the stale row deleted — a claim nobody
    verified is not worth blocking a second attempt over.

    A verified account is the opposite: its email, username and phone are
    taken, full stop. The serializer refuses any of the three before anything
    is deleted, so a takeover attempt can never clear a real customer's
    identifiers.

    Registration deliberately issues no tokens: the client confirms the emailed
    code at verify-otp, which keeps one code path responsible for starting a
    session.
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
    with transaction.atomic():
        _delete_conflicting_stale(validated)
        revived = User.objects.filter(
            email__iexact=str(validated.get("email", "")),
            is_email_verified=False,
        ).first()
        if revived is not None:
            # The same person finishing what they started: the submitted
            # credentials replace whatever the abandoned attempt held.
            revived.username = str(validated.get("username", revived.username))
            revived.phone_number = str(
                validated.get("phone_number", revived.phone_number)
            )
            # `User` is a plain model, not `AbstractBaseUser`: hash by hand.
            revived.password = make_password(str(validated.get("password", "")))
            revived.save(
                update_fields=["username", "phone_number", "password", "updated_at"]
            )
            user = revived
        else:
            try:
                user = cast(User, serializer.save())
            except IntegrityError as exc:
                # The uniqueness checks and the INSERT are not one statement, so
                # two registrations racing for the same identifier both pass
                # validation and the second lands on a constraint. That is the
                # same refusal a duplicate gets, not a 500 — and it names the
                # field that actually collided.
                conflicts = {
                    field: ["is already taken"]
                    for field, lookup, value in (
                        ("username", "username__iexact", validated.get("username")),
                        # `iexact`, because the serializer normalises to lowercase
                        # and a row stored before that rule existed may still be
                        # mixed case.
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

    # Sent after the account row commits, so a mail failure cannot roll back a
    # registration the user would then have to retry. A re-registration inside
    # the resend window renews nothing — the code already in that inbox is still
    # valid — so the cooldown gate covers both paths with one rule.
    if not cooldown_active(user.email):
        issue_otp(user.email)
    return user


def _delete_conflicting_stale(validated: Mapping[str, Any]) -> None:
    """Remove unverified rows whose username or phone this request reuses.

    Runs after the serializer has refused every verified collision, so what is
    left here is provably a stale claim: an account that cannot sign in, holds
    no money and has never quested. Deleting it frees the identifier for the
    caller. The row on the submitted email is excluded — that one is the
    revival target above, not garbage.
    """
    username = validated.get("username")
    phone_number = validated.get("phone_number")
    if not username or not phone_number:
        return
    User.objects.filter(is_email_verified=False).exclude(
        email__iexact=str(validated.get("email", ""))
    ).filter(
        Q(username__iexact=str(username)) | Q(phone_number=str(phone_number))
    ).delete()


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
    if not user.is_email_verified:
        # A fresh code is sent unless the resend cooldown is still running, so
        # the user can recover from an unverified login without hunting for the
        # original email.
        if not cooldown_active(user.email):
            issue_otp(user.email)
        raise ServiceError(
            "Email address is not verified. A verification code has been sent.",
            403,
            {"email": user.email},
            code=ErrorCode.EMAIL_NOT_VERIFIED,
        )
    return user, issue_tokens(user)


def verify_email_otp(data: Mapping[str, Any]) -> tuple[User, dict[str, str]]:
    """Confirm an email address with its six-digit code and start a session."""
    serializer = VerifyOTPSerializer(data=data)
    if not serializer.is_valid():
        raise ServiceError(
            "Invalid request body",
            400,
            cast(Any, serializer.errors),
            code=ErrorCode.VALIDATION_ERROR,
        )

    validated = cast(dict[str, Any], serializer.validated_data)
    email = str(validated["email"]).strip()
    code = str(validated["code"])

    user = User.objects.filter(email__iexact=email).first()
    if user is None:
        # Same refusal as a wrong code for an existing account: verify-otp must
        # not become an account-enumeration oracle.
        raise ServiceError("Invalid verification code", 400, code=ErrorCode.OTP_INVALID)

    verify_otp_code(user.email, code)

    if not user.is_email_verified:
        user.is_email_verified = True
        user.save(update_fields=["is_email_verified", "updated_at"])

    return user, issue_tokens(user)


def resend_email_otp(data: Mapping[str, Any]) -> None:
    """Send a fresh code to an unverified account, enforcing the cooldown.

    An unknown or already-verified address answers success without sending
    anything, so the endpoint cannot be used to discover registered emails.
    """
    serializer = ResendOTPSerializer(data=data)
    if not serializer.is_valid():
        raise ServiceError(
            "Invalid request body",
            400,
            cast(Any, serializer.errors),
            code=ErrorCode.VALIDATION_ERROR,
        )

    validated = cast(dict[str, Any], serializer.validated_data)
    email = str(validated["email"]).strip()
    user = User.objects.filter(email__iexact=email).first()
    if user is None or user.is_email_verified:
        return

    if cooldown_active(user.email):
        raise ServiceError(
            "Please wait before requesting another code.",
            429,
            code=ErrorCode.OTP_COOLDOWN,
        )

    issue_otp(user.email)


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
