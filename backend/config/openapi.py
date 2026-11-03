"""Shared OpenAPI schema extensions and configuration for API documentation.

Provides the authentication scheme extension for session-aware JSON Web Tokens,
a custom AutoSchema for automatic endpoint tagging and idempotency header detection,
and standard response serializers for the universal JSON error envelope.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.openapi import AutoSchema
from drf_spectacular.plumbing import build_bearer_security_scheme_object
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse
from rest_framework import serializers

from apps.accounts.idempotency import IDEMPOTENCY_HEADER, IDEMPOTENCY_MARKER


class SessionAwareJWTScheme(OpenApiAuthenticationExtension):
    """Register Bearer JWT authentication for session-aware tokens."""

    target_class = "apps.accounts.permissions.SessionAwareJWTAuthentication"
    name = "jwtAuth"

    def get_security_definition(self, auto_schema: Any) -> dict[str, Any]:
        """Return the OpenAPI Bearer JWT security scheme definition."""
        return build_bearer_security_scheme_object(
            header_name="HTTP_AUTHORIZATION",
            token_prefix="Bearer",
            bearer_format="JWT",
        )


class QuestlyAutoSchema(AutoSchema):
    """Custom OpenAPI schema generator with automated tagging and idempotency discovery."""

    def get_tags(self) -> list[str]:
        """Derive endpoint tag from the path segment following the shared prefix."""
        tokenized = self._tokenize_path()
        if not tokenized:
            return ["general"]
        if tokenized[0] == "admin":
            return ["admin"]
        return [tokenized[0]]

    def get_override_parameters(self) -> list[Any]:
        """Append the required Idempotency-Key header when the view method requires it."""
        parameters = list(super().get_override_parameters())
        method_name = self.method.lower()
        method_handler = getattr(self.view, method_name, None)

        if method_handler and getattr(method_handler, IDEMPOTENCY_MARKER, False):
            has_idempotency = any(
                isinstance(param, OpenApiParameter)
                and param.name == IDEMPOTENCY_HEADER
                and param.location == OpenApiParameter.HEADER
                for param in parameters
            )
            if not has_idempotency:
                parameters.append(
                    OpenApiParameter(
                        name=IDEMPOTENCY_HEADER,
                        type=str,
                        location=OpenApiParameter.HEADER,
                        required=True,
                        description=(
                            "Client-generated key (8 to 128 printable ASCII characters) ensuring "
                            "that retryable mutations execute at most once."
                        ),
                    )
                )

        return parameters


class ErrorDetailSerializer(serializers.Serializer[Any]):
    """Standard error detail element identifying an offending field and issue."""

    field = serializers.CharField(
        required=False,
        help_text="The request field that failed validation, if applicable.",
    )
    issue = serializers.CharField(
        help_text="Description of the specific validation or domain issue.",
    )


class ErrorObjectSerializer(serializers.Serializer[Any]):
    """Standard error payload containing code, message, optional details, and request ID."""

    code = serializers.CharField(
        help_text="Machine-readable error code identifying the failure type.",
    )
    message = serializers.CharField(
        help_text="Human-readable explanation of the error.",
    )
    details = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        allow_null=True,
        help_text="Optional structured error details such as field-level validation issues.",
    )
    request_id = serializers.CharField(
        help_text="Correlation identifier assigned to the request.",
    )


class ErrorEnvelopeSerializer(serializers.Serializer[Any]):
    """Standard error response envelope wrapping all non-2xx responses."""

    error = ErrorObjectSerializer()


STANDARD_ERROR_RESPONSES: dict[int | str, Any] = {
    "4XX": OpenApiResponse(
        response=ErrorEnvelopeSerializer,
        description="Client error returned in the standard JSON envelope.",
    ),
    "5XX": OpenApiResponse(
        response=ErrorEnvelopeSerializer,
        description="Server error returned in the standard JSON envelope.",
    ),
}

CURSOR_PAGINATION_PARAMETERS: list[OpenApiParameter] = [
    OpenApiParameter(
        name="cursor",
        type=str,
        location=OpenApiParameter.QUERY,
        required=False,
        description="Opaque pagination cursor referencing a position in the ordered result set.",
    ),
    OpenApiParameter(
        name="limit",
        type=int,
        location=OpenApiParameter.QUERY,
        required=False,
        description="Maximum number of items to return per page (default 20, max 100).",
    ),
]

PAGE_PAGINATION_PARAMETERS: list[OpenApiParameter] = [
    OpenApiParameter(
        name="page",
        type=int,
        location=OpenApiParameter.QUERY,
        required=False,
        description="One-based page number to retrieve.",
    ),
    OpenApiParameter(
        name="page_size",
        type=int,
        location=OpenApiParameter.QUERY,
        required=False,
        description="Number of items to return per page (default 20, max 100).",
    ),
]
