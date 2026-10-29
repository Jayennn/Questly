"""Allocation of monotonic watermark values from PostgreSQL sequences.

Several tables carry a sequence number that a client uses as a polling watermark:
ledger entries, location updates, and messages all need values that are strictly
increasing and never reused. This module is the one place that reads a sequence,
so the reasoning behind the choice is written once.

A sequence rather than `MAX(seq) + 1`: the latter needs a lock over the whole
table, and two concurrent writers that each read the same maximum would collide
on the unique index. A sequence hands out values without coordination, and the
unique index stays as the backstop rather than as the mechanism.
"""

from __future__ import annotations

from django.db import connection


def allocate(sequence_name: str, count: int = 1) -> list[int]:
    """Reserve `count` ascending values from the named sequence.

    The values come back in ascending order because `nextval` is called once per
    row of `generate_series`. Reserving several at once is what lets a caller
    write a batch of rows with a single round trip instead of one per row.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT nextval(%s) FROM generate_series(1, %s)",
            [sequence_name, count],
        )
        return [row[0] for row in cursor.fetchall()]
