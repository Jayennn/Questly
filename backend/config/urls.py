"""The URLconf, and the one place the API's version is stated.

Every API route is mounted under `/api/v1/`. The prefix lives here and nowhere
else: the app routers below are version-agnostic (`path("quests/", ...)`), so a
future v2 is a second `include` of the same routers under a new prefix, not an
edit in eight files.

## Why the version is in the path, not a header

A path segment is visible in a log line, a browser address bar, a Bruno request
and a `curl` command. A header is not, and a client that forgets it silently
receives v1 — the failure mode is a wrong answer, not an error.

## Why there is no unversioned route left

A dual mount (`/api/` and `/api/v1/` answering the same thing) is how a version
scheme stops being one. The old prefix answers 404, which is what a client that
has not migrated should see: loudly wrong, at the first request, rather than
quietly frozen on the version it happened to be written against.

`apps/audit/tests/test_api_version.py` enforces both rules: every route under
`/api/` is under `/api/v1/`, and the unversioned paths do not resolve.

## Health is versioned too

A liveness probe has no version-specific behaviour, so it is tempting to leave it
at `/api/health/`. It is versioned anyway, because "every route under `/api/` is
under `/api/v1/`" is a rule a test can check with no exceptions to carve out, and
an exception is exactly what the next person would copy. The probe answers the
same body at the versioned path; a v2 would answer it there too, and the cost of
saying so is one `path()` line.
"""

from django.contrib import admin
from django.urls import include, path

from config.health import liveness, readiness

# Stated once. Every router below is mounted beneath it.
API_VERSION = "v1"
API_PREFIX = f"api/{API_VERSION}/"


urlpatterns = [
    path("admin/", admin.site.urls),
    # Liveness: the process is up, no dependency touched.
    path(f"{API_PREFIX}health/", liveness, name="health"),
    # Readiness: PostgreSQL and the shared cache both answer, or `503`.
    path(f"{API_PREFIX}health/ready/", readiness, name="health-ready"),
    path(API_PREFIX, include("apps.users.urls")),
    path(API_PREFIX, include("apps.quests.urls")),
    path(API_PREFIX, include("apps.wallet.urls")),
    path(API_PREFIX, include("apps.gamification.urls")),
    path(API_PREFIX, include("apps.ratings.urls")),
    path(API_PREFIX, include("apps.audit.urls")),
    path(API_PREFIX, include("apps.moderation.urls")),
    path(API_PREFIX, include("apps.notifications.urls")),
    path(API_PREFIX, include("apps.chat.urls")),
]
