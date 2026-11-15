"""Reads: the account and verification queries a client asks for.

AGENTS.md draws the line this package exists to hold — services mutate, selectors
read. The verification services used to mix the two: `submit`, `approve`,
`reject`, `claim` and the retention sweep all write, while reading one
submission, reading the caller's latest, and paging the review queue only read.

`pending_for_review` is here rather than in `services` for the same reason: it is
a queue listing, and its only filter that is not a query parameter is the
caller's own claim. `retention_policy` stays in `services.verification`: it is
not a query but the contract's policy object assembled from settings.

Not every ORM call belongs here. `due_for_purge` and `stale_pending` stay where
they are — they are querysets the retention and expiry sweeps share with the
write that consumes them, not client-facing reads.
"""

from .profile import read_public_profile
from .verification import pending_for_review, read_latest, read_submission

__all__ = [
    "pending_for_review",
    "read_latest",
    "read_public_profile",
    "read_submission",
]
