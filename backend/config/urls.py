"""URL routes for the public API.

The JSON error envelope is universal: *every* non-2xx response has that shape.
Django's default 404 and 500 pages are HTML, so the project-level handlers
below route them through the same renderer the DRF exception handler uses.
"""

from django.http import HttpRequest, JsonResponse
from django.urls import URLPattern, URLResolver, include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from config.error_catalogue import ErrorCode
from config.exceptions import (
    error_body,
    internal_error_response,
    resolve_request_id,
)


def health(_request: object) -> JsonResponse:
    """Return a lightweight response without requiring external services."""
    return JsonResponse({"status": "ok"})


def handler404(request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
    """An unrouted path answers in the contract envelope, not as an HTML page."""
    return JsonResponse(
        error_body(
            ErrorCode.RESOURCE_NOT_FOUND,
            "The requested resource does not exist.",
            None,
            resolve_request_id(request),
        ),
        status=404,
    )


def handler500(request: HttpRequest) -> JsonResponse:
    """An unhandled fault keeps its trace in the log and answers in the envelope.

    Django has already logged the real traceback by the time this runs, so this
    renders the envelope without logging a second, fabricated one.
    """
    response = internal_error_response(resolve_request_id(request))
    return JsonResponse(response.data, status=500)


# Every route is published under one `/api/` prefix, without a trailing slash.
# Each app owns the paths below that prefix, so adding an app is one more
# `include` here and never a second spelling of the prefix inside the app.
api_patterns: list[URLPattern | URLResolver] = [
    path("health", health, name="health"),
    path("schema", SpectacularAPIView.as_view(), name="schema"),
    path("docs", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("", include("apps.accounts.urls")),
    path("", include("apps.wallet.urls")),
    path("", include("apps.quests.urls")),
]

urlpatterns = [
    path("api/", include(api_patterns)),
]
