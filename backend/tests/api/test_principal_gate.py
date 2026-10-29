"""Which kind of account each published route serves.

An endpoint test can prove that one Admin route refuses a user token. It cannot
prove that the *next* Admin route does, because that route does not exist yet.
These tests read the URL map instead, so the gate is a property of the routing
table: a route mounted under the Admin segment without the Admin principal is a
failing test the moment it is added, not a silent hole the moment it is deployed.
"""

from __future__ import annotations

from typing import Any

from apps.accounts.permissions import Principal, view_principal
from tests.urlconf import published_routes

#: The path segment every Admin-only route lives under.
ADMIN_PREFIX = "api/admin/"


def _admin_routes() -> list[tuple[str, Any]]:
    """Return the routes published under the Admin segment."""
    return [(path, view) for path, view in published_routes() if path.startswith(ADMIN_PREFIX)]


def _user_routes() -> list[tuple[str, Any]]:
    """Return every route outside the Admin segment."""
    return [(path, view) for path, view in published_routes() if not path.startswith(ADMIN_PREFIX)]


def test_admin_routes_exist_to_be_checked() -> None:
    """A traversal that finds nothing would pass every assertion below."""
    assert _admin_routes()


def test_every_admin_route_declares_the_admin_principal() -> None:
    """No Admin route is reachable by an ordinary account.

    This is the failure that a pair of booleans allowed: an endpoint that said an
    Admin may call it, and forgot to say a user may not, was open to everyone.
    """
    ungated = [
        path for path, view in _admin_routes() if view_principal(view) is not Principal.ADMIN
    ]

    assert ungated == []


def test_no_route_outside_the_admin_segment_is_admin_only() -> None:
    """An Admin-only view mounted on a user path would be unusable, not merely odd.

    The gate refuses an ordinary account, so the route could never answer a
    request from the client it is mounted for.
    """
    misplaced = [path for path, view in _user_routes() if view_principal(view) is Principal.ADMIN]

    assert misplaced == []


def test_no_view_carries_a_retired_role_flag() -> None:
    """The role gate reads one declaration, so the old flags must not come back.

    A view that still set `allows_admin` or `requires_admin` would look gated to a
    reader and be ignored by the gate, which is worse than either flag alone.
    """
    retired = [
        f"{view.__name__}.{flag}"
        for _, view in published_routes()
        for flag in ("allows_admin", "requires_admin")
        if hasattr(view, flag)
    ]

    assert retired == []


def test_a_view_that_declares_nothing_serves_ordinary_accounts() -> None:
    """Forgetting to declare a principal closes the endpoint rather than opening it."""

    class Undeclared:
        """A view with no principal declaration at all."""

    assert view_principal(Undeclared()) is Principal.USER
