"""Authentication services: registration, sessions, and token minting.

The HTTP layer never mints a token itself; every credential is issued here so
that the `sid` session binding cannot be forgotten at a call site.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import cast

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken, Token

from apps.accounts.exceptions import ApiError
from apps.accounts.models import (
    AccountStatus,
    RotatedRefreshToken,
    Session,
    User,
)
from apps.accounts.tokens import session_id_from
from apps.audit.models import AuditAction, AuditLog
from apps.wallet.ledger import user_available_account
from apps.wallet.models import Wallet

# Five consecutive credential failures for one identifier within 15 minutes
# lock that identifier out even when the password is later correct.
LOGIN_FAILURE_LIMIT = 5
LOGIN_FAILURE_WINDOW_SECONDS = 900


def _failure_key(email: str) -> str:
    """Build the cache key tracking consecutive sign-in failures for an email."""
    return f"auth:login-failures:{email.lower()}"


def _assert_not_rate_limited(email: str) -> None:
    """Raise a rate-limit error if the email has reached the failure threshold."""
    failures = int(cache.get(_failure_key(email), 0))
    if failures >= LOGIN_FAILURE_LIMIT:
        raise ApiError(
            "RATE_LIMITED",
            "Too many failed sign-in attempts. Try again later.",
            details=[{"retry_after_seconds": LOGIN_FAILURE_WINDOW_SECONDS}],
            headers={"Retry-After": str(LOGIN_FAILURE_WINDOW_SECONDS)},
        )


def _record_failure(email: str) -> None:
    """Count one failure with `add` then `incr`, never a read-modify-write.

    `cache.get` followed by `cache.set` loses a concurrent increment, so two
    attempts in flight count as one. The atomicity of `add`/`incr` is only as
    good as the cache behind it: the locmem fallback in settings is per process,
    so with N workers the effective limit is 5xN and a restart clears the count.
    """
    key = _failure_key(email)
    if cache.add(key, 1, LOGIN_FAILURE_WINDOW_SECONDS):
        return
    try:
        cache.incr(key)
    except ValueError:
        # The key expired between add and incr; reseed instead of losing a count.
        cache.add(key, 1, LOGIN_FAILURE_WINDOW_SECONDS)


@dataclass(frozen=True)
class IssuedTokens:
    """One access/refresh pair bound to a single session row."""

    access_token: str
    refresh_token: str
    refresh_jti: str

    @property
    def expires_in(self) -> int:
        """Return the access token lifetime in whole seconds."""
        return int(settings.ACCESS_TOKEN_TTL.total_seconds())


def issue_tokens(user: User, session: Session) -> IssuedTokens:
    """Mint both access and refresh tokens bound to the user and session."""
    refresh = RefreshToken()
    refresh["sub"] = str(user.id)
    refresh["sid"] = str(session.id)
    access = refresh.access_token
    access["role"] = user.role
    access["account_status"] = user.account_status
    jti = str(refresh["jti"])
    session.refresh_jti = jti
    session.save(update_fields=["refresh_jti"])
    return IssuedTokens(access_token=str(access), refresh_token=str(refresh), refresh_jti=jti)


@dataclass(frozen=True)
class Registration:
    """Everything registration returns in one transaction."""

    user: User
    wallet: Wallet
    tokens: IssuedTokens


@transaction.atomic
def register_user(
    *,
    email: str,
    phone_number: str,
    password: str,
    full_name: str,
    device: str = "",
) -> Registration:
    """Create the account, its wallet row, its ledger account, and its first session.

    Registration side effects run in one transaction: a half-created account
    with no wallet or no `USER_AVAILABLE` ledger account would be an account
    that cannot be paid, so all four rows are committed together.
    """
    if User.objects.filter(email=email.lower()).exists():
        raise ApiError("EMAIL_ALREADY_REGISTERED", "An account with this email already exists.")
    if User.objects.filter(phone_number=phone_number).exists():
        raise ApiError(
            "PHONE_ALREADY_REGISTERED",
            "An account with this phone number already exists.",
        )
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                email=email,
                phone_number=phone_number,
                full_name=full_name,
                password=password,
            )
            # The initial balance is zero because no entry references the
            # account, not because a stored column says zero.
            user_available_account(user)
            wallet = Wallet.objects.create(user=user)
            session = Session.objects.create(user=user, device=device)
    except IntegrityError as exc:
        # The unique constraints are the authority; this only names the winner.
        if "email" in str(exc):
            raise ApiError(
                "EMAIL_ALREADY_REGISTERED", "An account with this email already exists."
            ) from exc
        raise ApiError(
            "PHONE_ALREADY_REGISTERED",
            "An account with this phone number already exists.",
        ) from exc
    return Registration(user=user, wallet=wallet, tokens=issue_tokens(user, session))


@dataclass(frozen=True)
class Login:
    """A successful sign-in: the account and its new session tokens."""

    user: User
    tokens: IssuedTokens


def login_user(*, email: str, password: str, device: str = "") -> Login:
    """Authenticate an account, or fail with a unified invalid-credentials error.

    The session row and its `refresh_jti` are written in one transaction, so a
    failure cannot leave a session that no token can ever refresh. Only those
    two writes are in it: the password check stays outside so a bcrypt round
    never holds a transaction open.
    """
    identifier = email.lower()
    _assert_not_rate_limited(identifier)
    user = User.objects.filter(email=identifier).first()
    if user is None:
        # Django's ModelBackend hashes anyway when no account matches, so that
        # an unknown email and a wrong password cost the same. Skipping it here
        # would let response time enumerate accounts.
        User().set_password(password)
        _record_failure(identifier)
        raise ApiError("INVALID_CREDENTIALS", "Email or password is incorrect.")
    if not user.check_password(password):
        _record_failure(identifier)
        raise ApiError("INVALID_CREDENTIALS", "Email or password is incorrect.")
    if user.account_status == AccountStatus.BANNED:
        raise ApiError("ACCOUNT_BANNED", "This account is banned.")
    cache.delete(_failure_key(identifier))
    with transaction.atomic():
        session = Session.objects.create(user=user, device=device)
        tokens = issue_tokens(user, session)
    return Login(user=user, tokens=tokens)


def _decode_refresh_token(raw_refresh_token: str) -> Token:
    """Decode and verify a refresh token, mapping expiry and validity errors."""
    try:
        # simplejwt accepts the encoded string here; its stub only admits a Token.
        return RefreshToken(cast(Token, raw_refresh_token))
    except TokenError as exc:
        code = "TOKEN_EXPIRED" if "expired" in str(exc).lower() else "TOKEN_REVOKED"
        raise ApiError(code, "The refresh token cannot be used.") from exc


def _token_revoked(message: str) -> ApiError:
    """Construct a token-revoked API error with the given message."""
    return ApiError("TOKEN_REVOKED", message)


def _revoke_for_replay(session: Session, jti: str) -> ApiError:
    """Revoke the whole session and record why, then describe the refusal."""
    session.revoke()
    AuditLog.objects.create(
        actor=session.user,
        action=AuditAction.SESSION_REFRESH_REPLAY,
        # The audit log's `object_type` catalogue has no `session` value, so
        # this row names no object rather than an invented one; the actor is
        # the affected user, and the session id lives in metadata.
        object_type=None,
        object_id=None,
        metadata={"jti": jti, "session_id": str(session.id)},
    )
    return ApiError(
        "REFRESH_REPLAY_DETECTED",
        "This refresh token has already been used; the session is revoked.",
    )


def rotate_session(raw_refresh_token: str) -> IssuedTokens:
    """Rotate a refresh token, detecting replay of an already-rotated one.

    Rotation is a single compare-and-swap on the session row. The row lock
    serialises concurrent presentations of the same token, so exactly one of
    them can win and every other one is a replay. Without it both requests read
    the same `refresh_jti`, both write, both return a valid pair, and a stolen
    token keeps working while the victim only ever sees TOKEN_REVOKED.
    """
    presented = _decode_refresh_token(raw_refresh_token)
    outcome = _rotate(presented)
    if isinstance(outcome, ApiError):
        raise outcome
    return outcome


@transaction.atomic
def _rotate(presented: Token) -> IssuedTokens | ApiError:
    """Apply one rotation and commit it; refusals are returned, not raised.

    A refusal that revokes the session has to survive, and raising inside this
    block would roll the revocation and its audit row back, so the caller raises
    after the transaction commits.
    """
    sid = session_id_from(presented)
    session = Session.objects.select_for_update().filter(id=sid).first() if sid else None
    if session is None or session.revoked_at is not None:
        return _token_revoked("This session has been revoked.")

    jti = str(presented["jti"])
    # A jti that is no longer the session's current one has been rotated away —
    # either it is already recorded, or another request retired it first.
    if (
        jti != session.refresh_jti
        or RotatedRefreshToken.objects.filter(session=session, jti=jti).exists()
    ):
        return _revoke_for_replay(session, jti)

    user = session.user
    if user.account_status == AccountStatus.BANNED:
        session.revoke()
        return ApiError("ACCOUNT_BANNED", "This account is banned.")

    _remember_rotation(session, jti)
    return issue_tokens(user, session)


def _remember_rotation(session: Session, jti: str) -> None:
    """Record the jti being retired and drop records no token can still name."""
    RotatedRefreshToken.objects.create(session=session, jti=jti)
    horizon = timezone.now() - settings.REFRESH_TOKEN_TTL
    RotatedRefreshToken.objects.filter(session=session, rotated_at__lt=horizon).delete()


def logout_session(token: Token, *, all_devices: bool = False) -> None:
    """Delete the session bound to this token, or every session of the account."""
    sid = session_id_from(token)
    session = Session.objects.filter(id=sid).first() if sid else None
    if session is None:
        raise _token_revoked("This session has already been revoked.")
    if all_devices:
        Session.objects.filter(user_id=session.user_id).delete()
    else:
        session.delete()


def _phone_taken(phone_number: str, *, excluding: User) -> bool:
    """Return whether another account already owns the given phone number."""
    return User.objects.filter(phone_number=phone_number).exclude(id=excluding.id).exists()


def update_profile(
    user: User, *, full_name: str | None = None, phone_number: str | None = None
) -> User:
    """Apply mutable profile fields while keeping email immutable and phone unique."""
    changed: list[str] = []
    if full_name is not None:
        user.full_name = full_name
        changed.append("full_name")
    if phone_number is not None and phone_number != user.phone_number:
        if _phone_taken(phone_number, excluding=user):
            raise ApiError(
                "PHONE_ALREADY_REGISTERED",
                "An account with this phone number already exists.",
            )
        user.phone_number = phone_number
        changed.append("phone_number")
    if changed:
        try:
            user.save(update_fields=changed)
        except IntegrityError as exc:
            # A registration that took the same phone between the check above
            # and this write: the unique constraint is the authority.
            raise ApiError(
                "PHONE_ALREADY_REGISTERED",
                "An account with this phone number already exists.",
            ) from exc
    return user
