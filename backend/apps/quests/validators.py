"""Field rules for the API boundary: publishing a quest, filtering the Guild.

These are request validators and they raise the error type a request serializer
turns into a `400 VALIDATION_ERROR`, which is why a worker or a service must not
call them: a background job that raised an HTTP-shaped error would be reporting a
problem in a vocabulary nothing is listening for. A rule that both a request and
a worker need belongs in the schema as a constraint, and the quest tables carry
those separately.

Each validator returns the normalised value it accepted, so a caller stores what
was checked rather than re-deriving it. None of them reads a request, a header,
or a session.

Two kinds of number are kept apart on purpose. Money and levels are whole
numbers, and a value that arrives as a string or a fraction is refused rather
than rounded, because rounding a payment would move money the caller did not
ask to move. Coordinates are decimal, with a precision ceiling: six decimal
places is about ten centimetres, which is already finer than the fuzzy area that
protects a precise location.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from apps.quests.models import (
    MAX_DESCRIPTION_LENGTH,
    MAX_EXPIRY_WINDOW,
    MAX_LOCATION_ACCURACY_M,
    MAX_LOCATION_LABEL_LENGTH,
    MAX_MINIMUM_LEVEL,
    MAX_QUEST_PAYMENT,
    MIN_DESCRIPTION_LENGTH,
    MIN_EXPIRY_WINDOW,
    MIN_MINIMUM_LEVEL,
    MIN_QUEST_PAYMENT,
    MIN_TITLE_LENGTH,
    QuestCategory,
)

#: Coordinates are accepted to six decimal places and no finer.
MAX_COORDINATE_DECIMALS = 6

#: The search radius is a locked product value, so a caller may only restate it.
RADIUS_MISMATCH_MESSAGE = "must equal the configured search radius"


def title_validator(value: Any) -> str:
    """Validate and trim a quest title.

    The ceiling is configuration rather than a literal, because the longest title
    the product allows is a decision that belongs to the deployment.
    """
    text = _text(value)
    trimmed = text.strip()
    if len(trimmed) < MIN_TITLE_LENGTH:
        raise serializers.ValidationError(f"must be at least {MIN_TITLE_LENGTH} characters")
    ceiling = settings.MAX_QUEST_TITLE_LENGTH
    if len(trimmed) > ceiling:
        raise serializers.ValidationError(f"must not exceed {ceiling} characters")
    return trimmed


def description_validator(value: Any) -> str:
    """Validate and trim the instructions an Adventurer works from."""
    text = _text(value).strip()
    if len(text) < MIN_DESCRIPTION_LENGTH:
        raise serializers.ValidationError(f"must be at least {MIN_DESCRIPTION_LENGTH} characters")
    if len(text) > MAX_DESCRIPTION_LENGTH:
        raise serializers.ValidationError(f"must not exceed {MAX_DESCRIPTION_LENGTH} characters")
    return text


def category_validator(value: Any) -> str:
    """Validate that a category is one the platform permits.

    The vocabulary is closed. Prohibited activity is not refused here by adding a
    category to avoid; it is caught by moderation on the title and description.
    """
    text = _text(value)
    if text not in set(QuestCategory.values):
        allowed = ", ".join(QuestCategory.values)
        raise serializers.ValidationError(f"must be one of: {allowed}")
    return text


def payment_amount_validator(value: Any) -> int:
    """Validate a payment as whole rupiah inside the permitted range.

    A fraction of a rupiah cannot be held in escrow and cannot be split by the
    commission, so a non-integer is refused rather than rounded: rounding would
    commit money the Quest Giver did not ask to commit.
    """
    amount = _whole_number(value)
    if amount < MIN_QUEST_PAYMENT:
        raise serializers.ValidationError(f"must be at least {MIN_QUEST_PAYMENT} rupiah")
    if amount > MAX_QUEST_PAYMENT:
        raise serializers.ValidationError(f"must not exceed {MAX_QUEST_PAYMENT} rupiah")
    return amount


def minimum_level_validator(value: Any) -> int:
    """Validate the level an Adventurer must have reached to apply."""
    level = _whole_number(value)
    if level < MIN_MINIMUM_LEVEL or level > MAX_MINIMUM_LEVEL:
        raise serializers.ValidationError(
            f"must be between {MIN_MINIMUM_LEVEL} and {MAX_MINIMUM_LEVEL}"
        )
    return level


def latitude_validator(value: Any) -> float:
    """Validate a latitude, to at most six decimal places."""
    return _coordinate(value, low=Decimal(-90), high=Decimal(90))


def longitude_validator(value: Any) -> float:
    """Validate a longitude, to at most six decimal places."""
    return _coordinate(value, low=Decimal(-180), high=Decimal(180))


def location_label_validator(value: Any) -> str | None:
    """Validate and trim the optional human-readable area name.

    The label describes an approximate area, so it is optional and is never an
    address. An absent label stays absent rather than becoming an empty string,
    which would make "no label" and "blank label" two different facts.
    """
    if value is None:
        return None
    text = _text(value).strip()
    if len(text) > MAX_LOCATION_LABEL_LENGTH:
        raise serializers.ValidationError(f"must not exceed {MAX_LOCATION_LABEL_LENGTH} characters")
    return text


def deadline_validator(
    start_by: Any, expires_at: Any, *, now: datetime | None = None
) -> tuple[datetime, datetime]:
    """Validate the two deadlines of a quest and return them normalised to UTC.

    Three rules, in the order a caller can act on them: work must be able to
    begin, it must begin before the quest ends, and the quest must live long
    enough to be worth publishing but not long enough to hold escrow indefinitely.
    Returning the pair means a caller stores exactly the values that were checked,
    rather than re-deriving them and risking a second, unchecked answer.
    """
    moment = now or timezone.now()
    start = _datetime(start_by)
    end = _datetime(expires_at)
    if start <= moment:
        raise serializers.ValidationError("must be in the future")
    if start >= end:
        raise serializers.ValidationError("must be before expires_at")
    window = end - moment
    if window < MIN_EXPIRY_WINDOW:
        raise serializers.ValidationError("must be at least one hour in the future")
    if window > MAX_EXPIRY_WINDOW:
        raise serializers.ValidationError("must be at most fourteen days in the future")
    return start, end


def radius_km_validator(value: Any) -> float:
    """Validate a requested search radius against the locked boundary.

    Only the configured radius is accepted. A caller cannot widen the area they
    see, because the boundary is a product decision about how far a quest may be
    from the person doing it, not a preference.
    """
    radius = _number(value)
    if Decimal(str(radius)) != Decimal(settings.SEARCH_RADIUS_KM):
        raise serializers.ValidationError(RADIUS_MISMATCH_MESSAGE)
    return radius


def distance_max_km_validator(value: Any) -> float:
    """Validate an optional distance ceiling.

    Narrowing inside the boundary is a caller's choice; exceeding it is not, and
    would return quests the boundary excludes.
    """
    distance = _number(value)
    if distance < 0 or Decimal(str(distance)) > Decimal(settings.SEARCH_RADIUS_KM):
        raise serializers.ValidationError(f"must be between 0 and {settings.SEARCH_RADIUS_KM}")
    return distance


def accuracy_m_validator(value: Any) -> int | None:
    """Validate the optional device accuracy that accompanies a position.

    The value is stored for quality assessment and never shown to a Quest Giver,
    so an absent reading is a normal answer rather than an error.
    """
    if value is None:
        return None
    accuracy = _whole_number(value)
    if accuracy < 0 or accuracy > MAX_LOCATION_ACCURACY_M:
        raise serializers.ValidationError(f"must be between 0 and {MAX_LOCATION_ACCURACY_M}")
    return accuracy


def _text(value: Any) -> str:
    """Return `value` as a string, or refuse it as the wrong kind of value."""
    if isinstance(value, str):
        return value
    raise serializers.ValidationError("must be a string")


def _whole_number(value: Any) -> int:
    """Return `value` as an integer, refusing booleans, strings, and fractions.

    A boolean is an integer in Python, so it is named here: `True` must not
    become one rupiah or level one.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise serializers.ValidationError("must be a whole number")
    return value


def _number(value: Any) -> float:
    """Return `value` as a finite number, refusing booleans and strings."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise serializers.ValidationError("must be a number")
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        raise serializers.ValidationError("must be a finite number")
    return number


def _coordinate(value: Any, *, low: Decimal, high: Decimal) -> float:
    """Validate one coordinate against its range and its precision ceiling."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise serializers.ValidationError("must be a number")
    decimal = Decimal(str(value))
    exponent = decimal.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -MAX_COORDINATE_DECIMALS:
        raise serializers.ValidationError(
            f"must have at most {MAX_COORDINATE_DECIMALS} decimal places"
        )
    if decimal < low or decimal > high:
        raise serializers.ValidationError(f"must be between {low} and {high}")
    return float(decimal)


def _datetime(value: Any) -> datetime:
    """Return `value` as an aware UTC datetime, or refuse it.

    A naive timestamp is read as UTC rather than rejected: a deadline is a moment
    in time, and the stored values are UTC, so refusing an unstated zone would
    punish a client that was merely implicit.
    """
    if not isinstance(value, datetime):
        raise serializers.ValidationError("must be an ISO 8601 datetime")
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
