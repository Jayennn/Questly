"""One canonical JSON serialisation for anything that must be fingerprinted.

Two things hash a request: the idempotency fingerprint over a request body and
the cursor fingerprint over a filter set. Both must produce the same bytes for
the same logical value regardless of key order, so the serialisation lives here
once instead of being written twice and drifting.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any


def canonical_json(value: Any) -> str:
    """Serialise `value` so that equal values always produce equal bytes.

    A `QueryDict` from a form-encoded request exposes repeated keys through
    `lists()`, so it is flattened first; otherwise `dumps` would keep only the
    last value and two different submissions would fingerprint identically.

    `default=str` covers the scalar types JSON has no form for (a UUID, a
    Decimal, a datetime). It must never fire for a set or a dict, because a set
    would serialise in hash order and two equal values would fingerprint
    differently; callers fingerprint request bodies, which are JSON-derived and
    therefore already free of unordered collections.
    """
    if hasattr(value, "lists"):
        value = {key: values for key, values in value.lists()}
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def iso_utc(moment: datetime | None) -> str | None:
    """Format a timestamp the way every response body formats one.

    Second precision in UTC with a `Z` suffix, so a client can compare two
    timestamps from different endpoints as strings and get the same answer a
    parser would. `None` passes through: an absent timestamp is a fact about
    the record, not a formatting problem.
    """
    if moment is None:
        return None
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
