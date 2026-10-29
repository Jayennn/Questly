"""The published URL map, flattened, for tests that assert on routes themselves.

A test that walks the real URL configuration catches a mistake no endpoint test
can: a route that was mounted but never gated, mounted twice, or mounted outside
the shared prefix. Walking it once, here, keeps every such test reading the same
map rather than each writing its own traversal.
"""

from __future__ import annotations

from typing import Any

from django.urls import URLPattern, URLResolver, get_resolver


def published_routes() -> list[tuple[str, Any]]:
    """Return every route as its full path and the view that handles it.

    The view is the class behind a class-based view where there is one, and the
    callable itself otherwise, so a test can read the declarations a view makes.
    """
    routes: list[tuple[str, Any]] = []

    def walk(patterns: list[URLPattern | URLResolver], prefix: str) -> None:
        for entry in patterns:
            if isinstance(entry, URLResolver):
                walk(entry.url_patterns, prefix + str(entry.pattern))
            else:
                view = getattr(entry.callback, "view_class", entry.callback)
                routes.append((prefix + str(entry.pattern), view))

    walk(get_resolver().url_patterns, "")
    return routes


def published_paths() -> list[str]:
    """Return the full path of every published route."""
    return [path for path, _ in published_routes()]
