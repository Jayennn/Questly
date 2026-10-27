"""`xp_to_next_level` is computed from the locked level threshold table.

`LEVEL_XP_THRESHOLDS` is locked configuration mapping levels 1 through 10 to
their cumulative XP thresholds, so remaining XP to the next level is computed
directly from configured thresholds and returns null at the maximum level.
"""

import json
from typing import cast

import pytest
from django.conf import settings
from django.test import Client

from apps.accounts.models import User

LOCKED_THRESHOLDS = {
    1: 0,
    2: 30,
    3: 80,
    4: 150,
    5: 250,
    6: 400,
    7: 600,
    8: 850,
    9: 1150,
    10: 1500,
}


@pytest.fixture
def token(client: Client) -> str:
    """Register a test user and return their access token."""
    response = client.post(
        "/api/auth/register",
        json.dumps(
            {
                "email": "threshold@example.com",
                "phone_number": "+6281234500002",
                "password": "campus123",
                "full_name": "Threshold Case",
            }
        ),
        content_type="application/json",
    )
    assert response.status_code == 201
    return cast("str", response.json()["access_token"])


def test_the_locked_threshold_table_is_configuration() -> None:
    """Verify that LEVEL_XP_THRESHOLDS in settings matches the locked threshold map."""
    assert settings.LEVEL_XP_THRESHOLDS == LOCKED_THRESHOLDS


@pytest.mark.django_db
def test_a_level_one_account_is_thirty_xp_from_level_two(client: Client, token: str) -> None:
    """A fresh account is level 1 with 0 XP, so the next threshold is 30."""
    response = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    body = response.json()
    assert body["level"] == 1
    assert body["xp"] == 0
    assert body["xp_to_next_level"] == 30


@pytest.mark.django_db
def test_the_remainder_is_measured_from_the_current_xp(client: Client, token: str) -> None:
    """Mid-level progress subtracts the earned XP from the next threshold."""
    User.objects.update(level=2, xp=10)

    response = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})

    assert response.json()["xp_to_next_level"] == 70


@pytest.mark.django_db
def test_the_top_configured_level_has_no_next_threshold(client: Client, token: str) -> None:
    """Verify that xp_to_next_level is null when the user reaches the maximum level."""
    User.objects.update(level=10, xp=1500)

    response = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})

    assert response.json()["xp_to_next_level"] is None
