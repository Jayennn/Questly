"""JSON-only content negotiation.

Every API response uses `application/json; charset=utf-8`, and the error status
catalogue does not include `406`. DRF's default negotiator honours the `Accept`
header and refuses with `406 Not Acceptable` when it cannot satisfy it, which
would both violate the JSON-only rule and emit an unsupported HTTP status.

The API has exactly one representation, so the honest behaviour is to serve it
regardless of what the caller asked for: a browser sending `Accept: text/html`
receives JSON, and the response is a real response rather than a refusal.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, cast

from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.renderers import BaseRenderer, JSONRenderer


class JSONOnlyContentNegotiation(DefaultContentNegotiation):
    """Always select the JSON renderer, whatever the `Accept` header says."""

    def select_renderer(
        self,
        request: Any,
        renderers: Iterable[BaseRenderer],
        format_suffix: str | None = None,
    ) -> tuple[BaseRenderer, str]:
        """Return the JSON renderer without consulting `Accept`."""
        candidates = list(renderers)
        for renderer in candidates:
            if isinstance(renderer, JSONRenderer):
                return renderer, renderer.media_type
        # A view that excludes the JSON renderer is a configuration error, not a
        # client error; fall back to DRF's behaviour so the fault stays visible.
        return cast(
            "tuple[BaseRenderer, str]",
            super().select_renderer(request, candidates, format_suffix),
        )
