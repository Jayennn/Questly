"""Serializers for the authentication and profile endpoints."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, cast

from django.conf import settings
from rest_framework import serializers

from apps.accounts.models import User
from apps.wallet.models import Wallet
from apps.wallet.services import wallet_summary

E164_PATTERN = re.compile(r"^\+[1-9]\d{9,14}$")
LETTER_PATTERN = re.compile(r"[A-Za-z]")
DIGIT_PATTERN = re.compile(r"\d")

# A token is never accepted in a request body, except the refresh token on the
# token refresh endpoint. These names are refused wherever a body is accepted.
TOKEN_BODY_FIELDS: frozenset[str] = frozenset(
    {"access_token", "refresh_token", "id_token", "token"}
)

PHONE_NUMBER_MESSAGE = "must be an E.164 phone number such as +6281234567890"


def phone_number_validator(value: str) -> str:
    """Validate and trim an E.164 phone number for registration and profile updates."""
    normalized = value.strip()
    if not E164_PATTERN.match(normalized):
        raise serializers.ValidationError(PHONE_NUMBER_MESSAGE)
    return normalized


def full_name_validator(value: str) -> str:
    """Validate that a trimmed display name has 2 to 80 characters."""
    trimmed = value.strip()
    if len(trimmed) < 2:
        raise serializers.ValidationError("must be at least 2 characters")
    if len(trimmed) > 80:
        raise serializers.ValidationError("must not exceed 80 characters")
    return trimmed


def merge_errors(detail: Any, into: dict[str, list[str]]) -> None:
    """Fold a DRF error detail mapping into a `field -> messages` mapping.

    Validation responses report every failing field in one response, so a check
    that is not a serializer field (a read-only field, a rejected token) is
    merged with the field-level failures rather than raised on its own.
    """
    if not isinstance(detail, dict):
        detail = {"non_field_errors": detail}
    for field, messages in detail.items():
        bucket = into.setdefault(field, [])
        if isinstance(messages, list):
            bucket.extend(str(message) for message in messages)
        else:
            bucket.append(str(messages))


class ContractDateTimeField(serializers.DateTimeField):
    """Serialize datetimes in ISO 8601 UTC format with `Z` and second precision."""

    def to_representation(self, value: Any) -> str:
        """Format a datetime instance in UTC with second precision."""
        moment = cast(datetime, value)
        return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class BodyPolicy(serializers.Serializer[Any]):
    """Which keys a request body admits.

    Two shapes, one rule. A token is never accepted in a body; a strict endpoint
    accepts nothing beyond its declared fields. A loose endpoint (registration
    and sign-in) ignores an unknown key, so a posted `as_admin` flag has no
    effect rather than failing the request.

    Whatever is refused is merged with the field-level failures, so every
    failing field is reported in one response for a rejected key too.

    This is a `Serializer` subclass rather than a bare mixin so that `self.fields`
    is real: a bare mixin would have to guess, and guessing wrong would reject
    every key the client sent instead of failing loudly.
    """

    strict = False

    def to_internal_value(self, data: Any) -> Any:
        """Reject disallowed body keys and merge errors with field failures."""
        errors: dict[str, list[str]] = {}
        if isinstance(data, Mapping):
            if self.strict:
                for field in sorted(set(data) - set(self.fields)):
                    errors[field] = ["is not accepted on this endpoint"]
            else:
                for field in sorted(TOKEN_BODY_FIELDS.intersection(data)):
                    errors[field] = ["a token is never accepted in a request body"]
        try:
            attrs = super().to_internal_value(data)
        except serializers.ValidationError as exc:
            merge_errors(exc.detail, errors)
            attrs = {}
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class GamificationFieldsMixin(serializers.Serializer[Any]):
    """Gamification figures shared by private and public profile responses.

    No `USER_GAMIFICATION` row, quest, or badge exists yet — each arrives with
    its own feature module — so the derived figures are the truthful empty value
    rather than an invented one. `xp_to_next_level` is the one figure that is
    already computable: the level threshold table is locked as MVP
    configuration, so the distance to the next level is arithmetic over `level`
    and `xp`, not a value that needs a quest to exist.
    """

    xp_to_next_level = serializers.SerializerMethodField()
    completion_rate = serializers.SerializerMethodField()
    completed_quests = serializers.SerializerMethodField()
    cancelled_after_approval = serializers.SerializerMethodField()
    badges = serializers.SerializerMethodField()

    def get_xp_to_next_level(self, user: User) -> int | None:
        """Compute XP needed for the next level, or None at the maximum level."""
        thresholds: dict[int, int] = getattr(settings, "LEVEL_XP_THRESHOLDS", {})
        if not thresholds:
            return None
        next_level = next((level for level in sorted(thresholds) if level > user.level), None)
        if next_level is None:
            # Null when the user has reached the top configured level.
            return None
        return max(thresholds[next_level] - user.xp, 0)

    def get_completion_rate(self, user: User) -> Decimal:
        """Return the user's quest completion rate."""
        return Decimal("0.00")

    def get_completed_quests(self, user: User) -> int:
        """Return the count of quests completed by the user."""
        return 0

    def get_cancelled_after_approval(self, user: User) -> int:
        """Return the count of quests cancelled by the user after approval."""
        return 0

    def get_badges(self, user: User) -> list[dict[str, Any]]:
        """Return the list of badges earned by the user."""
        return []


class UserSerializer(GamificationFieldsMixin, serializers.ModelSerializer[User]):
    """Private account representation for registration, sign-in, and own profile."""

    photo_url = serializers.CharField(read_only=True, allow_null=True)
    trust_score = serializers.DecimalField(
        max_digits=5, decimal_places=2, coerce_to_string=False, read_only=True
    )
    created_at = ContractDateTimeField(read_only=True)

    class Meta:
        """Read-only fields exposed on the caller's private account representation."""

        model = User
        fields = [
            "id",
            "email",
            "phone_number",
            "full_name",
            "photo_url",
            "account_status",
            "verification_status",
            "level",
            "xp",
            "xp_to_next_level",
            "trust_score",
            "completion_rate",
            "completed_quests",
            "cancelled_after_approval",
            "badges",
            "created_at",
        ]
        read_only_fields = fields


class WalletSerializer(serializers.ModelSerializer[Wallet]):
    """Wallet identity plus derived balances.

    The figures are derived once per serialization, not once per field: after
    the ledger lands, `wallet_summary` becomes a set of aggregations, and four
    method fields would mean four of them per wallet per response.
    """

    class Meta:
        """Model binding for the wallet serializer."""

        model = Wallet
        fields = ["id"]
        read_only_fields = fields

    def to_representation(self, wallet: Wallet) -> dict[str, Any]:
        """Serialize the wallet ID alongside its derived ledger balances and range."""
        return {"id": str(wallet.id), **asdict(wallet_summary(wallet.user))}


class LoginSerializer(BodyPolicy):
    """Sign-in request body. Email matching is case-insensitive.

    A token is refused; any other unknown key is ignored, because a posted
    `as_admin` flag has no effect rather than failing the request.
    """

    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(trim_whitespace=False)

    def validate_email(self, value: str) -> str:
        """Normalize the sign-in email address by trimming and lowercasing."""
        return value.strip().lower()


class RefreshSerializer(BodyPolicy):
    """Token refresh request body: the refresh token and nothing else."""

    strict = True

    refresh_token = serializers.CharField(trim_whitespace=False)


class LogoutSerializer(BodyPolicy):
    """Sign-out request body: an optional `all_devices` flag and nothing else.

    No token is allowed in the body here either, so any key that is not a
    declared field — `access_token`, `refresh_token`, anything — is refused with
    `400 VALIDATION_ERROR` naming it.
    """

    strict = True

    all_devices = serializers.BooleanField(required=False, default=False)


class RegisterSerializer(BodyPolicy):
    """Registration request body: email, phone, password, and display name."""

    email = serializers.EmailField(max_length=254)
    phone_number = serializers.CharField(max_length=16)
    password = serializers.CharField(trim_whitespace=False)
    full_name = serializers.CharField(max_length=80)

    def validate_email(self, value: str) -> str:
        """Email is the login identifier and is stored lowercase."""
        return value.strip().lower()

    def validate_phone_number(self, value: str) -> str:
        """Validate that the registration phone number follows E.164 format."""
        return phone_number_validator(value)

    def validate_password(self, value: str) -> str:
        """8 to 72 characters, at most 72 UTF-8 bytes, one letter and one digit."""
        if len(value) < 8:
            raise serializers.ValidationError("must be at least 8 characters")
        if len(value) > 72:
            raise serializers.ValidationError("must not exceed 72 characters")
        if len(value.encode("utf-8")) > 72:
            raise serializers.ValidationError("must not exceed 72 UTF-8 bytes")
        if not LETTER_PATTERN.search(value):
            raise serializers.ValidationError("must contain at least one letter")
        if not DIGIT_PATTERN.search(value):
            raise serializers.ValidationError("must contain at least one digit")
        return value

    def validate_full_name(self, value: str) -> str:
        """Validate and trim the registration display name."""
        return full_name_validator(value)


class VerificationRejectionSerializer(BodyPolicy):
    """Validate the reason an Admin rejects an identity submission.

    The reason is shown to the account verbatim and is the only thing telling
    them what to fix, so a reason too short to act on is refused rather than
    stored. The body is strict: an unknown key such as a sanction field is a
    mistake, and silently dropping it would hide that a reviewer tried to do
    something this endpoint cannot do.
    """

    strict = True

    rejection_reason = serializers.CharField(
        min_length=10,
        max_length=500,
        trim_whitespace=False,
    )


class ProfileUpdateSerializer(BodyPolicy):
    """Profile update request body. `email` is the login identifier and is read-only."""

    # Declared only so a supplied `email` becomes a field error that merges with
    # the other field failures. A check in `validate()` would never run
    # alongside a failing field, because DRF reaches `validate()` only after
    # field validation has passed.
    email = serializers.CharField(required=False)
    full_name = serializers.CharField(required=False, max_length=80)
    phone_number = serializers.CharField(required=False, max_length=16)

    def validate_email(self, value: str) -> str:
        """Reject attempts to modify the read-only email field."""
        raise serializers.ValidationError("is read-only")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Require at least one updatable profile field in the request body."""
        if not attrs:
            raise serializers.ValidationError({"non_field_errors": ["no updatable field supplied"]})
        return attrs

    def validate_full_name(self, value: str) -> str:
        """Validate and trim the updated display name."""
        return full_name_validator(value)

    def validate_phone_number(self, value: str) -> str:
        """Validate that the updated phone number follows E.164 format."""
        return phone_number_validator(value)


class PublicProfileSerializer(GamificationFieldsMixin, serializers.ModelSerializer[User]):
    """Another participant's public profile fields, and nothing more."""

    photo_url = serializers.CharField(read_only=True, allow_null=True)
    trust_score = serializers.DecimalField(
        max_digits=5, decimal_places=2, coerce_to_string=False, read_only=True
    )
    member_since = ContractDateTimeField(source="created_at", read_only=True)

    class Meta:
        """Read-only fields exposed on another participant's public profile."""

        model = User
        fields = [
            "id",
            "full_name",
            "photo_url",
            "level",
            "trust_score",
            "completion_rate",
            "completed_quests",
            "badges",
            "member_since",
        ]
        read_only_fields = fields
