"""The centralized authentication and authorization gate.

Order, applied once for every request:

1. authentication — a valid, unrevoked session and a non-banned account (401);
2. principal — each endpoint serves one kind of account, and a caller of the
   other kind is refused (403);
3. sanction gate — a suspended account may read but not write (403);
4. verification gate — money-moving and work-taking need `verified` (403);
5. resource authorization — owner, counterparty, or Admin (403 or 404).

Endpoints declare a capability; none of them re-implements the order.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, cast

from django.core.exceptions import ImproperlyConfigured
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.tokens import Token

from apps.accounts.exceptions import (
    ApiError,
    AuthenticationRequired,
    SessionTerminated,
    TokenExpired,
    TokenRevoked,
)
from apps.accounts.models import (
    AccountStatus,
    Session,
    User,
    VerificationStatus,
)
from apps.accounts.tokens import session_id_from


class SessionAwareJWTAuthentication(JWTAuthentication):
    """JWT authentication that re-checks the session row on every request.

    A suspension or ban therefore takes effect immediately rather than at token
    expiry, and a deleted session makes every token bound to it unusable.
    """

    def authenticate(self, request: Any) -> Any:
        """Authenticate the bearer token and map SimpleJWT errors to domain errors."""
        try:
            result = super().authenticate(request)
        except (TokenRevoked, SessionTerminated, TokenExpired):
            raise
        except (InvalidToken, AuthenticationFailed) as exc:
            detail = getattr(exc, "detail", None)
            if isinstance(detail, dict):
                detail_code = detail.get("code")
            else:
                detail_code = getattr(detail, "code", None)
            if detail_code == "user_inactive":
                # SimpleJWT's activity check is the ban check: `is_active` is
                # false exactly for a banned account.
                raise SessionTerminated("This account is banned.") from exc
            if "expired" in str(exc).lower():
                raise TokenExpired("The access token has expired.") from exc
            raise AuthenticationRequired("A valid access token is required.") from exc
        return result

    def get_user(self, validated_token: Token) -> Any:
        """Resolve the token's user and verify its session and account status."""
        user = cast(User, super().get_user(validated_token))
        sid = session_id_from(validated_token)
        session = Session.objects.filter(id=sid, user=user).first() if sid else None
        if session is None or session.revoked_at is not None:
            raise TokenRevoked("This session has been revoked.")
        if user.account_status == AccountStatus.BANNED:
            raise SessionTerminated("This account is banned.")
        return user


class Capability(StrEnum):
    """What a caller is trying to do, not which HTTP verb it used."""

    READ = "read"
    # Session management (such as logout): never refused by the sanction gate,
    # because logging out is the one write that a suspended account must still
    # be able to perform.
    SESSION = "session"
    PROFILE_WRITE = "profile_write"
    REPORT = "report"
    WRITE = "write"
    MONEY = "money"
    WORK = "work"


# Writes the sanction gate refuses for a suspended account. Profile management,
# report creation, and session management stay available.
SUSPENDED_BLOCKED: frozenset[Capability] = frozenset(
    {Capability.WRITE, Capability.MONEY, Capability.WORK}
)

# Capabilities that additionally require a verified identity.
VERIFICATION_REQUIRED: frozenset[Capability] = frozenset({Capability.MONEY, Capability.WORK})


class Principal(StrEnum):
    """Which kind of account an endpoint serves.

    A single value rather than a pair of booleans, because a pair can be set
    inconsistently: an endpoint that says an Admin may call it, and forgets to
    say an ordinary account may not, hands an Admin action to anyone holding a
    token. Both directions are one fact here, so they cannot disagree.
    """

    #: Ordinary accounts only. The default, and the closed answer.
    USER = "user"
    #: Admin accounts only.
    ADMIN = "admin"
    #: Both, for the few endpoints that act on the caller's own session.
    ANY = "any"


def view_principal(view: Any) -> Principal:
    """Return the kind of caller an endpoint serves.

    An endpoint that declares nothing serves ordinary accounts, which is the
    closed answer: forgetting to declare a principal keeps an Admin out rather
    than letting everyone in.
    """
    declared = getattr(view, "principal", None)
    if declared is None:
        return Principal.USER
    return Principal(declared)


def enforce_principal(user: User, view: Any) -> None:
    """Refuse a caller who is not the kind of account the endpoint serves.

    One check in both directions, from one declaration. An Admin is a separate
    principal with no wallet and no quests of their own, so an Admin token on a
    user endpoint is a mistake rather than a privilege; and an Admin action
    reached by an ordinary account is the mistake that would actually cost
    something.
    """
    expected = view_principal(view)
    if expected is Principal.ANY:
        return
    if expected is Principal.ADMIN and not user.is_admin:
        raise ApiError(
            "FORBIDDEN_ROLE",
            "This endpoint is restricted to Admin accounts.",
        )
    if expected is Principal.USER and user.is_admin:
        raise ApiError(
            "FORBIDDEN_ROLE",
            "An Admin token cannot call a user endpoint.",
        )


def enforce_capability(user: User, capability: Capability) -> None:
    """Apply the sanction gate and then the verification gate, in that order.

    Authentication is already done by the time this runs; a banned account is
    refused here as a belt-and-braces check so the gate is complete on its own.
    """
    if user.account_status == AccountStatus.BANNED:
        raise SessionTerminated("This account is banned.")
    if capability in SUSPENDED_BLOCKED and user.account_status == (AccountStatus.SUSPENDED):
        raise ApiError(
            "ACCOUNT_SUSPENDED",
            "This account is suspended; writes are refused.",
        )
    if (
        capability in VERIFICATION_REQUIRED
        and user.verification_status != VerificationStatus.VERIFIED
    ):
        raise ApiError(
            "ACCOUNT_NOT_VERIFIED",
            "Identity verification is required for this action.",
        )


def capability_for(request: Any, view: Any) -> Capability:
    """Resolve the capability an endpoint is asking for.

    A view may declare a fixed `capability`, or resolve it per request through
    `resolve_capability`. A read is the default for a safe method, because a GET
    cannot move money. An undeclared write is a developer error instead: falling
    back to WRITE would pass the sanction gate but skip the verification gate,
    so a money-moving endpoint that forgot its declaration would let an
    unverified account move money.
    """
    resolver = getattr(view, "resolve_capability", None)
    if callable(resolver):
        return Capability(resolver(request))
    declared = getattr(view, "capability", None)
    if declared is not None:
        return Capability(declared)
    if request.method in SAFE_METHODS:
        return Capability.READ
    raise ImproperlyConfigured(
        f"{type(view).__name__} handles {request.method} without declaring a "
        "`capability` or `resolve_capability`; refusing rather than defaulting "
        "to WRITE, which would skip the verification gate."
    )


class AccountGate(BasePermission):
    """The single permission class mounted globally across all endpoints."""

    def has_permission(self, request: Any, view: Any) -> bool:
        """Enforce authentication, principal role separation, and account gates."""
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        enforce_principal(user, view)
        enforce_capability(user, capability_for(request, view))
        return True
