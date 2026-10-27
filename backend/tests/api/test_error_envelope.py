"""Tests for the standard error envelope, validation details, and request IDs."""

from __future__ import annotations

import logging
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client, override_settings

from config.exceptions import (
    serializer_details,
)

CONTRACT_PATH = Path(settings.BASE_DIR).parent / "docs" / "api-contract.md"


# ---------------------------------------------------------------------------
# Error envelope and validation details
# ---------------------------------------------------------------------------


def test_validation_details_use_dot_notation_for_nested_objects() -> None:
    """Verify that nested object validation errors use dot-separated field paths."""
    details = serializer_details(
        {"location": {"latitude": ["must be a number"], "longitude": ["required"]}}
    )

    assert details == [
        {"field": "location.latitude", "issue": "must be a number"},
        {"field": "location.longitude", "issue": "required"},
    ]


def test_validation_details_use_zero_based_brackets_for_arrays() -> None:
    """Verify that array item validation errors use zero-based bracket indices."""
    details = serializer_details(
        {
            "evidence_files": [
                {"file": ["must be a JPEG, PNG, or WebP image"]},
                {"caption": ["must not exceed 200 characters"]},
            ]
        }
    )

    assert details == [
        {
            "field": "evidence_files[0].file",
            "issue": "must be a JPEG, PNG, or WebP image",
        },
        {
            "field": "evidence_files[1].caption",
            "issue": "must not exceed 200 characters",
        },
    ]


def test_validation_details_report_every_issue_on_every_field() -> None:
    """Verify that validation details emit one entry per issue on each failing field."""
    details = serializer_details(
        {
            "password": ["must be at least 8 characters", "must contain a digit"],
            "evidence_files": [{"file": ["required"]}, {"file": ["required"]}],
        }
    )

    assert details == [
        {"field": "password", "issue": "must be at least 8 characters"},
        {"field": "password", "issue": "must contain a digit"},
        {"field": "evidence_files[0].file", "issue": "required"},
        {"field": "evidence_files[1].file", "issue": "required"},
    ]


def test_validation_details_name_a_root_level_issue() -> None:
    """A non-field error still has to carry a field name."""
    assert serializer_details(["something is wrong"]) == [
        {"field": "non_field_errors", "issue": "something is wrong"}
    ]


@pytest.mark.django_db
@override_settings(ROOT_URLCONF="tests.api.probe_urls")
def test_an_unhandled_fault_returns_the_envelope_not_html() -> None:
    """Verify that an unhandled server fault returns a 500 JSON error envelope."""
    client = Client(raise_request_exception=False)

    response = client.get("/probe/boom", headers={"X-Request-Id": "fault-1"})

    assert response.status_code == 500
    assert response["Content-Type"].startswith("application/json")
    envelope = response.json()
    assert set(envelope) == {"error"}
    error = envelope["error"]
    assert set(error) == {"code", "message", "details", "request_id"}
    assert error["code"] == "INTERNAL_ERROR"
    assert error["details"] is None
    assert error["request_id"] == "fault-1"
    lowered = error["message"].lower()
    for leak in ("traceback", "select ", "password", "secret", "/app/"):
        assert leak not in lowered


@pytest.mark.django_db
@override_settings(ROOT_URLCONF="tests.api.probe_urls")
def test_an_unhandled_fault_is_logged_with_its_request_id(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The trace stays server-side, keyed by the id the client was given."""
    client = Client(raise_request_exception=False)

    with caplog.at_level(logging.ERROR):
        client.get("/probe/boom", headers={"X-Request-Id": "fault-2"})

    assert "fault-2" in caplog.text
    assert "probe exploded" in caplog.text


# ---------------------------------------------------------------------------
# X-Request-Id correlation header
# ---------------------------------------------------------------------------

REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")


def test_a_client_request_id_is_echoed_on_success(client: Client) -> None:
    """Verify that a valid client-supplied X-Request-Id is echoed on 2xx responses."""
    response = client.get("/api/health", headers={"X-Request-Id": "abc-123"})

    assert response.status_code == 200
    assert response["X-Request-Id"] == "abc-123"


def test_a_missing_request_id_is_regenerated(client: Client) -> None:
    """Verify that requests without X-Request-Id receive a newly generated header."""
    first = client.get("/api/health")
    second = client.get("/api/health")

    for response in (first, second):
        generated = response["X-Request-Id"]
        assert REQUEST_ID_PATTERN.match(generated)
    assert first["X-Request-Id"] != second["X-Request-Id"]


@pytest.mark.parametrize("supplied", ["x" * 400, "a b\nc", "bad/id", ""])
def test_an_unusable_request_id_is_regenerated(client: Client, supplied: str) -> None:
    """Verify that malformed or oversized X-Request-Id headers are replaced."""
    response = client.get("/api/health", headers={"X-Request-Id": supplied})

    generated = response["X-Request-Id"]
    assert generated != supplied
    assert REQUEST_ID_PATTERN.match(generated)


@pytest.mark.django_db
def test_the_envelope_and_the_header_carry_the_same_id(client: Client) -> None:
    """A support report quotes one id; both places must agree."""
    response = client.get("/api/users/me", headers={"X-Request-Id": "corr-9"})

    assert response.status_code == 401
    assert response["X-Request-Id"] == "corr-9"
    assert response.json()["error"]["request_id"] == "corr-9"
