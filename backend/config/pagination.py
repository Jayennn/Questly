"""Page-number and cursor pagination implementations.

Page-number pagination is for Admin and history listings where a stable count
matters. Cursor pagination is for feeds whose content changes while the user
scrolls: it continues from the last row's total-order position, never from an
offset, so a row inserted mid-scroll can neither duplicate nor skip a page.

Both shapes are total orders. A sort key alone is not enough — two rows may
share it — so page-number listings append `id` and cursor listings append the
row's monotonic `seq`. A timestamp is never the sole continuation key.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import math
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core import signing
from django.db.models import Q
from rest_framework.pagination import BasePagination
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.exceptions import ApiError
from config.canonical import canonical_json
from config.error_catalogue import ErrorCode

# A cursor is a signed payload, not an encrypted one: the signature is what
# stops a client minting a position, and the salt keeps a cursor from being
# usable as any other signed value the project signs.
CURSOR_SALT = "questly.pagination.cursor"

# Parameters that are not part of the filter set a cursor is bound to.
PAGINATION_PARAMS = frozenset({"cursor", "limit", "page", "page_size"})
COORDINATE_PARAMS = frozenset({"latitude", "longitude", "lat", "lng"})
NON_FILTER_PARAMS = PAGINATION_PARAMS | COORDINATE_PARAMS


def _int_param(value: Any, default: int) -> int:
    """Parse `value` as an integer, falling back to `default` when invalid."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _clamp(value: int, *, low: int, high: int) -> int:
    """Clamp `value` to the inclusive range `[low, high]`."""
    return max(low, min(value, high))


def _encode_position(value: Any) -> Any:
    """Make one sort-key value JSON-safe without losing its type.

    `seq` is an integer and survives as one; a timestamp, a Decimal, or a UUID
    is tagged so decoding restores the value the database comparison needs.
    """
    if isinstance(value, datetime | date):
        return {"__datetime__": value.isoformat()}
    if isinstance(value, Decimal):
        return {"__decimal__": str(value)}
    if isinstance(value, UUID):
        return {"__uuid__": str(value)}
    return value


def _decode_position(value: Any) -> Any:
    """Restore a JSON-encoded cursor position value to its original Python type."""
    if isinstance(value, dict):
        if "__datetime__" in value:
            return datetime.fromisoformat(value["__datetime__"])
        if "__decimal__" in value:
            return Decimal(value["__decimal__"])
        if "__uuid__" in value:
            return UUID(value["__uuid__"])
    return value


def _keyset(columns: tuple[str, ...], values: list[Any]) -> Q:
    """The rows strictly after `values` in the total order `columns`.

    `(a > v1) OR (a = v1 AND b > v2) OR ...`, with the comparison direction
    taken from the column's leading `-`. This is what makes a continuation
    exact rather than approximate: no row is skipped and none repeats.
    """
    condition = Q()
    for index, column in enumerate(columns):
        branch = Q()
        for previous in range(index):
            branch &= Q(**{columns[previous].lstrip("-"): values[previous]})
        lookup = "lt" if column.startswith("-") else "gt"
        branch &= Q(**{f"{column.lstrip('-')}__{lookup}": values[index]})
        condition |= branch
    return condition


class _OrderedPagination(BasePagination):
    """Shared ordering rules: a declared sort key plus a total-order tie-break."""

    ordering_columns: tuple[str, ...] = ()
    page_size = 20
    max_page_size = 100
    page_size_query_param = "limit"

    def _resolved_page_size(self, request: Request) -> int:
        """Clamped, not rejected: a client asking for 500 gets 100, not a 400."""
        requested = _int_param(request.query_params.get(self.page_size_query_param), self.page_size)
        return _clamp(requested, low=1, high=self.max_page_size)

    def _model_fields(self, queryset: Any) -> set[str]:
        """Return the set of concrete field names on the queryset's model."""
        return {field.name for field in queryset.model._meta.fields}

    def _declared_ordering(self, queryset: Any) -> tuple[str, ...]:
        """Return explicit queryset ordering, or fall back to model Meta."""
        declared = tuple(queryset.query.order_by)
        if not declared:
            declared = tuple(
                column
                for column in (queryset.model._meta.ordering or ())
                if isinstance(column, str)
            )
        return declared

    def _usable(self, queryset: Any, columns: tuple[str, ...]) -> list[str]:
        """Filter ordering column expressions to fields that exist on the model."""
        fields = self._model_fields(queryset)
        return [
            column for column in columns if isinstance(column, str) and column.lstrip("-") in fields
        ]


class PageNumberPagination(_OrderedPagination):
    """Page-number pagination: `{count, page, page_size, total_pages, results}`."""

    page_size = 20
    max_page_size = 100
    page_query_param = "page"
    page_size_query_param = "page_size"
    # Default to arrival order so admin queues are worked oldest-first.
    ordering: tuple[str, ...] = ("created_at",)

    def paginate_queryset(self, queryset: Any, request: Request, view: Any = None) -> list[Any]:
        """Slice the queryset for the requested page in a deterministic order."""
        self.request = request
        self.page_size = self._resolved_page_size(request)
        self.count = queryset.count()
        self.page_number = self._resolved_page_number(request)
        self.total_pages = math.ceil(self.count / self.page_size) if self.count else 0
        columns = self._usable(queryset, self._declared_ordering(queryset))
        if not columns:
            columns = self._usable(queryset, self.ordering)
        names = [column.lstrip("-") for column in columns]
        if "id" in self._model_fields(queryset) and "id" not in names:
            columns.append("id")
        self.ordering_columns = tuple(columns)
        ordered = queryset.order_by(*self.ordering_columns)
        start = (self.page_number - 1) * self.page_size
        return list(ordered[start : start + self.page_size])

    def _resolved_page_number(self, request: Request) -> int:
        """Return the 1-based page number from query params, clamped to at least 1."""
        return max(1, _int_param(request.query_params.get(self.page_query_param), 1))

    def get_paginated_response(self, data: Any) -> Response:
        """Wrap page results with total count and page metadata."""
        return Response(
            {
                "count": self.count,
                "page": self.page_number,
                "page_size": self.page_size,
                "total_pages": self.total_pages,
                "results": data,
            }
        )


class CursorPagination(_OrderedPagination):
    """Cursor pagination returning `{results, next_cursor, has_more}`.

    The cursor is base64url of a `django.core.signing` payload holding the last
    row's position and a fingerprint of the filter set. Coordinates are not part
    of that fingerprint: moving the caller recomputes distance, it does not
    change which rows are in scope.
    """

    page_size = 20
    max_page_size = 100
    cursor_query_param = "cursor"
    page_size_query_param = "limit"
    # Default to newest first by `seq` unless the endpoint specifies otherwise.
    ordering: tuple[str, ...] = ("-seq",)
    # Empty means "every query parameter that is not pagination or a caller
    # coordinate". A view with a filter that is not a query parameter sets it.
    filter_keys: tuple[str, ...] = ()

    has_more = False
    next_cursor: str | None = None

    def paginate_queryset(
        self,
        queryset: Any,
        request: Request,
        view: Any = None,
        *,
        filters: dict[str, Any] | None = None,
    ) -> list[Any]:
        """Return the next slice of rows strictly after the decoded cursor position."""
        self.request = request
        self.limit = self._resolved_page_size(request)
        self.ordering_columns = self._cursor_ordering(queryset)
        fingerprint = self._fingerprint(request, filters)
        ordered = queryset.order_by(*self.ordering_columns)

        cursor = request.query_params.get(self.cursor_query_param)
        if cursor:
            values = self._decode_cursor(cursor, fingerprint)
            ordered = ordered.filter(_keyset(self.ordering_columns, values))

        # One extra row answers `has_more` without a second query and without a
        # count, which a changing feed cannot make stable anyway.
        rows = list(ordered[: self.limit + 1])
        self.has_more = len(rows) > self.limit
        page = rows[: self.limit]
        last = page[-1] if page else None
        self.next_cursor = (
            self._encode_cursor(
                [getattr(last, column.lstrip("-")) for column in self.ordering_columns],
                fingerprint,
            )
            if self.has_more and last is not None
            else None
        )
        return page

    def _cursor_ordering(self, queryset: Any) -> tuple[str, ...]:
        """Build a total ordering by appending `seq` and `id` tie-breakers."""
        declared = list(self._usable(queryset, self._declared_ordering(queryset)))
        if not declared:
            declared = list(self._usable(queryset, self.ordering))
        names = [column.lstrip("-") for column in declared]
        if "seq" not in names and "seq" in self._model_fields(queryset):
            descending = bool(declared) and declared[0].startswith("-")
            declared.append("-seq" if descending else "seq")
        if "id" in self._model_fields(queryset) and "id" not in {
            column.lstrip("-") for column in declared
        }:
            declared.append("id")
        return tuple(declared)

    def _filters(self, request: Request, filters: dict[str, Any] | None) -> dict[str, Any]:
        """Extract the active filter parameters that bind the cursor scope."""
        if filters is not None:
            return dict(filters)
        if self.filter_keys:
            return {
                key: request.query_params[key]
                for key in self.filter_keys
                if key in request.query_params
            }
        return {
            key: value
            for key, value in request.query_params.items()
            if key not in NON_FILTER_PARAMS
        }

    def _fingerprint(self, request: Request, filters: dict[str, Any] | None) -> str:
        """Compute a SHA-256 digest of the canonicalised active filter set."""
        return hashlib.sha256(
            canonical_json(self._filters(request, filters)).encode("utf-8")
        ).hexdigest()

    def _encode_cursor(self, values: list[Any], fingerprint: str) -> str:
        """Sign and base64url-encode the cursor position and filter fingerprint."""
        payload = {"p": [_encode_position(value) for value in values], "f": fingerprint}
        signed = signing.dumps(payload, salt=CURSOR_SALT, compress=True)
        return base64.urlsafe_b64encode(signed.encode("utf-8")).rstrip(b"=").decode()

    def _cursor_ttl_seconds(self) -> int:
        """Return the cursor expiration lifetime in seconds."""
        hours = getattr(settings, "CURSOR_TTL_HOURS", 24)
        return int(hours * 3600)

    def _decode_cursor(self, cursor: str, fingerprint: str) -> list[Any]:
        """Verify, decode, and validate the cursor against the filter fingerprint."""
        try:
            padded = cursor + "=" * (-len(cursor) % 4)
            signed = base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8")
            payload = signing.loads(signed, salt=CURSOR_SALT, max_age=self._cursor_ttl_seconds())
        except (
            binascii.Error,
            UnicodeDecodeError,
            ValueError,
            signing.BadSignature,
        ) as exc:
            # Malformed, tampered, or expired cursors all map to INVALID_CURSOR.
            raise self._invalid_cursor() from exc

        if (
            not isinstance(payload, dict)
            or set(payload) != {"p", "f"}
            or not isinstance(payload["p"], list)
            or not isinstance(payload["f"], str)
            or len(payload["p"]) != len(self.ordering_columns)
        ):
            raise self._invalid_cursor()
        if not hmac.compare_digest(payload["f"], fingerprint):
            raise ApiError(
                ErrorCode.CURSOR_FILTER_MISMATCH,
                "This cursor was issued for a different filter set.",
            )
        return [_decode_position(value) for value in payload["p"]]

    def _invalid_cursor(self) -> ApiError:
        """Build the `INVALID_CURSOR` error raised for malformed or expired cursors."""
        return ApiError(
            ErrorCode.INVALID_CURSOR,
            "This cursor is not valid. Restart the listing.",
        )

    def get_paginated_response(self, data: Any) -> Response:
        """Wrap cursor-paginated results with `next_cursor` and `has_more`."""
        return Response(
            {
                "results": data,
                "next_cursor": self.next_cursor,
                "has_more": self.has_more,
            }
        )
