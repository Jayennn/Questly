"""Submitting and reading ratings.

The window and the participant check are the two rules that matter:

- **Only a `paid` quest accepts a rating.** Before payment there is nothing to
  judge; the work may still be refused.
- **Only the two participants, and only the counterparty.** The reviewee is
  derived from who is calling, so a rating can never be aimed at a third party.

The window closes `RATING_WINDOW_DAYS` after `paid_at` (FR-035). A closed window
answers `410` rather than deleting anything, so "this participant never rated" is
still observable — which is what a support question about a low score needs.

One module per concern, re-exported here because `apps.ratings.services` is the
name the views and the tests already use:

- `access` — the participants of a quest and the window it accepts ratings in,
  the two conditions both endpoints share.
- `submission` — the write, and the input validation in front of it.
- `reading` — E-38's body.

`reading.read` is a genuine owner-scoped read, but it stays here rather than in a
`selectors` package: it is only readable through the same participant and window
checks `submission` enforces, so a selector would have to import the services
that own them.
"""

from .access import RatingWindow, window_for
from .reading import read
from .submission import SubmitResult, submit

__all__ = [
    "RatingWindow",
    "SubmitResult",
    "read",
    "submit",
    "window_for",
]
