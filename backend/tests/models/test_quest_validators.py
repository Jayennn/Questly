"""Tests for the quest field validators.

These are the boundary rules for publishing a quest and for filtering the Guild.
Each one is asserted at the value level rather than through an endpoint, because
the same validator is used by request serializers and by the workers that act on
a quest later, and a rule that only worked over HTTP would not be a rule.
"""

from __future__ import annotations

from datetime import UTC, timedelta

import pytest
from django.test import override_settings
from django.utils import timezone

from apps.quests.models import MAX_QUEST_PAYMENT, MIN_QUEST_PAYMENT, QuestCategory
from apps.quests.validators import (
    accuracy_m_validator,
    category_validator,
    deadline_validator,
    description_validator,
    distance_max_km_validator,
    latitude_validator,
    location_label_validator,
    longitude_validator,
    minimum_level_validator,
    payment_amount_validator,
    radius_km_validator,
    title_validator,
)
from tests.assertions import assert_value_refused

# A coordinate inside the campus area the MVP targets.
LATITUDE = -7.770981
LONGITUDE = 110.378112


# --- title and description ---------------------------------------------------


def test_a_title_is_trimmed_and_bounded() -> None:
    """The stored title is the trimmed one, so a padded title is not a longer one."""
    assert title_validator("  Collect a package  ") == "Collect a package"


def test_a_title_at_both_length_bounds_is_accepted() -> None:
    """Five characters and the configured maximum are both valid titles."""
    assert title_validator("Erran") == "Erran"
    assert len(title_validator("x" * 100)) == 100


@pytest.mark.parametrize("title", ["Erra", "", "   ", "x" * 101])
def test_a_title_outside_the_bounds_isassert_value_refused(title: str) -> None:
    """A title too short to describe the work, or too long to display, is refused."""
    assert_value_refused(title_validator, title)


def test_the_title_ceiling_follows_configuration() -> None:
    """The maximum is a locked product value, so it is read, not hard-coded."""
    with override_settings(MAX_QUEST_TITLE_LENGTH=20):
        assert title_validator("x" * 20) == "x" * 20
        assert_value_refused(title_validator, "x" * 21)


def test_a_description_is_trimmed_and_bounded() -> None:
    """The description must say enough to work from, and not endlessly."""
    body = "Please collect a small parcel from the post office and bring it to me."
    assert description_validator(f"  {body}  ") == body
    assert len(description_validator("x" * 2000)) == 2000


@pytest.mark.parametrize("description", ["x" * 19, "", "   ", "x" * 2001])
def test_a_description_outside_the_bounds_isassert_value_refused(description: str) -> None:
    """An empty or unbounded description would make the quest unworkable."""
    assert_value_refused(description_validator, description)


# --- category ----------------------------------------------------------------


@pytest.mark.parametrize("category", list(QuestCategory.values))
def test_every_permitted_category_is_accepted(category: str) -> None:
    """The seven categories are the whole vocabulary."""
    assert category_validator(category) == category


@pytest.mark.parametrize("category", ["smuggle_contraband", "DELIVER_OR_COLLECT", ""])
def test_an_unknown_category_isassert_value_refused(category: str) -> None:
    """Prohibited activity is caught by moderation, not by adding a category."""
    assert_value_refused(category_validator, category)


# --- payment and level -------------------------------------------------------


def test_a_payment_inside_the_range_is_accepted() -> None:
    """Whole rupiah inside the permitted range stores as given."""
    assert payment_amount_validator(50_000) == 50_000
    assert payment_amount_validator(MIN_QUEST_PAYMENT) == MIN_QUEST_PAYMENT
    assert payment_amount_validator(MAX_QUEST_PAYMENT) == MAX_QUEST_PAYMENT


@pytest.mark.parametrize(
    "amount", [MIN_QUEST_PAYMENT - 1, MAX_QUEST_PAYMENT + 1, 0, -50_000, 50_000.5, True, "50000"]
)
def test_a_payment_that_is_not_whole_rupiah_in_range_isassert_value_refused(amount: object) -> None:
    """A fraction of a rupiah cannot be held in escrow or split by commission."""
    assert_value_refused(payment_amount_validator, amount)


@pytest.mark.parametrize("level", [1, 50])
def test_a_minimum_level_at_the_bounds_is_accepted(level: int) -> None:
    """Levels run from the first to the fiftieth, inclusive."""
    assert minimum_level_validator(level) == level


@pytest.mark.parametrize("level", [0, 51, -1, 3.5, True])
def test_a_minimum_level_outside_the_range_isassert_value_refused(level: object) -> None:
    """A requirement no account can meet would make the quest unfillable."""
    assert_value_refused(minimum_level_validator, level)


# --- coordinates -------------------------------------------------------------


@pytest.mark.parametrize("latitude", [LATITUDE, 0, 90, -90])
def test_a_latitude_inside_the_range_is_accepted(latitude: float) -> None:
    """The poles are valid coordinates, not edge cases to refuse."""
    assert latitude_validator(latitude) == latitude


@pytest.mark.parametrize("latitude", [90.000001, -90.5, -7.7709812, "abc", None])
def test_an_unusable_latitude_isassert_value_refused(latitude: object) -> None:
    """Out of range, or more precise than six decimals, or not a number."""
    assert_value_refused(latitude_validator, latitude)


@pytest.mark.parametrize("longitude", [LONGITUDE, 180, -180])
def test_a_longitude_inside_the_range_is_accepted(longitude: float) -> None:
    """The antimeridian is a valid longitude."""
    assert longitude_validator(longitude) == longitude


@pytest.mark.parametrize("longitude", [180.000001, -181, 110.3781121])
def test_an_unusable_longitude_isassert_value_refused(longitude: object) -> None:
    """A coordinate outside the world would place a quest nowhere."""
    assert_value_refused(longitude_validator, longitude)


def test_six_decimal_places_are_the_precision_ceiling() -> None:
    """Six decimals is about ten centimetres, which is finer than the fuzzy area."""
    assert latitude_validator(-7.770981) == -7.770981
    assert longitude_validator(110.378112) == 110.378112


# --- the optional area label -------------------------------------------------


def test_a_label_is_optional_and_trimmed() -> None:
    """No label is a valid answer, and a padded one is stored trimmed."""
    assert location_label_validator("") == ""
    assert location_label_validator(None) is None
    assert location_label_validator("  Depok, Sleman  ") == "Depok, Sleman"


def test_a_label_longer_than_the_ceiling_isassert_value_refused() -> None:
    """The label is displayed next to a fuzzy area, so it must fit beside it."""
    assert location_label_validator("x" * 120) == "x" * 120
    assert_value_refused(location_label_validator, "x" * 121)


# --- deadlines ---------------------------------------------------------------


def test_a_valid_window_is_accepted() -> None:
    """Starting soon and expiring in two days is an ordinary quest."""
    now = timezone.now()
    start = now + timedelta(hours=2)
    end = now + timedelta(days=2)

    assert deadline_validator(start, end, now=now) == (start.astimezone(UTC), end.astimezone(UTC))


def test_a_start_deadline_in_the_past_isassert_value_refused() -> None:
    """Work that had to begin before the quest existed can never be performed."""
    now = timezone.now()
    assert_value_refused(deadline_validator, now - timedelta(hours=1), now + timedelta(days=2))


def test_a_start_deadline_after_the_quest_deadline_isassert_value_refused() -> None:
    """The start window must close while the quest is still live."""
    now = timezone.now()
    assert_value_refused(deadline_validator, now + timedelta(days=3), now + timedelta(days=2))


def test_a_start_deadline_equal_to_the_quest_deadline_isassert_value_refused() -> None:
    """No time to work is the same as a start window that already closed."""
    now = timezone.now()
    assert_value_refused(deadline_validator, now + timedelta(days=2), now + timedelta(days=2))


@pytest.mark.parametrize("hours", [0.5, 0.99])
def test_a_deadline_under_an_hour_away_isassert_value_refused(hours: float) -> None:
    """A quest that expires before anyone can reach it wastes an escrow hold."""
    now = timezone.now()
    assert_value_refused(
        deadline_validator,
        now + timedelta(minutes=5),
        now + timedelta(hours=hours),
    )


def test_a_deadline_beyond_two_weeks_isassert_value_refused() -> None:
    """Escrow held for months would tie up a student's balance indefinitely."""
    now = timezone.now()
    assert_value_refused(deadline_validator, now + timedelta(days=1), now + timedelta(days=15))


def test_the_window_bounds_themselves_are_accepted() -> None:
    """One hour and fourteen days are inside the window."""
    now = timezone.now()
    short_start, short_end = deadline_validator(
        now + timedelta(minutes=5), now + timedelta(hours=1, seconds=1), now=now
    )
    long_start, long_end = deadline_validator(
        now + timedelta(days=1), now + timedelta(days=14, seconds=-1), now=now
    )

    assert short_start < short_end
    assert long_start < long_end
    assert short_end - now >= timedelta(hours=1)
    assert long_end - now <= timedelta(days=14)


def test_an_unreadable_deadline_isassert_value_refused() -> None:
    """A deadline the validator cannot place in time cannot be enforced."""
    assert_value_refused(deadline_validator, "tomorrow", timezone.now() + timedelta(days=1))


# --- the locked two kilometre boundary ---------------------------------------


@pytest.mark.parametrize("radius", [2, 2.0])
def test_the_search_radius_is_the_locked_value(radius: float) -> None:
    """Two kilometres is the MVP boundary and cannot be widened by a caller."""
    assert radius_km_validator(radius) == 2


@pytest.mark.parametrize("radius", [1, 3, 2.5, 0, -2, "2"])
def test_any_other_search_radius_isassert_value_refused(radius: object) -> None:
    """A different radius would silently change a locked product decision."""
    assert_value_refused(radius_km_validator, radius)


@pytest.mark.parametrize("distance", [0, 1.5, 2])
def test_a_distance_ceiling_inside_the_boundary_is_accepted(distance: float) -> None:
    """Narrowing the search is allowed; widening it past the boundary is not."""
    assert distance_max_km_validator(distance) == distance


@pytest.mark.parametrize("distance", [2.1, 5, -0.5, "1"])
def test_a_distance_ceiling_outside_the_boundary_isassert_value_refused(distance: object) -> None:
    """A ceiling above the radius would return quests the boundary excludes."""
    assert_value_refused(distance_max_km_validator, distance)


# --- device accuracy ---------------------------------------------------------


@pytest.mark.parametrize("accuracy", [None, 0, 12, 5000])
def test_a_plausible_device_accuracy_is_accepted(accuracy: int | None) -> None:
    """Accuracy is optional, and a coarse fix is still a fix."""
    assert accuracy_m_validator(accuracy) == accuracy


@pytest.mark.parametrize("accuracy", [-1, 5001, 12.5, "12"])
def test_an_implausible_device_accuracy_isassert_value_refused(accuracy: object) -> None:
    """A negative or absurd accuracy is noise, not a measurement."""
    assert_value_refused(accuracy_m_validator, accuracy)
