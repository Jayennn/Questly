"""Idempotent replay must never bypass resource authorization.

Authentication and resource ownership are re-checked before replay so a stored
response never bypasses the authorization gate. `recheck` is therefore mandatory
for resource-scoped operations: the decorator refuses to be applied without
either a `recheck` callback or an explicit `resource_scoped=False` opt-out,
failing at import time instead of silently widening access at runtime.
"""

import pytest
from rest_framework.response import Response

from apps.accounts.idempotency import REPLAY_HEADER, idempotent
from tests.factories import FakeRequest, make_user


def test_an_idempotent_operation_must_declare_its_recheck() -> None:
    """Omitting both `recheck` and the opt-out is a definition error."""
    with pytest.raises(TypeError, match="recheck"):

        @idempotent("quest.create")
        def view(self: object, request: object) -> None:
            """A resource-scoped mutation with no ownership re-check."""


def test_a_non_resource_operation_can_opt_out_explicitly() -> None:
    """An operation that owns no resource says so, rather than staying silent."""

    @idempotent("wallet.topup", resource_scoped=False)
    def view(self: object, request: object) -> None:
        """A top-up creates a new payment; it has no prior resource to check."""

    assert callable(view)


def test_a_resource_scoped_operation_accepts_its_recheck() -> None:
    """The normal shape: the view supplies the ownership check it already has."""

    def recheck(request: object) -> None:
        """Re-run the view's own resource authorization."""

    @idempotent("quest.apply", recheck=recheck)
    def view(self: object, request: object) -> None:
        """A resource-scoped mutation that re-checks ownership on replay."""

    assert callable(view)


@pytest.mark.django_db
def test_the_recheck_receives_the_url_identifiers_the_view_got() -> None:
    """A resource check that cannot name its resource cannot authorize it.

    The decorator wraps a DRF view method, so the URL identifiers arrive as
    `*args`/`**kwargs`. If they were not forwarded, the only way to write an
    ownership check would be a per-route `functools.partial`, which defeats the
    seam. This asserts the kwargs actually arrive on the replay path.
    """
    seen: list[tuple[object, ...]] = []
    actor = make_user("recheck@example.com")
    request = FakeRequest(key="recheck-kwargs-key", user=actor)

    def recheck(_request: object, *args: object, **kwargs: object) -> None:
        """Record the positional and keyword URL arguments passed on replay."""
        seen.append((args, kwargs))

    class View:
        """Synthetic resource-scoped view for testing replay argument forwarding."""

        @idempotent("quest.apply", recheck=recheck)
        def post(self, request: object, *args: object, **kwargs: object) -> Response:
            """Return a created response on initial execution."""
            return Response({"ok": True}, status=201)

    view = View()
    first = view.post(request, "positional", quest_id="q-1")
    replayed = view.post(request, "positional", quest_id="q-1")

    assert first.status_code == 201
    assert replayed.status_code == 201
    assert replayed[REPLAY_HEADER] == "true"
    # The replay is the call that matters: the first run needs no re-check.
    assert seen == [(("positional",), {"quest_id": "q-1"})]
