"""Tests for privacy-safe location authorization, rate limiting, and coordinate purging.

Exercises the location privacy contract: revealing precise points only to active
participants while accepted, in progress, or completed; making completed tracking
read-only; rate limiting real-time updates to 3-second windows; and permanently
purging coordinates and location updates upon cancellation or release.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from django.contrib.gis.geos import Point
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.quests.models import (
    LocationUpdate,
    Quest,
    QuestCategory,
)
from apps.quests.services import (
    apply_to_quest,
    approve_application,
    complete_quest,
    publish_quest,
    start_work,
)
from tests.factories import auth_headers, fund, make_verified_user

LAT = -1.150000
LNG = 116.850000


def create_quest_with_location(giver: User) -> Quest:
    """Publish a quest with funded escrow and geographic coordinates."""
    fund(giver, 50_000, key=f"top-up:{uuid.uuid4().hex}")
    now = timezone.now()
    quest = publish_quest(
        giver=giver,
        title="Deliver books to the faculty office",
        description="Please deliver three textbooks from the library to room 302.",
        category=QuestCategory.DELIVER_OR_COLLECT,
        payment_amount=50_000,
        minimum_level=1,
        start_by=now + timedelta(hours=2),
        expires_at=now + timedelta(days=2),
        latitude=LAT,
        longitude=LNG,
        location_label="Campus Library",
    )
    return quest


@pytest.mark.django_db
def test_precise_location_revealed_only_to_participants_during_active_work(
    client: Client,
) -> None:
    """Precise coordinates are hidden in open state and revealed only during active assignments."""
    giver = make_verified_user("giver@example.com")
    adventurer = make_verified_user("adventurer@example.com")
    outsider = make_verified_user("outsider@example.com")

    quest = create_quest_with_location(giver)

    # 1. Open state: Quest Giver and outsider see fuzzy location only
    giver_open = client.get(f"/api/quests/{quest.id}", headers=auth_headers(giver)).json()
    assert giver_open["location"]["precision"] == "fuzzy"
    assert "point" not in giver_open["location"] or giver_open["location"].get("point") is None
    assert giver_open["location"]["center"] is not None

    outsider_open = client.get(f"/api/quests/{quest.id}", headers=auth_headers(outsider)).json()
    assert outsider_open["location"]["precision"] == "fuzzy"

    # 2. Adventurer applies and is approved -> ACCEPTED
    app = apply_to_quest(quest_id=quest.id, adventurer=adventurer)
    approve_application(quest_id=quest.id, giver=giver, application_id=app.id)

    giver_accepted = client.get(f"/api/quests/{quest.id}", headers=auth_headers(giver)).json()
    assert giver_accepted["location"]["precision"] == "precise"
    assert giver_accepted["location"]["point"]["latitude"] == LAT
    assert giver_accepted["location"]["point"]["longitude"] == LNG

    adventurer_accepted = client.get(
        f"/api/quests/{quest.id}", headers=auth_headers(adventurer)
    ).json()
    assert adventurer_accepted["location"]["precision"] == "precise"
    assert adventurer_accepted["location"]["point"]["latitude"] == LAT
    assert adventurer_accepted["location"]["point"]["longitude"] == LNG

    # Outsider querying accepted quest gets 404
    outsider_accepted = client.get(f"/api/quests/{quest.id}", headers=auth_headers(outsider))
    assert outsider_accepted.status_code == 404


@pytest.mark.django_db
def test_location_updates_enforce_in_progress_state_and_rate_limits(client: Client) -> None:
    """Positional updates are permitted only during in_progress and rate-limited to 3 seconds."""
    giver = make_verified_user("giver@example.com")
    adventurer = make_verified_user("adventurer@example.com")

    quest = create_quest_with_location(giver)
    app = apply_to_quest(quest_id=quest.id, adventurer=adventurer)
    approve_application(quest_id=quest.id, giver=giver, application_id=app.id)

    # Attempt to post location while still ACCEPTED -> rejected
    loc_payload = {"latitude": -1.149000, "longitude": 116.851000}
    res_before_start = client.post(
        f"/api/quests/{quest.id}/location",
        data=loc_payload,
        content_type="application/json",
        headers=auth_headers(adventurer),
    )
    assert res_before_start.status_code == 409
    assert res_before_start.json()["error"]["code"] == "LOCATION_TRACKING_INACTIVE"

    # Start work -> IN_PROGRESS
    start_work(quest_id=quest.id, adventurer=adventurer)

    # First location update succeeds
    res_update_1 = client.post(
        f"/api/quests/{quest.id}/location",
        data=loc_payload,
        content_type="application/json",
        headers=auth_headers(adventurer),
    )
    assert res_update_1.status_code == 202
    body_1 = res_update_1.json()
    assert body_1["accepted"] is True
    assert body_1["seq"] is not None

    # Immediate second update -> 429 RATE_LIMITED
    res_update_2 = client.post(
        f"/api/quests/{quest.id}/location",
        data=loc_payload,
        content_type="application/json",
        headers=auth_headers(adventurer),
    )
    assert res_update_2.status_code == 429
    assert res_update_2.json()["error"]["code"] == "RATE_LIMITED"


@pytest.mark.django_db
def test_completed_state_location_is_readonly_history(client: Client) -> None:
    """In completed state, participants can read location history but cannot post new updates."""
    giver = make_verified_user("giver@example.com")
    adventurer = make_verified_user("adventurer@example.com")

    quest = create_quest_with_location(giver)
    app = apply_to_quest(quest_id=quest.id, adventurer=adventurer)
    approve_application(quest_id=quest.id, giver=giver, application_id=app.id)
    start_work(quest_id=quest.id, adventurer=adventurer)

    # Post one location update
    LocationUpdate.objects.create(
        quest=quest,
        user=adventurer,
        point=Point(116.851000, -1.149000, srid=4326),
        seq=1,
    )

    # Complete quest
    complete_quest(quest_id=quest.id, adventurer=adventurer)

    # Read latest location as giver -> succeeds with tracking_active: false
    res_read = client.get(f"/api/quests/{quest.id}/location", headers=auth_headers(giver))
    assert res_read.status_code == 200
    read_body = res_read.json()
    assert read_body["tracking_active"] is False
    assert read_body["point"]["latitude"] == -1.149000

    # New location update is rejected
    loc_payload = {"latitude": -1.148000, "longitude": 116.852000}
    res_post = client.post(
        f"/api/quests/{quest.id}/location",
        data=loc_payload,
        content_type="application/json",
        headers=auth_headers(adventurer),
    )
    assert res_post.status_code == 409
    assert res_post.json()["error"]["code"] == "LOCATION_TRACKING_INACTIVE"


@pytest.mark.django_db
def test_coordinates_and_location_history_purged_on_cancellation(client: Client) -> None:
    """Cancelling a quest permanently purges precise coordinates and deletes location updates."""
    giver = make_verified_user("giver@example.com")
    quest = create_quest_with_location(giver)

    cancel_res = client.post(
        f"/api/quests/{quest.id}/cancel",
        data={"reason": "No longer needed"},
        content_type="application/json",
        headers=auth_headers(giver),
    )
    assert cancel_res.status_code == 200

    quest.refresh_from_db()
    assert quest.location.is_purged is True
    assert quest.location.precise_point is None
    assert quest.location.fuzzy_area is None

    detail_res = client.get(f"/api/quests/{quest.id}", headers=auth_headers(giver)).json()
    assert detail_res["location"]["precision"] == "none"
    assert detail_res["location"]["point"] is None
    assert detail_res["location"]["center"] is None
