"""Test support shared by every app.

`_pre_setup` is the hook Django's test machinery calls before each test method,
whether or not the test defines `setUp`. Clearing the throttle cache there keeps
rate limits from leaking between tests: the limits are per-process, so without
this the eleventh login in a run answers 429 and a suite fails for a reason that
has nothing to do with the code under test.
"""

from django.core.cache import cache
from django.test import TestCase


class ThrottleIsolatedTestCase(TestCase):
    """A `TestCase` whose rate-limit counters start empty.

    Tests that assert the limits themselves still work: they call the endpoint
    until it refuses, within one test method.
    """

    def _pre_setup(self) -> None:
        # Django's own hook; the stubs do not declare it on SimpleTestCase.
        super()._pre_setup()  # type: ignore
        cache.clear()
