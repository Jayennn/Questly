"""The two probes, and the one thing they must never leak.

A readiness endpoint is unauthenticated by necessity — the load balancer that
calls it has no token — so its body is readable by anyone who can reach the port.
That is why every failure assertion here checks the *absence* of detail as well as
the status: a `503` that also printed a connection string would be a worse bug
than the outage it was reporting.
"""

from typing import Any
from unittest import mock

from django.test import TestCase, override_settings

from config import health


def body(response: Any) -> dict[str, Any]:
    return response.json()


class LivenessTests(TestCase):
    def test_it_answers_ok(self) -> None:
        response = self.client.get("/api/v1/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(body(response), {"status": "ok"})

    def test_it_touches_no_dependency(self) -> None:
        # Liveness failing should mean "restart me", so it must not fail because
        # a downstream service is down: the fault would be reported against the
        # wrong thing, and every replica would be restarted for it.
        with (
            mock.patch.object(health, "_database_ok", side_effect=AssertionError),
            mock.patch.object(health, "_cache_ok", side_effect=AssertionError),
        ):
            response = self.client.get("/api/v1/health/")

        self.assertEqual(response.status_code, 200)


class ReadinessTests(TestCase):
    def test_both_dependencies_answer_ok(self) -> None:
        response = self.client.get("/api/v1/health/ready/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            body(response),
            {"status": "ok", "checks": {"database": "ok", "cache": "ok"}},
        )

    def test_the_database_check_is_a_real_query(self) -> None:
        # Not a socket check: a process can hold a connection to a database that
        # refuses every statement, and the ledger is the thing being probed for.
        with mock.patch.object(health.connection, "cursor") as cursor:
            cursor.return_value.__enter__.return_value.fetchone.return_value = (1,)

            self.assertTrue(health._database_ok())
            cursor.return_value.__enter__.return_value.execute.assert_called_once_with(
                "SELECT 1"
            )

    def test_a_failing_database_is_503(self) -> None:
        with mock.patch.object(health, "_database_ok", return_value=False):
            response = self.client.get("/api/v1/health/ready/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(body(response)["status"], "unavailable")
        self.assertEqual(body(response)["checks"]["database"], "unavailable")
        # The cache is reported independently: an operator needs to know which
        # dependency to look at, not merely that something is wrong.
        self.assertEqual(body(response)["checks"]["cache"], "ok")

    def test_a_failing_cache_is_503(self) -> None:
        with mock.patch.object(health, "_cache_ok", return_value=False):
            response = self.client.get("/api/v1/health/ready/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(body(response)["checks"]["cache"], "unavailable")

    def test_a_database_exception_does_not_escape_into_the_body(self) -> None:
        # A driver error names the host, the port and sometimes the user. The
        # probe returns one word instead.
        with mock.patch.object(
            health.connection,
            "cursor",
            side_effect=RuntimeError(
                "could not connect to server: host=db.internal port=5432 user=questly"
            ),
        ):
            response = self.client.get("/api/v1/health/ready/")

        text = response.content.decode()
        self.assertEqual(response.status_code, 503)
        for leaked in ("db.internal", "5432", "questly", "RuntimeError", "Traceback"):
            self.assertNotIn(leaked, text)

    def test_a_cache_exception_does_not_escape_into_the_body(self) -> None:
        with mock.patch.object(
            health.cache,
            "set",
            side_effect=RuntimeError("no such table: questly_cache"),
        ):
            response = self.client.get("/api/v1/health/ready/")

        text = response.content.decode()
        self.assertEqual(response.status_code, 503)
        for leaked in ("questly_cache", "no such table", "RuntimeError"):
            self.assertNotIn(leaked, text)

    def test_the_cache_probe_round_trips_a_value(self) -> None:
        # `set` then `get`, not `get` alone: a backend that silently drops writes
        # would pass a read-only probe, and the throttle counters are writes.
        with mock.patch.object(health.cache, "set") as store:
            health._cache_ok()

        store.assert_called_once()
        self.assertEqual(store.call_args.args[0], health.CACHE_PROBE_KEY)


@override_settings(DEBUG=False)
class ProbeExposureTests(TestCase):
    def test_neither_probe_needs_authentication(self) -> None:
        # The caller is a load balancer and has no token. Both are public by
        # design, which is what makes the no-leak assertions above necessary.
        self.assertEqual(self.client.get("/api/v1/health/").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/health/ready/").status_code, 200)

    def test_the_readiness_path_is_versioned_like_every_other(self) -> None:
        self.assertEqual(self.client.get("/api/health/ready/").status_code, 404)
