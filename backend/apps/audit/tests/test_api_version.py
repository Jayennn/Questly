"""The API's version, enforced at the router rather than documented.

Two rules, and the second is the one that matters for a hard cutover:

- **Every route under `/api/` is under `/api/v1/`.** A route mounted beside the
  version — a health probe, a leftover — is an unversioned hole in a versioned
  API, and the next person copies the shape they find.
- **The unversioned paths do not resolve.** A dual mount is how a version scheme
  stops being one: `/api/` and `/api/v1/` answering the same thing means a client
  that never migrated keeps working, so nobody migrates, and the day v2 ships
  there are two ways to say everything.

Lives in `apps/audit` for the same reason `test_error_contract.py` does: that app
already holds the tests that span every other one, and a new app for two files
would be structure for its own sake. `manage.py test apps` is what CI runs, so a
test outside `apps/` would not run at all.

The routes are walked from the resolver, not listed here. A list would be a
second copy of `config/urls.py` that nothing updates when a route is added — the
same defect as a hand-written link, and this test exists because a hand-written
link had already drifted.
"""

from django.test import TestCase
from django.urls import URLPattern, URLResolver, get_resolver, reverse

from config.urls import API_PREFIX, API_VERSION

# Django's own admin is not part of the API surface and is deliberately not
# versioned: it is a deployment tool, not a client contract.
NON_API_PREFIXES = ("admin/",)


def _walk(patterns: list[URLPattern | URLResolver], prefix: str = "") -> list[str]:
    """Every route in the resolver, as a leading-slash path."""
    routes: list[str] = []
    for pattern in patterns:
        route = f"{prefix}{pattern.pattern}"
        if isinstance(pattern, URLResolver):
            routes.extend(_walk(pattern.url_patterns, route))
        else:
            routes.append(f"/{route}")
    return routes


class ApiPrefixTests(TestCase):
    def test_the_prefix_names_a_version(self) -> None:
        """`/api/v1/`, spelled the same way in the settings and the router."""
        self.assertEqual(API_PREFIX, f"api/{API_VERSION}/")
        self.assertRegex(API_VERSION, r"^v\d+$")

    def test_every_api_route_is_under_the_versioned_prefix(self) -> None:
        """No route beside the version, and none that skipped it."""
        versioned = f"/{API_PREFIX}"
        stray = [
            route
            for route in _walk(get_resolver().url_patterns)
            if route.startswith("/api/") and not route.startswith(versioned)
        ]

        self.assertEqual(stray, [], "these routes are not under the API version")

    def test_no_route_escapes_the_api_prefix_entirely(self) -> None:
        """Anything that is not Django admin belongs under `/api/`."""
        unexpected = [
            route
            for route in _walk(get_resolver().url_patterns)
            if not route.startswith("/api/")
            and not route.startswith(f"/{NON_API_PREFIXES[0]}")
        ]

        self.assertEqual(unexpected, [])

    def test_the_versioned_prefix_actually_carries_routes(self) -> None:
        """A guard against the walk returning nothing and passing vacuously."""
        under_version = [
            route
            for route in _walk(get_resolver().url_patterns)
            if route.startswith(f"/{API_PREFIX}")
        ]

        self.assertGreater(len(under_version), 30)


class HardCutoverTests(TestCase):
    """The old paths answer 404. This is what "no dual serving" means."""

    def test_an_unversioned_api_path_does_not_resolve(self) -> None:
        for path in (
            "/api/users/me/",
            "/api/quests/",
            "/api/wallet/",
            "/api/auth/login/",
            "/api/health/",
            "/api/gamification/me/",
            "/api/admin/audit-logs/",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 404)

    def test_a_versioned_path_reaches_its_view(self) -> None:
        """Not a 404 for a different reason: the route exists and refuses."""
        response = self.client.get("/api/v1/wallet/")

        # 401, not 404: the route resolved and authentication refused it.
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "AUTHENTICATION_REQUIRED")

    def test_the_health_probe_answers_under_the_version(self) -> None:
        response = self.client.get("/api/v1/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})


class NamedRouteTests(TestCase):
    """A reversed name must produce a versioned path, because responses embed them.

    `next_action.resource` in the report-forward response is built with
    `reverse()` rather than by hand — a hand-written path is a second copy of the
    URLconf that nothing compares against, and that is exactly how the link came
    to point at a 404 before. These are the two names that response reverses.
    """

    EMBEDDED = ("admin-quest-moderation", "admin-user-moderation")

    def test_the_names_a_response_embeds_reverse_under_the_prefix(self) -> None:
        for name in self.EMBEDDED:
            with self.subTest(name=name):
                path = reverse(name, args=["00000000-0000-4000-8000-000000000000"])

                self.assertTrue(path.startswith(f"/{API_PREFIX}"), path)

    def test_an_embedded_link_resolves_to_a_view(self) -> None:
        """Not just the right shape: the resolver must actually find it."""
        from django.urls import resolve

        for name in self.EMBEDDED:
            path = reverse(name, args=["00000000-0000-4000-8000-000000000000"])
            with self.subTest(name=name):
                self.assertEqual(resolve(path).url_name, name)
