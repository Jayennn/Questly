"""Settings for the test suite.

`manage.py test` selects this module instead of `config.settings`. Everything is
inherited except the rate limits, which are pinned to literals here.

## Why the rates are pinned

`config.settings` reads each rate from `DJANGO_THROTTLE_<SCOPE>` so a developer
can raise a ceiling locally. That is right for a running server and wrong for a
suite, because it makes the suite's behaviour depend on the machine it runs on —
in both directions:

- A raised ceiling lets a test that walks to the limit sail past it. The throttle
  tests assert that the 21st login answers `429`; with `LOGIN=200/min` in a
  developer's `.env`, the 21st is a plain `401` and the test fails on a setting
  the code never read.
- A lowered one makes an unrelated test fail. A test that logs in six times to
  reach its subject is refused by a `5/min` ceiling that has nothing to do with
  what it is checking.

Pinning removes the environment from the equation: the same suite, the same
numbers, on CI and on a laptop.

## Why the values are the product defaults

They are the ceilings production uses, so the suite exercises the real numbers
rather than a loosened copy that would let a genuinely too-tight limit ship. A
test asserts the rates it depends on (`apps/wallet/tests/test_throttling.py`), so
changing one here without changing the test that walks to it fails loudly.

## Why the scope set is checked

A scope added to `config.settings` but not pinned here would be read from `.env`
again, silently reintroducing the problem for that endpoint — and since
`ScopedRateThrottle` looks the scope up by name, a *renamed* scope would answer
`KeyError` at request time. The check below turns both into a sentence at
startup.
"""

import os

from django.core.exceptions import ImproperlyConfigured

# Dropped before the import below, not just ignored: `config.settings` validates
# every `DJANGO_THROTTLE_<SCOPE>` it reads and refuses to start on a malformed
# one, so leaving them in place would let a typo in a developer's `.env` fail the
# suite at import — the same dependency on the environment, one step earlier.
for _name in [key for key in os.environ if key.startswith("DJANGO_THROTTLE_")]:
    del os.environ[_name]

from config.settings import *  # noqa: E402, F403
from config.settings import REST_FRAMEWORK  # noqa: E402

# The suite never talks to a real mail server. `config.settings` reads the
# developer's `.env`, which may point at Gmail SMTP; a test that sends mail
# should assert against `django.core.mail.outbox`, not deliver it.
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
    },
}

# The product values, copied from `config.settings` and never read from `.env`.
CHAT_MODERATION_API_KEY = ""
IMAGE_MODERATION_SIMULATION = True

TEST_THROTTLE_RATES: dict[str, str] = {
    "top-up": "30/hour",
    "webhook": "240/min",
    "login": "20/min",
    "register": "20/hour",
    "otp-verify": "20/min",
    "otp-resend": "10/hour",
    "verification": "3/day",
    "withdrawal": "10/hour",
    "withdrawal-reconcile": "60/hour",
    "report": "10/day",
    "evidence": "60/hour",
    "chat": "30/min",
    "device": "60/hour",
}

_configured = set(REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"])  # type: ignore[index]

if set(TEST_THROTTLE_RATES) != _configured:
    unpinned = sorted(_configured - set(TEST_THROTTLE_RATES))
    unknown = sorted(set(TEST_THROTTLE_RATES) - _configured)
    raise ImproperlyConfigured(
        "config.settings_test pins a different set of throttle scopes than "
        f"config.settings defines: unpinned {unpinned}, unknown {unknown}. "
        "Add or rename the rate here too, or the suite reads it from `.env`."
    )

REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": TEST_THROTTLE_RATES,
}

# The cache, pinned to this process.
#
# `config.settings` uses a shared database table, which is right for a running
# server and wrong for a suite: every throttle test would write rows to the test
# database, `cache.clear()` would become a `DELETE` over a table the tests are
# also using, and a suite that runs in parallel would have its tests counting
# each other's requests.
#
# `LocMemCache` here is not the bug the production setting fixes — it is the
# isolation. `ThrottleIsolatedTestCase` still clears it before each test, so a
# counter cannot leak from one test into the next.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        # Named, so a second cache instance created by a test does not share
        # this one's dictionary by accident.
        "LOCATION": "questly-tests",
    }
}

# The suite does not need the log it is asserting on.
#
# `config.settings` logs every 4xx at WARNING through `django.request`, which is
# right for a running server and wrong for a suite: a test that asserts a 401 is
# correct prints a JSON line per request, interleaved with the dots, and a real
# failure is harder to spot in that noise.
#
# CRITICAL silences all of it, including the 500 a test triggers on purpose. The
# tests that assert on logging (`apps/audit/tests/test_request_id.py`) use
# `assertLogs`, which raises the level for the logger it names and restores it
# afterwards — so the assertion still sees the record without the run printing it.
LOGGING = {
    **LOGGING,  # noqa: F405 - from `config.settings import *`
    "root": {"handlers": ["console"], "level": "CRITICAL"},
    "loggers": {
        **LOGGING["loggers"],  # noqa: F405
        "django.request": {
            "handlers": ["console"],
            "level": "CRITICAL",
            "propagate": False,
        },
        "django.server": {
            "handlers": ["console"],
            "level": "CRITICAL",
            "propagate": False,
        },
    },
}
