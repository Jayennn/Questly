"""Liveness and readiness probes.

Two questions, and the difference matters to a deploy:

- **Liveness** — "is this process alive and serving?" It answers from memory, so
  a restart is the right response when it fails.
- **Readiness** — "can this process serve traffic right now?" It touches the two
  dependencies every request needs: PostgreSQL, which holds the ledger, and the
  shared cache, which holds the throttle counters. A process that cannot reach
  either should be taken out of the load balancer rather than restarted, because
  the fault is downstream and every replica has it.

The readiness body names the check that failed and nothing else. A probe is
unauthenticated by necessity — the load balancer has no token — so anything it
returned would be readable by anyone who can reach the port: no exception text,
no SQL, no connection string, no stack trace. The exception is logged with its
traceback instead, where an operator can read it and a stranger cannot.

`SELECT 1` rather than `SELECT COUNT(*)` over a real table: the probe runs every
few seconds forever, and a counting query would be a permanent load on the
database to answer a question about a socket.
"""

import logging
from typing import Any

from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse

logger = logging.getLogger(__name__)

CACHE_PROBE_KEY = "health:readiness"
CACHE_PROBE_VALUE = "ok"


def liveness(_request: object) -> JsonResponse:
    """The process is up. No dependency is touched."""
    return JsonResponse({"status": "ok"})


def _database_ok() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            row = cursor.fetchone()
    except Exception:
        logger.exception("Readiness probe: the database is unreachable")
        return False
    return row is not None and row[0] == 1


def _cache_ok() -> bool:
    try:
        cache.set(CACHE_PROBE_KEY, CACHE_PROBE_VALUE, 10)
        return cache.get(CACHE_PROBE_KEY) == CACHE_PROBE_VALUE
    except Exception:
        logger.exception("Readiness probe: the shared cache is unavailable")
        return False


def readiness(_request: object) -> JsonResponse:
    """Both dependencies answer. `503` when either does not."""
    checks = {
        "database": _database_ok(),
        "cache": _cache_ok(),
    }
    ready = all(checks.values())
    body: dict[str, Any] = {
        "status": "ok" if ready else "unavailable",
        "checks": {
            name: ("ok" if passed else "unavailable") for name, passed in checks.items()
        },
    }
    return JsonResponse(body, status=200 if ready else 503)
