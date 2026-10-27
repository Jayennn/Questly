"""Framework-generated refusals must obey the same error envelope as domain errors.

Every non-2xx response from DRF or Django — a malformed body, an unsupported
content type, an unacceptable Accept header, a disallowed method, or an unknown
route — must arrive in the JSON error envelope with a catalogued error code and
matching HTTP status.
"""

import json
from typing import Any, cast

import pytest
from django.test import Client


@pytest.fixture
def verified_token(client: Client) -> str:
    """An authenticated token, so refusals come from the framework not the gate."""
    response = client.post(
        "/api/auth/register",
        json.dumps(
            {
                "email": "framework@example.com",
                "phone_number": "+6281234500001",
                "password": "campus123",
                "full_name": "Framework Case",
            }
        ),
        content_type="application/json",
    )
    assert response.status_code == 201
    return cast("str", response.json()["access_token"])


def _assert_envelope(response: Any, *, code: str, status: int) -> None:
    """Assert that a response is JSON and carries the expected error code and status."""
    assert response.status_code == status
    assert response["Content-Type"].startswith("application/json")
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert body["error"]["request_id"]


@pytest.mark.django_db
def test_a_malformed_json_body_is_a_validation_error(client: Client, verified_token: str) -> None:
    """Verify that a malformed JSON request body returns 400 VALIDATION_ERROR."""
    response = client.post(
        "/api/users/me",
        "{not json",
        content_type="application/json",
        headers={"Authorization": f"Bearer {verified_token}"},
    )

    _assert_envelope(response, code="VALIDATION_ERROR", status=400)


@pytest.mark.django_db
def test_an_unsupported_content_type_is_a_file_type_error(client: Client) -> None:
    """Verify that an unsupported Content-Type header returns 415 UNSUPPORTED_FILE_TYPE.

    Login is used because it accepts a POST body, so the refusal comes from
    content negotiation rather than from the method.
    """
    response = client.post(
        "/api/auth/login",
        "plain",
        content_type="text/plain",
    )

    _assert_envelope(response, code="UNSUPPORTED_FILE_TYPE", status=415)


@pytest.mark.django_db
def test_an_unacceptable_accept_header_is_served_as_json(
    client: Client, verified_token: str
) -> None:
    """Verify that an unacceptable Accept header is ignored and served as JSON.

    Refusing with 406 would both emit an undocumented HTTP status and hide
    the response from a client that merely sent a browser's default header.
    """
    response = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {verified_token}", "Accept": "text/html"},
    )

    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
    assert response.json()["email"] == "framework@example.com"


@pytest.mark.django_db
def test_a_disallowed_method_stays_inside_the_documented_status_table(
    client: Client, verified_token: str
) -> None:
    """Verify that an unsupported HTTP method returns 400 VALIDATION_ERROR, not 405."""
    response = client.delete("/api/users/me", headers={"Authorization": f"Bearer {verified_token}"})

    assert response.status_code == 400
    assert response["Content-Type"].startswith("application/json")
    assert set(response.json()) == {"error"}
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_an_unknown_route_returns_the_envelope_not_an_html_page(
    client: Client, verified_token: str
) -> None:
    """Verify that an unknown route returns a 404 RESOURCE_NOT_FOUND JSON envelope."""
    response = client.get(
        "/api/does-not-exist", headers={"Authorization": f"Bearer {verified_token}"}
    )

    _assert_envelope(response, code="RESOURCE_NOT_FOUND", status=404)
