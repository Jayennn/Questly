"""HTTP health check for local development and deployment probes."""

from django.test import Client


def test_health(client: Client) -> None:
    """The health endpoint reports service availability without a database query."""
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
