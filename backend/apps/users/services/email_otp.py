"""Six-digit email verification codes.

A code lives in the shared cache, not in a table: it is short-lived (10
minutes), single-use, and the cache is already the shared store the deployment
runs (PostgreSQL-backed `DatabaseCache`, or `LocMemCache` in tests). The stored
value is a Django password hash of the code — never the code itself — so a
cache dump or log does not expose a usable OTP.

Rules:

- **TTL 10 minutes.** After that the record is gone or past `expires_at` and the
  caller gets `OTP_EXPIRED`.
- **Five wrong guesses burn the code.** The attempt counter rides on the record;
  the fifth wrong code deletes it.
- **60-second resend cooldown** per email, checked before a new code is issued
  from an explicit resend or from an unverified login.
"""

import logging
import secrets
import time

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives

from config.errors import ErrorCode, ServiceError

logger = logging.getLogger(__name__)

OTP_TTL_SECONDS = 10 * 60
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_CODE_LENGTH = 6


def _otp_key(email: str) -> str:
    return f"email_otp:{email.strip().lower()}"


def _cooldown_key(email: str) -> str:
    return f"email_otp_cooldown:{email.strip().lower()}"


def generate_code() -> str:
    """A uniformly random six-digit code, leading zeroes included."""
    return f"{secrets.randbelow(10**OTP_CODE_LENGTH):0{OTP_CODE_LENGTH}d}"


def cooldown_active(email: str) -> bool:
    """Whether another code was issued for this address less than 60s ago."""
    return bool(cache.get(_cooldown_key(email)))


def issue_otp(email: str) -> None:
    """Generate, store and email a fresh code, starting the resend cooldown."""
    normalised = email.strip().lower()
    code = generate_code()
    cache.set(
        _otp_key(normalised),
        {
            "hash": make_password(code),
            "attempts": 0,
            "expires_at": time.time() + OTP_TTL_SECONDS,
        },
        timeout=OTP_TTL_SECONDS,
    )
    cache.set(_cooldown_key(normalised), "1", timeout=OTP_RESEND_COOLDOWN_SECONDS)
    _send_otp_email(normalised, code)


def verify_otp_code(email: str, code: str) -> None:
    """Consume a valid code, or raise `OTP_INVALID` / `OTP_EXPIRED`.

    A malformed code is `OTP_INVALID`, not a validation error: the client shows
    the same "that code is wrong" sentence whether the user typed five digits or
    the wrong six. An unknown address is reported the same way so verify-otp
    cannot be used to enumerate accounts.
    """
    normalised = email.strip().lower()
    cleaned = code.strip()
    if len(cleaned) != OTP_CODE_LENGTH or not cleaned.isdigit():
        raise ServiceError("Invalid verification code", 400, code=ErrorCode.OTP_INVALID)

    key = _otp_key(normalised)
    record = cache.get(key)
    if not isinstance(record, dict):
        raise ServiceError(
            "Verification code has expired", 400, code=ErrorCode.OTP_EXPIRED
        )

    expires_at = float(record.get("expires_at", 0))
    now = time.time()
    if now > expires_at:
        cache.delete(key)
        raise ServiceError(
            "Verification code has expired", 400, code=ErrorCode.OTP_EXPIRED
        )

    if not check_password(cleaned, str(record.get("hash", ""))):
        attempts = int(record.get("attempts", 0)) + 1
        if attempts >= OTP_MAX_ATTEMPTS:
            cache.delete(key)
        else:
            record["attempts"] = attempts
            cache.set(key, record, timeout=max(1, int(expires_at - now)))
        raise ServiceError("Invalid verification code", 400, code=ErrorCode.OTP_INVALID)

    cache.delete(key)
    cache.delete(_cooldown_key(normalised))


def _send_otp_email(email: str, code: str) -> None:
    """Deliver the code through the configured mailer (Resend HTTPS or console).

    A transport failure is logged with its traceback rather than raised: the
    account has already been created and the user can request a new code once
    the cooldown ends. Turning a mail outage into a registration 500 would
    leave a created row the client believes was never made.
    """
    mailers = getattr(settings, "MAILERS", {})
    default_mailer = mailers.get("default", {}) if isinstance(mailers, dict) else {}
    backend = (
        default_mailer.get("BACKEND", "unknown")
        if isinstance(default_mailer, dict)
        else "unknown"
    )
    options = (
        default_mailer.get("OPTIONS", {}) if isinstance(default_mailer, dict) else {}
    )
    target = (
        options.get("api_url") or options.get("host") or "console"
        if isinstance(options, dict)
        else "console"
    )
    try:
        message = EmailMultiAlternatives(
            subject="Your Questly verification code",
            body=(
                f"Your Questly verification code is {code}. It expires in 10 minutes."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[email],
        )
        message.attach_alternative(
            (
                "<p>Your Questly verification code is "
                f"<strong>{code}</strong>. It expires in 10 minutes.</p>"
            ),
            "text/html",
        )
        message.send(fail_silently=False)
    except Exception:
        logger.exception(
            "Failed to send OTP verification email to %s via %s (%s)",
            email,
            backend,
            target,
        )
