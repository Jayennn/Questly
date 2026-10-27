"""Tests for page-number and signed cursor pagination shapes and invariants."""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.core import signing
from django.db import connection, models
from django.utils import timezone
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.accounts.exceptions import ApiError
from config.pagination import CursorPagination, PageNumberPagination

CONTRACT_PATH = Path(settings.BASE_DIR).parent / "docs" / "api-contract.md"


# ---------------------------------------------------------------------------
# Page-number and cursor pagination invariants
# ---------------------------------------------------------------------------


class ProbeRow(models.Model):
    """A cursor listing's minimum: a total-order position and a sort value.

    Unmanaged and test-only: it exists to exercise the paginator, not to become
    part of the schema. The table is created and dropped inside the test's
    transaction.
    """

    id = models.BigAutoField(primary_key=True)
    seq = models.BigIntegerField(unique=True)
    bucket = models.CharField(max_length=16)
    created_at = models.DateTimeField()

    # Declared explicitly because this model lives outside an installed app
    # module, where the django-stubs plugin does not inject the manager.
    objects: models.Manager[ProbeRow]

    class Meta:
        """Configure ProbeRow as an unmanaged test-only database table."""

        app_label = "accounts"
        managed = False
        db_table = "test_pagination_probe"


@pytest.fixture
def probe_table(db: Any) -> Iterator[None]:
    """Create and reset the temporary probe table for each pagination test."""
    with connection.cursor() as cursor:
        cursor.execute("DROP TABLE IF EXISTS test_pagination_probe")
    with connection.schema_editor() as editor:
        editor.create_model(ProbeRow)
    yield


def make_rows(count: int, *, created_at: Any = None) -> list[ProbeRow]:
    """Insert the requested number of sequential probe rows into the test table."""
    moment = created_at or timezone.now()
    return [
        ProbeRow.objects.create(seq=index + 1, bucket="same", created_at=moment)
        for index in range(count)
    ]


def drf_request(params: dict[str, str]) -> Request:
    """Build a DRF Request carrying the given query string parameters."""
    return Request(APIRequestFactory().get("/probe", params))


class FrozenTime:
    """A stand-in for the `time` module inside `django.core.signing`."""

    def __init__(self, now: float) -> None:
        """Initialize the fake clock at the given UNIX timestamp."""
        self.now = now

    def time(self) -> float:
        """Return the current frozen UNIX timestamp."""
        return self.now

    def advance(self, *, hours: float) -> None:
        """Advance the frozen clock by the specified number of hours."""
        self.now += hours * 3600


def page_body(paginator: Any, queryset: Any, params: dict[str, str]) -> dict[str, Any]:
    """Paginate the queryset with a page-number paginator and return response data."""
    page = paginator.paginate_queryset(queryset, drf_request(params))
    body: dict[str, Any] = paginator.get_paginated_response([{"seq": row.seq} for row in page]).data
    return body


def test_page_number_pagination_has_the_contract_shape(probe_table: None) -> None:
    """Verify that page-number pagination returns the five required envelope keys."""
    make_rows(45)

    body = page_body(PageNumberPagination(), ProbeRow.objects.all(), {})

    assert set(body) == {"count", "page", "page_size", "total_pages", "results"}
    assert body["count"] == 45
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert body["total_pages"] == 3
    assert [row["seq"] for row in body["results"]] == list(range(1, 21))


def test_page_size_above_the_maximum_is_clamped_not_rejected(
    probe_table: None,
) -> None:
    """Verify that a requested page_size above 100 is clamped to 100."""
    make_rows(150)

    body = page_body(PageNumberPagination(), ProbeRow.objects.all(), {"page_size": "500"})

    assert body["page_size"] == 100
    assert len(body["results"]) == 100
    assert body["total_pages"] == 2


def test_an_out_of_range_page_is_empty_with_the_correct_count(
    probe_table: None,
) -> None:
    """Verify that an out-of-range page returns 200 with empty results and count."""
    make_rows(5)

    body = page_body(PageNumberPagination(), ProbeRow.objects.all(), {"page": "9"})

    assert body["count"] == 5
    assert body["page"] == 9
    assert body["results"] == []
    assert body["total_pages"] == 1


def test_two_page_number_pages_never_overlap_on_a_tied_sort_value(
    probe_table: None,
) -> None:
    """Verify that page-number pagination appends id as a tie-breaker on ties."""
    make_rows(5, created_at=timezone.now())
    seen: list[int] = []

    for number in (1, 2, 3):
        paginator = PageNumberPagination()
        body = page_body(
            paginator,
            ProbeRow.objects.all(),
            {"page": str(number), "page_size": "2"},
        )
        seen.extend(row["seq"] for row in body["results"])
        assert paginator.ordering_columns == ("created_at", "id")

    assert seen == [1, 2, 3, 4, 5]


def test_a_declared_ordering_is_kept_and_only_tie_broken(
    probe_table: None,
) -> None:
    """A view's own ordering wins; the paginator appends the tie-break."""
    make_rows(3)
    paginator = PageNumberPagination()

    body = page_body(paginator, ProbeRow.objects.order_by("-seq"), {})

    assert [row["seq"] for row in body["results"]] == [3, 2, 1]
    assert paginator.ordering_columns == ("-seq", "id")


def cursor_pages(
    queryset: Any,
    params: dict[str, str],
    *,
    paginator: CursorPagination | None = None,
) -> tuple[list[int], dict[str, Any]]:
    """Paginate the queryset with CursorPagination and return seq values and data."""
    pager = paginator or CursorPagination()
    page = pager.paginate_queryset(queryset, drf_request(params))
    body: dict[str, Any] = pager.get_paginated_response(page).data
    return [row.seq for row in page], body


def test_cursor_pagination_walks_every_row_once(probe_table: None) -> None:
    """Verify that cursor pagination walks newest first by seq and ends with null."""
    make_rows(5)
    seen: list[int] = []
    cursor: str | None = None
    body: dict[str, Any] = {}

    for _ in range(10):
        params = {"limit": "2"}
        if cursor is not None:
            params["cursor"] = cursor
        seqs, body = cursor_pages(ProbeRow.objects.all(), params)
        seen.extend(seqs)
        if not body["has_more"]:
            break
        cursor = body["next_cursor"]
        assert cursor is not None

    assert seen == [5, 4, 3, 2, 1]
    assert body["has_more"] is False
    assert body["next_cursor"] is None
    assert set(body) == {"results", "next_cursor", "has_more"}


def test_cursor_limit_defaults_to_twenty_and_is_clamped_at_one_hundred(
    probe_table: None,
) -> None:
    """Verify that cursor limit defaults to 20 and clamps values above 100."""
    make_rows(150)

    default_seqs, default_body = cursor_pages(ProbeRow.objects.all(), {})
    clamped_seqs, clamped_body = cursor_pages(ProbeRow.objects.all(), {"limit": "500"})

    assert len(default_seqs) == 20
    assert default_body["has_more"] is True
    assert len(clamped_seqs) == 100
    assert clamped_body["has_more"] is True


def test_a_tampered_cursor_is_refused(probe_table: None) -> None:
    """Verify that modifying a signed cursor causes it to fail with INVALID_CURSOR."""
    make_rows(5)
    _, body = cursor_pages(ProbeRow.objects.all(), {"limit": "2"})
    cursor = body["next_cursor"]
    assert cursor is not None
    tampered = cursor[:-1] + ("A" if cursor[-1] != "A" else "B")

    with pytest.raises(ApiError) as raised:
        cursor_pages(ProbeRow.objects.all(), {"limit": "2", "cursor": tampered})

    assert raised.value.code == "INVALID_CURSOR"
    assert raised.value.status_code == 400


def test_a_hand_constructed_cursor_is_refused(probe_table: None) -> None:
    """A client must not be able to mint a position by base64-encoding JSON."""
    make_rows(5)
    forged = base64.urlsafe_b64encode(json.dumps({"p": [1], "f": "0" * 64}).encode()).decode()

    with pytest.raises(ApiError) as raised:
        cursor_pages(ProbeRow.objects.all(), {"limit": "2", "cursor": forged})

    assert raised.value.code == "INVALID_CURSOR"


def test_an_expired_cursor_is_refused(probe_table: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify that a cursor older than CURSOR_TTL_HOURS fails with INVALID_CURSOR."""
    make_rows(5)
    clock = FrozenTime(time.time())
    monkeypatch.setattr(signing, "time", clock)
    _, body = cursor_pages(ProbeRow.objects.all(), {"limit": "2"})
    cursor = body["next_cursor"]
    assert cursor is not None

    clock.advance(hours=23)
    still_valid, _ = cursor_pages(ProbeRow.objects.all(), {"limit": "2", "cursor": cursor})
    clock.advance(hours=2)
    with pytest.raises(ApiError) as raised:
        cursor_pages(ProbeRow.objects.all(), {"limit": "2", "cursor": cursor})

    assert len(still_valid) == 2
    assert raised.value.code == "INVALID_CURSOR"
    assert raised.value.status_code == 400


def test_a_cursor_presented_with_a_different_filter_set_is_refused(
    probe_table: None,
) -> None:
    """Verify that presenting a cursor with changed filter parameters returns 400."""
    make_rows(5)
    _, body = cursor_pages(ProbeRow.objects.all(), {"limit": "2", "status": "open"})
    cursor = body["next_cursor"]
    assert cursor is not None

    with pytest.raises(ApiError) as raised:
        cursor_pages(
            ProbeRow.objects.all(),
            {"limit": "2", "cursor": cursor, "status": "applied"},
        )

    assert raised.value.code == "CURSOR_FILTER_MISMATCH"
    assert raised.value.status_code == 400


def test_changing_caller_coordinates_is_not_a_filter_change(
    probe_table: None,
) -> None:
    """Verify that changing caller latitude and longitude keeps the cursor valid."""
    make_rows(5)
    _, body = cursor_pages(
        ProbeRow.objects.all(),
        {"limit": "2", "status": "open", "latitude": "-6.200000", "longitude": "106.8"},
    )
    cursor = body["next_cursor"]
    assert cursor is not None

    seqs, _ = cursor_pages(
        ProbeRow.objects.all(),
        {
            "limit": "2",
            "cursor": cursor,
            "status": "open",
            "latitude": "-6.300000",
            "longitude": "106.9",
        },
    )

    assert seqs == [3, 2]


def test_cursor_pages_never_overlap_when_the_sort_value_ties(
    probe_table: None,
) -> None:
    """Verify that cursor pagination uses seq and id to break timestamp ties.

    Every row shares one `created_at`, so a continuation keyed on the timestamp
    alone would either repeat or skip a row. The `seq` tie-break is what makes
    the page boundary total.
    """
    make_rows(5, created_at=timezone.now())

    class TieOrderedCursor(CursorPagination):
        """Cursor paginator ordered by descending creation timestamp."""

        ordering = ("-created_at",)

    seen: list[int] = []
    cursor: str | None = None
    paginator = TieOrderedCursor()

    for _ in range(10):
        params = {"limit": "2"}
        if cursor is not None:
            params["cursor"] = cursor
        seqs, body = cursor_pages(ProbeRow.objects.all(), params, paginator=paginator)
        seen.extend(seqs)
        if not body["has_more"]:
            break
        cursor = body["next_cursor"]

    assert seen == [5, 4, 3, 2, 1]
    # Ascending `id` is the final tie-breaker of every cursor listing.
    assert paginator.ordering_columns == ("-created_at", "-seq", "id")
