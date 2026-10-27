"""Every public route shares one URL shape, so clients and probes never guess."""

from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver


def _published_paths() -> list[str]:
    """Flatten the URL configuration into the full path of every route."""
    paths: list[str] = []

    def walk(patterns: list[URLPattern | URLResolver], prefix: str) -> None:
        for entry in patterns:
            if isinstance(entry, URLResolver):
                walk(entry.url_patterns, prefix + str(entry.pattern))
            else:
                paths.append(prefix + str(entry.pattern))

    walk(get_resolver().url_patterns, "")
    return paths


def test_every_route_lives_under_the_api_prefix() -> None:
    """A route outside `/api/` would be the one path a client cannot derive."""
    outside = [path for path in _published_paths() if not path.startswith("api/")]

    assert outside == []


def test_no_route_ends_with_a_trailing_slash() -> None:
    """Paths are published without a trailing slash, health probe included."""
    slashed = [path for path in _published_paths() if path.endswith("/")]

    assert slashed == []


def test_no_route_is_registered_twice() -> None:
    """Two apps mounting the same path would silently shadow one another."""
    paths = _published_paths()

    assert len(paths) == len(set(paths))


def test_the_old_unprefixed_health_path_is_gone(client: Client) -> None:
    """The health probe has exactly one address; the legacy one answers 404."""
    response = client.get("/health/")

    assert response.status_code == 404
