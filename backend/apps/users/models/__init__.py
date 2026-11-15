"""The account, its sessions, and the identity it proves.

One module per concept, re-exported here because `apps.users.models` is the name
Django, the migrations and every caller already use. The split is for
navigation; the import path stays.

- `user` — `User`, the account row and the flags a permission class reads.
- `token` — `RevokedToken`, the ids a logout has to remember.
- `verification` — `VerificationSubmission` and the `ReviewClaim` an Admin takes
  on one of them.

`ReviewClaim` lives beside `VerificationSubmission` rather than in a module of
its own: a claim exists only on a submission, is deleted with it, and is one row
per submission — the two are one concept read from two sides.
"""

from .token import RevokedToken
from .user import User
from .verification import ReviewClaim, VerificationSubmission

__all__ = [
    "ReviewClaim",
    "RevokedToken",
    "User",
    "VerificationSubmission",
]
