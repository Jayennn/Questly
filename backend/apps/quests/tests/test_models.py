"""Model-level invariants for Quest.

These are the rules the database enforces, not the rules the API will enforce:
money bounds, time ordering, and coordinate bounds. A rule that lives only in a
serializer disappears the moment something else writes to the table, so each one
here is asserted against the schema rather than against a form.
"""

from datetime import timedelta
from decimal import Decimal
from itertools import count

from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from apps.quests.enums import QuestCategory, QuestStatus
from apps.quests.models import Quest
from apps.users.models import User

_USER_SEQUENCE = count(1)


def make_user(email: str | None = None) -> User:
    """A user with unique identifiers.

    Email and phone are unique in the schema, so a fixed literal would let each
    test create exactly one user. A counter keeps the fixtures repeatable.
    """
    index = next(_USER_SEQUENCE)
    return User.objects.create(
        username=f"giver{index}",
        email=email or f"giver{index}@questly.app",
        phone_number=f"+628000000{index:04d}",
        password="x",
        is_email_verified=True,
    )


def make_quest(**overrides) -> Quest:
    now = timezone.now()
    fields = {
        "quest_giver": make_user(),
        "title": "Buy medicine at the pharmacy",
        "description": "Please buy two boxes of metformin at the pharmacy.",
        "category": QuestCategory.BUY_ON_BEHALF,
        "payment_amount": 50_000,
        "minimum_level": 2,
        "latitude": Decimal("-7.771234"),
        "longitude": Decimal("110.377890"),
        "start_by": now + timedelta(hours=6),
        "expires_at": now + timedelta(days=1),
    }
    fields.update(overrides)
    return Quest.objects.create(**fields)


class QuestDefaultsTests(TestCase):
    def test_a_new_quest_is_open(self) -> None:
        quest = make_quest()

        self.assertEqual(quest.status, QuestStatus.OPEN)

    def test_minimum_level_defaults_to_one_when_not_given(self) -> None:
        now = timezone.now()
        quest = Quest.objects.create(
            quest_giver=make_user(),
            title="Collect a parcel",
            description="Collect the parcel from the post office.",
            category=QuestCategory.DELIVER_OR_COLLECT,
            payment_amount=20_000,
            latitude=Decimal("-7.771234"),
            longitude=Decimal("110.377890"),
            start_by=now + timedelta(hours=6),
            expires_at=now + timedelta(days=1),
        )

        self.assertEqual(quest.minimum_level, 1)

    def test_str_names_the_title_and_status(self) -> None:
        quest = make_quest()

        self.assertEqual(str(quest), "Buy medicine at the pharmacy (open)")


class QuestConstraintTests(TestCase):
    def assert_rejected(self, **overrides) -> None:
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_quest(**overrides)

    def test_deadline_must_be_after_start_by(self) -> None:
        now = timezone.now()

        self.assert_rejected(
            start_by=now + timedelta(days=2),
            expires_at=now + timedelta(days=1),
        )

    def test_deadline_equal_to_start_by_is_rejected(self) -> None:
        now = timezone.now() + timedelta(hours=6)

        self.assert_rejected(start_by=now, expires_at=now)

    def test_payment_below_the_floor_is_rejected(self) -> None:
        self.assert_rejected(payment_amount=9_999)

    def test_payment_above_the_ceiling_is_rejected(self) -> None:
        self.assert_rejected(payment_amount=5_000_001)

    def test_payment_at_each_bound_is_accepted(self) -> None:
        self.assertEqual(make_quest(payment_amount=10_000).payment_amount, 10_000)
        self.assertEqual(make_quest(payment_amount=5_000_000).payment_amount, 5_000_000)

    def test_minimum_level_outside_one_to_fifty_is_rejected(self) -> None:
        self.assert_rejected(minimum_level=0)
        self.assert_rejected(minimum_level=51)

    def test_latitude_outside_the_poles_is_rejected(self) -> None:
        self.assert_rejected(latitude=Decimal("90.000001"))
        self.assert_rejected(latitude=Decimal("-90.000001"))

    def test_longitude_outside_the_antimeridian_is_rejected(self) -> None:
        self.assert_rejected(longitude=Decimal("180.000001"))
        self.assert_rejected(longitude=Decimal("-180.000001"))

    def test_coordinates_at_the_extremes_are_accepted(self) -> None:
        quest = make_quest(latitude=Decimal(90), longitude=Decimal(-180))

        self.assertEqual(quest.latitude, Decimal(90))


class QuestOwnershipTests(TestCase):
    def test_a_user_cannot_be_deleted_while_owning_a_quest(self) -> None:
        quest = make_quest()

        with self.assertRaises(ProtectedError), transaction.atomic():
            quest.quest_giver.delete()

    def test_a_user_owns_many_quests(self) -> None:
        giver = make_user()
        make_quest(quest_giver=giver)
        make_quest(quest_giver=giver, title="Collect a parcel")

        # Queried through Quest rather than the `quests` reverse accessor:
        # django-stubs cannot infer a reverse relation declared in another app.
        self.assertEqual(Quest.objects.filter(quest_giver=giver).count(), 2)


class QuestEnumTests(TestCase):
    def test_the_status_vocabulary_is_closed_and_matches_the_contract(self) -> None:
        # A client branches on these strings, so a rename is a breaking change.
        self.assertEqual(
            QuestStatus.values,
            [
                "open",
                "applied",
                "accepted",
                "in_progress",
                "completed",
                "paid",
                "cancelled",
                "expired",
            ],
        )

    def test_draft_is_not_persistable(self) -> None:
        # The form phase is client-side; a stored draft would be a state no
        # endpoint can return.
        self.assertNotIn("draft", QuestStatus.values)

    def test_the_category_vocabulary_is_the_seven_permitted_categories(self) -> None:
        self.assertEqual(
            QuestCategory.values,
            [
                "deliver_or_collect",
                "buy_on_behalf",
                "light_physical_assistance",
                "queue_or_wait",
                "tutoring",
                "cleaning",
                "light_technical_assistance",
            ],
        )
