"""Fixtures and a typed client for the quest endpoint tests."""

import json
import uuid
from datetime import timedelta
from decimal import Decimal
from itertools import count
from typing import Any, cast

from django.contrib.auth.hashers import make_password
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.quests.enums import QuestCategory
from apps.quests.models import Quest
from apps.users.enums import VerificationStatus
from apps.users.models import User
from config.testing import ThrottleIsolatedTestCase

PASSWORD = "Password123!"
_SEQUENCE = count(1)

# A campus reference point in Yogyakarta. One degree of latitude is ~111 km, so
# 0.005 degrees is ~0.55 km and 0.03 degrees is ~3.3 km.
BASE_LATITUDE = Decimal("-7.771234")
BASE_LONGITUDE = Decimal("110.377890")


def fund(user: User, amount: str = "1000000") -> None:
    """Give a user spendable funds.

    Publishing holds escrow, so a test that publishes without funding its Quest
    Giver is testing the 402 rather than the thing it meant to test.
    """
    from decimal import Decimal

    from apps.wallet.services import credit

    credit(
        user,
        Decimal(amount),
        idempotency_key=f"top_up:test:{user.id}",
    )


def make_user(*, verified: bool = True) -> User:
    index = next(_SEQUENCE)
    return User.objects.create(
        username=f"user{index}",
        email=f"user{index}@questly.app",
        phone_number=f"+62812345{index:05d}",
        password=make_password(PASSWORD),
        is_email_verified=True,
        verification_status=(
            VerificationStatus.VERIFIED if verified else VerificationStatus.UNVERIFIED
        ),
    )


def make_quest(giver: User, **overrides: Any) -> Quest:
    now = timezone.now()
    fields: dict[str, Any] = {
        "quest_giver": giver,
        "title": "Buy medicine at the pharmacy",
        "description": "Please buy two boxes of metformin at the pharmacy.",
        "category": QuestCategory.BUY_ON_BEHALF,
        "payment_amount": 50_000,
        "minimum_level": 1,
        "latitude": BASE_LATITUDE,
        "longitude": BASE_LONGITUDE,
        "start_by": now + timedelta(hours=6),
        "expires_at": now + timedelta(days=1),
    }
    fields.update(overrides)
    return Quest.objects.create(**fields)


def publish_body(**overrides: Any) -> dict[str, Any]:
    now = timezone.now()
    body: dict[str, Any] = {
        "title": "Buy medicine at the pharmacy",
        "description": "Please buy two boxes of metformin at the pharmacy.",
        "category": "buy_on_behalf",
        "location": {
            "latitude": str(BASE_LATITUDE),
            "longitude": str(BASE_LONGITUDE),
        },
        "payment_amount": 50_000,
        "minimum_level": 2,
        "start_by": (now + timedelta(hours=6)).isoformat(),
        "expires_at": (now + timedelta(days=1)).isoformat(),
    }
    body.update(overrides)
    return body


def attach_evidence(quest: Quest, adventurer: User | None = None) -> Any:
    """Put one photo on a quest, without object storage.

    The row is what `complete_work` checks for, and it is what the evidence
    listing reads; the bytes live behind a key this helper invents. Tests about
    the lifecycle should not need a bucket to assert that a completion was
    allowed, and tests about upload go through the real service instead.
    """
    from apps.quests.models import QuestEvidence

    return QuestEvidence.objects.create(
        quest=quest,
        uploaded_by=adventurer or quest.quest_giver,
        object_key=f"evidence/{quest.id}/{uuid.uuid4()}.jpg",
        content_type="image/jpeg",
        byte_size=1024,
        width=800,
        height=600,
    )


class QuestApiMixin(ThrottleIsolatedTestCase):
    """rest_framework ships no type stubs, so the client methods are cast."""

    api: APIClient
    user: User

    def post(self, path: str, data: dict[str, Any]) -> HttpResponse:
        return cast(HttpResponse, self.api.post(path, data, format="json"))

    def get(self, path: str) -> HttpResponse:
        return cast(HttpResponse, self.api.get(path))

    def body(self, response: HttpResponse) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(response.content))

    def authenticate(self, user: User) -> None:
        response = self.post(
            "/api/v1/auth/login/", {"email": user.email, "password": PASSWORD}
        )
        self.assertEqual(response.status_code, 200)
        access = self.body(response)["data"]["tokens"]["access"]
        self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
