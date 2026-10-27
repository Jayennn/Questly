"""The API is JSON-only; server-rendered HTML is never a response.

Every API response is served as `application/json`, and `406 Not Acceptable` is
not a valid response status, so an `Accept` header requesting HTML is ignored
rather than refused. No server-rendered HTML interface is enabled.
"""

import json

import pytest
from django.conf import settings
from django.test import Client


def test_drf_renders_json_only() -> None:
    """DRF is configured with the JSON renderer alone, never the browsable one."""
    assert settings.REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] == (
        "rest_framework.renderers.JSONRenderer",
    )


def test_content_negotiation_never_consults_the_accept_header() -> None:
    """The negotiator is pinned, so no `Accept` value can produce a 406."""
    assert (
        settings.REST_FRAMEWORK["DEFAULT_CONTENT_NEGOTIATION_CLASS"]
        == "config.negotiation.JSONOnlyContentNegotiation"
    )


@pytest.mark.django_db
def test_a_browser_accept_header_receives_json_not_a_refusal(client: Client) -> None:
    """A browser's default header must get a real response, not a 406.

    Asserting the content type alone is not enough: DRF's default negotiator
    answers this request with a refusal, and a refusal can still carry a
    JSON-ish body. The status is the assertion that proves the request was
    actually served.
    """
    client.post(
        "/api/auth/register",
        json.dumps(
            {
                "email": "browser@example.com",
                "phone_number": "+6281234500003",
                "password": "campus123",
                "full_name": "Browser Case",
            }
        ),
        content_type="application/json",
    )
    token = client.post(
        "/api/auth/login",
        json.dumps({"email": "browser@example.com", "password": "campus123"}),
        content_type="application/json",
    ).json()["access_token"]

    response = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {token}", "Accept": "text/html"},
    )

    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
    assert response.json()["email"] == "browser@example.com"
