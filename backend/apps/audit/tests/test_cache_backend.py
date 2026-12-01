"""The cache backend: shared between workers in production, isolated in tests.

Why this lives in `apps/audit`: the same reason `test_error_contract.py` does. It
is a cross-cutting setting rather than any app's behaviour, and this app already
owns the checks that span the project. A new app for one test file would be
structure for its own sake.

What it pins down is the defect the setting fixes. Django's default cache is a
dictionary inside one process, so with N workers a limit of 20/minute becomes
N x 20/minute — each worker counts only the requests it happened to receive. The
tests below assert the two halves of the fix: the configured backend is shared
between processes, and the suite is deliberately not.
"""

from typing import Any, cast

from django.conf import settings as active_settings
from django.core.cache.backends.db import DatabaseCache
from django.core.cache.backends.locmem import LocMemCache
from django.db import connection

from config import settings as project_settings
from config.testing import ThrottleIsolatedTestCase

TABLE = "questly_cache"


class CacheBackendTests(ThrottleIsolatedTestCase):
    def test_production_uses_a_shared_backend(self) -> None:
        """The default must not be per-process.

        Read from the module rather than from `django.conf.settings`, because the
        suite runs on `config.settings_test` — the value being asserted is the one
        a deployment gets.
        """
        backend = cast(dict[str, Any], project_settings.CACHES["default"])["BACKEND"]

        self.assertEqual(backend, "django.core.cache.backends.db.DatabaseCache")

    def test_the_suite_uses_an_in_process_backend(self) -> None:
        """Isolation, not a regression: a test must not write to the real table."""
        backend = cast(dict[str, Any], active_settings.CACHES["default"])["BACKEND"]

        self.assertEqual(backend, "django.core.cache.backends.locmem.LocMemCache")

    def test_the_cache_table_exists(self) -> None:
        """The migration creates it, so `migrate` is the whole setup.

        A table created by a hand-run `createcachetable` is a table a fresh
        database, a test run and a deployment each have to remember; this asserts
        the one path that does not.
        """
        self.assertIn(TABLE, connection.introspection.table_names())


class SharedCounterTests(ThrottleIsolatedTestCase):
    """Two backend instances over one table stand in for two workers.

    No cleanup is needed: `TestCase` wraps each method in a transaction, and the
    cache backend writes through the same connection, so its rows roll back with
    everything else.
    """

    def test_a_counter_written_by_one_worker_is_seen_by_another(self) -> None:
        # Exactly what DRF's `SimpleRateThrottle` does: read the history list,
        # append, write it back. Two instances here are two processes that share
        # nothing but the table.
        worker_one = DatabaseCache(TABLE, {})
        worker_two = DatabaseCache(TABLE, {})

        history = worker_one.get("throttle_login_1.2.3.4", [])
        worker_one.set("throttle_login_1.2.3.4", [*history, 1.0], 60)

        # The second worker sees the first worker's request, which is the whole
        # point: it will refuse the request that would have been the 21st.
        self.assertEqual(worker_two.get("throttle_login_1.2.3.4"), [1.0])

        worker_two.set("throttle_login_1.2.3.4", [1.0, 2.0], 60)
        self.assertEqual(worker_one.get("throttle_login_1.2.3.4"), [1.0, 2.0])

    def test_a_counter_expires_rather_than_persisting(self) -> None:
        # A throttle window that never ends is a permanent lockout, so the
        # backend must honour the timeout it is given.
        worker = DatabaseCache(TABLE, {})
        worker.set("throttle_login_expiry", [1.0], 0)

        self.assertIsNone(DatabaseCache(TABLE, {}).get("throttle_login_expiry"))


class IsolationTests(ThrottleIsolatedTestCase):
    """`_pre_setup` clears the counters, so one test cannot spend another's budget.

    The two methods are ordered by name, which is how unittest runs them: the
    first writes, the second asserts the runner wiped it.
    """

    def test_a_a_counter_survives_inside_one_test(self) -> None:
        from django.core.cache import cache

        cache.set("throttle_probe", [1.0], 60)
        self.assertEqual(cache.get("throttle_probe"), [1.0])

    def test_b_the_next_test_starts_from_an_empty_cache(self) -> None:
        from django.core.cache import cache

        self.assertIsNone(cache.get("throttle_probe"))

    def test_c_the_isolated_backend_is_the_in_process_one(self) -> None:
        from django.core.cache import caches

        # If the suite ever pointed at the shared table, `_pre_setup`'s
        # `cache.clear()` would be deleting rows a running server is counting.
        # Read through `caches`, not the `cache` proxy: the proxy is a
        # `ConnectionProxy`, and `isinstance` against it asserts nothing.
        self.assertIsInstance(caches["default"], LocMemCache)
