"""HTTP surface for quests.

Every handler here does the same three things: read the request, call one
service or selector, and turn the result into the response envelope. Rules live
in `apps.quests.services`, so nothing in this module decides whether an operation
is allowed.

One module per resource, re-exported here because `apps.quests.urls` and any
caller refer to `views.<name>`:

- `quest` — the listing, publishing, one quest, and the lifecycle transitions.
- `application` — applying, the applicant list, approve/reject, and withdrawal.
- `evidence` — completion photos: upload (E-34), read (E-35), and removal.

`helpers` holds the one-line timestamp formatter the two share.
"""

from .application import (
    admin_release_suspended_assignee,
    applicants,
    apply_to_quest,
    approve,
    reassign,
    reject,
    release_suspended_assignee,
    withdraw,
)
from .evidence import evidence, remove
from .quest import cancel, complete, confirm, detail, index, revision, start
from .tip import tip

__all__ = [
    "admin_release_suspended_assignee",
    "applicants",
    "apply_to_quest",
    "approve",
    "cancel",
    "complete",
    "confirm",
    "detail",
    "evidence",
    "index",
    "reassign",
    "reject",
    "release_suspended_assignee",
    "remove",
    "revision",
    "start",
    "tip",
    "withdraw",
]
