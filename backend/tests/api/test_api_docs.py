"""Automated verification for OpenAPI schema generation and documentation endpoints.

The interactive documentation and its machine-readable schema must accurately
reflect the public API surface. Every published route must be documented,
schema generation must complete without warnings, and mutating operations that
require idempotency must declare the idempotency header parameter.
"""

from __future__ import annotations

import tempfile
from typing import Any

from django.core.management import call_command
from django.test import Client
from rest_framework.views import APIView

from tests.urlconf import published_routes


def test_schema_generates_without_warnings_or_validation_errors() -> None:
    """The OpenAPI generator must complete with zero warnings and pass schema validation."""
    with tempfile.NamedTemporaryFile(suffix=".yml") as tmp_file:
        call_command("spectacular", "--file", tmp_file.name, "--validate", "--fail-on-warn")


def test_schema_endpoint_returns_json_schema(client: Client) -> None:
    """The schema endpoint answers anonymous callers with OpenAPI JSON."""
    response = client.get("/api/schema")

    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/vnd.oai.openapi+json")
    data = response.json()
    assert data["openapi"].startswith("3.")
    assert "paths" in data
    assert data["info"]["title"] == "Questly API"


def test_swagger_ui_endpoint_serves_html(client: Client) -> None:
    """The documentation UI answers anonymous callers with the Swagger interface."""
    response = client.get("/api/docs")

    assert response.status_code == 200
    assert "text/html" in response["Content-Type"]
    assert b"swagger-ui" in response.content.lower()


def test_every_published_drf_route_is_documented_in_schema(client: Client) -> None:
    """Every public DRF endpoint must be present in the generated schema paths."""
    response = client.get("/api/schema")
    assert response.status_code == 200
    paths: dict[str, Any] = response.json().get("paths", {})

    excluded_paths = {
        "api/health",
        "api/schema",
        "api/docs",
    }

    for path_str, view in published_routes():
        if path_str in excluded_paths:
            continue
        # Only class-based APIView endpoints are expected in the DRF schema.
        if isinstance(view, type) and issubclass(view, APIView):
            schema_path = "/" + path_str
            # In Django URL syntax `<uuid:var>` or `<str:var>` translates to `{var}` in OpenAPI.
            normalized_parts: list[str] = []
            for part in schema_path.split("/"):
                if part.startswith("<") and part.endswith(">"):
                    var_name = part[1:-1].split(":")[-1]
                    normalized_parts.append(f"{{{var_name}}}")
                else:
                    normalized_parts.append(part)
            normalized_path = "/".join(normalized_parts)

            assert normalized_path in paths, (
                f"Route {path_str} (expected {normalized_path}) missing from schema paths"
            )


def test_idempotent_operations_declare_idempotency_key_header(client: Client) -> None:
    """Endpoints requiring an idempotency key must declare the header in the schema."""
    response = client.get("/api/schema")
    assert response.status_code == 200
    paths: dict[str, Any] = response.json().get("paths", {})

    idempotent_endpoints = [
        ("/api/quests", "post"),
        ("/api/wallet/topup", "post"),
        ("/api/wallet/withdraw", "post"),
    ]

    for path, method in idempotent_endpoints:
        operation = paths.get(path, {}).get(method)
        assert operation is not None, f"Missing operation {method.upper()} {path} in schema"
        parameters = operation.get("parameters", [])
        has_idempotency_header = any(
            param.get("name") == "Idempotency-Key"
            and param.get("in") == "header"
            and param.get("required") is True
            for param in parameters
        )
        assert has_idempotency_header, (
            f"Operation {method.upper()} {path} must declare required Idempotency-Key header"
        )
