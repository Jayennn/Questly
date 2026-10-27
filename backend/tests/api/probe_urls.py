"""Synthetic mutating and fault routes used only by API infrastructure tests.

`WriteProbeView` declares no `permission_classes`, so the configured default
gate decides — removing `AccountGate` from `DEFAULT_PERMISSION_CLASSES` would
let a suspended account receive 200 on this route. It declares its capability
because an undeclared write is refused as a configuration error.
"""

from __future__ import annotations

import uuid

from django.urls import include, path
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.idempotency import idempotent
from apps.accounts.permissions import Capability


class WriteProbeView(APIView):
    """A write-shaped endpoint with nothing but the default policy."""

    capability = Capability.WRITE

    def post(self, request: Request) -> Response:
        """Return a minimal success payload when the default gate allows the write."""
        return Response({"ok": True})


class BoomView(APIView):
    """A view that raises an unhandled exception to exercise the 500 handler.

    Authentication and the gate are switched off so the fault, rather than an
    anonymous 401 refusal, reaches the exception handler.
    """

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        """Raise an unexpected runtime error containing sensitive-looking text."""
        raise RuntimeError("probe exploded with a stack trace and a SELECT statement")


class IdempotentProbeView(APIView):
    """A required-key mutation, wrapped by the reusable decorator only."""

    capability = Capability.WRITE

    # The probe creates a fresh response per call and owns no prior resource, so
    # it has nothing to re-authorize on replay.
    @idempotent("probe.write", resource_scoped=False)
    def post(self, request: Request) -> Response:
        """Return a freshly generated call identifier for idempotency replay tests."""
        return Response({"call_id": str(uuid.uuid4())}, status=201)


urlpatterns = [
    path("probe/write", WriteProbeView.as_view(), name="probe-write"),
    path("probe/boom", BoomView.as_view(), name="probe-boom"),
    path("probe/idempotent", IdempotentProbeView.as_view(), name="probe-idempotent"),
    # Mounted under the same prefix as the real configuration, because the apps
    # declare their paths relative to it.
    path("api/", include("apps.accounts.urls")),
]
