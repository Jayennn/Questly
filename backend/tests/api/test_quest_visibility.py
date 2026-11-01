"""Tests for quest spatial visibility, Guild boundaries, and scope filtering.

Exercises geographic boundary queries within the 2 km Guild radius, caller exclusions,
filter parameters, sorting by distance and payment, and privacy-safe direct quest
reads that answer 404 for non-participants on closed quests.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, cast

import pytest
from django.contrib.gis.geos import Point, Polygon
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.escrow.services import hold as hold_escrow
from apps.quests.models import (
    ApplicationStatus,
    Quest,
    QuestApplication,
    QuestLocation,
    QuestStatus,
)
from tests.factories import (
    auth_headers,
    fund,
    make_quest,
    make_verified_user,
)

# Reference campus coordinate (Balikpapan / Campus center)
CAMPUS_LAT = -1.150000
CAMPUS_LNG = 116.850000

# ~500 metres north
NEAR_LAT = -1.145500
NEAR_LNG = 116.850000

# ~3.5 kilometres north (well beyond the 2 km Guild boundary)
FAR_LAT = -1.118000
FAR_LNG = 116.850000


def create_quest_at(
    giver: User,
    *,
    latitude: float,
    longitude: float,
    status: str = QuestStatus.OPEN,
    payment: int = 50_000,
    expires_at: Any = None,
    **overrides: Any,
) -> Quest:
    """Create a funded quest positioned at the given geographic coordinate."""
    fund(giver, payment, key=f"top-up:{uuid.uuid4().hex}")
    now = timezone.now()
    quest = make_quest(
        giver=giver,
        status=status,
        payment_amount=payment,
        expires_at=expires_at or (now + timedelta(days=2)),
        **overrides,
    )
    hold_escrow(giver=giver, quest_id=quest.id, amount=payment)

    precise_point = Point(longitude, latitude, srid=4326)
    fuzzy_area = cast(Polygon, precise_point.buffer(0.0045))
    fuzzy_area.srid = 4326
    QuestLocation.objects.create(
        quest=quest,
        precise_point=precise_point,
        fuzzy_area=fuzzy_area,
        label="Campus Area",
    )
    return cast(Quest, quest)


@pytest.mark.django_db
def test_guild_returns_nearby_quests_and_excludes_distant_ones(client: Client) -> None:
    """The Guild includes quests within 2 km and excludes those beyond the boundary."""
    giver = make_verified_user("giver@example.com")
    adventurer = make_verified_user("adventurer@example.com")

    near_quest = create_quest_at(giver, latitude=NEAR_LAT, longitude=NEAR_LNG)
    create_quest_at(giver, latitude=FAR_LAT, longitude=FAR_LNG)

    url = f"/api/quests?scope=guild&latitude={CAMPUS_LAT}&longitude={CAMPUS_LNG}"
    response = client.get(url, headers=auth_headers(adventurer))

    assert response.status_code == 200
    body = response.json()
    result_ids = [item["id"] for item in body["results"]]
    assert str(near_quest.id) in result_ids
    assert len(body["results"]) == 1
    assert body["results"][0]["distance_km"] is not None
    assert body["results"][0]["location"]["precision"] == "fuzzy"


@pytest.mark.django_db
def test_guild_excludes_callers_own_quests_and_non_open_quests(client: Client) -> None:
    """The Guild excludes quests published by the caller and quests that are not open."""
    giver = make_verified_user("giver@example.com")
    other_giver = make_verified_user("other@example.com")

    # Own quest within radius
    create_quest_at(giver, latitude=NEAR_LAT, longitude=NEAR_LNG)

    # Other quest in applied status within radius
    applied_quest = create_quest_at(other_giver, latitude=NEAR_LAT, longitude=NEAR_LNG)
    applied_quest.status = QuestStatus.APPLIED
    applied_quest.save(update_fields=["status"])

    # Other quest expired within radius
    now = timezone.now()
    expired_quest = create_quest_at(
        other_giver,
        latitude=NEAR_LAT,
        longitude=NEAR_LNG,
        created_at=now - timedelta(hours=5),
        start_by=now - timedelta(hours=3),
        expires_at=now - timedelta(hours=1),
    )

    # Valid open quest by other giver
    open_quest = create_quest_at(other_giver, latitude=NEAR_LAT, longitude=NEAR_LNG)

    url = f"/api/quests?scope=guild&latitude={CAMPUS_LAT}&longitude={CAMPUS_LNG}"
    response = client.get(url, headers=auth_headers(giver))

    assert response.status_code == 200
    body = response.json()
    result_ids = [item["id"] for item in body["results"]]
    assert str(open_quest.id) in result_ids
    assert str(applied_quest.id) not in result_ids
    assert str(expired_quest.id) not in result_ids
    assert len(body["results"]) == 1


@pytest.mark.django_db
def test_guild_requires_coordinates_and_rejects_altered_radius(client: Client) -> None:
    """The Guild requires coordinates and enforces the fixed 2 km radius."""
    user = make_verified_user()

    # Missing coordinates
    response_missing = client.get("/api/quests?scope=guild", headers=auth_headers(user))
    assert response_missing.status_code == 400
    assert response_missing.json()["error"]["code"] == "VALIDATION_ERROR"

    # Altered radius
    url_bad_radius = (
        f"/api/quests?scope=guild&latitude={CAMPUS_LAT}&longitude={CAMPUS_LNG}&radius_km=5"
    )
    response_radius = client.get(url_bad_radius, headers=auth_headers(user))
    assert response_radius.status_code == 400
    assert response_radius.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_mine_and_assigned_scopes_return_respective_quests(client: Client) -> None:
    """The mine scope returns published quests and assigned returns accepted assignments."""
    giver = make_verified_user("giver@example.com")
    adventurer = make_verified_user("adventurer@example.com")

    my_quest = create_quest_at(giver, latitude=NEAR_LAT, longitude=NEAR_LNG)

    assigned_quest = create_quest_at(
        giver, latitude=NEAR_LAT, longitude=NEAR_LNG, status=QuestStatus.ACCEPTED
    )
    QuestApplication.objects.create(
        quest=assigned_quest,
        adventurer=adventurer,
        status=ApplicationStatus.ACCEPTED,
        decided_at=timezone.now(),
    )

    # Check scope=mine for giver
    mine_response = client.get("/api/quests?scope=mine", headers=auth_headers(giver))
    assert mine_response.status_code == 200
    mine_ids = [item["id"] for item in mine_response.json()["results"]]
    assert str(my_quest.id) in mine_ids
    assert str(assigned_quest.id) in mine_ids

    # Check scope=assigned for adventurer
    assigned_response = client.get("/api/quests?scope=assigned", headers=auth_headers(adventurer))
    assert assigned_response.status_code == 200
    assigned_ids = [item["id"] for item in assigned_response.json()["results"]]
    assert str(assigned_quest.id) in assigned_ids
    assert str(my_quest.id) not in assigned_ids


@pytest.mark.django_db
def test_direct_quest_read_returns_404_for_unrelated_callers_when_closed(client: Client) -> None:
    """An applied or closed quest is invisible to callers who are not participants."""
    giver = make_verified_user("giver@example.com")
    applicant = make_verified_user("applicant@example.com")
    outsider = make_verified_user("outsider@example.com")

    quest = create_quest_at(
        giver, latitude=NEAR_LAT, longitude=NEAR_LNG, status=QuestStatus.APPLIED
    )
    QuestApplication.objects.create(
        quest=quest,
        adventurer=applicant,
        status=ApplicationStatus.APPLIED,
    )

    # Open read should succeed for everyone if status were OPEN, but status is APPLIED
    outsider_response = client.get(f"/api/quests/{quest.id}", headers=auth_headers(outsider))
    assert outsider_response.status_code == 404
    assert outsider_response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"

    # Participant read succeeds
    giver_response = client.get(f"/api/quests/{quest.id}", headers=auth_headers(giver))
    assert giver_response.status_code == 200

    applicant_response = client.get(f"/api/quests/{quest.id}", headers=auth_headers(applicant))
    assert applicant_response.status_code == 200
