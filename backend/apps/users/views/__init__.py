"""HTTP surface for accounts.

Each handler reads the request, calls one service function, and shapes the
response. No rule about whether an operation is allowed lives in this module.

One module per resource, re-exported here because `apps.users.urls` and any
caller refer to `views.<name>`:

- `auth` — register, login, refresh, logout.
- `profile` — the caller's own profile, and another account's public one.
- `listing` — the account listing.
- `admin_listing` — the same listing, for an Admin, with moderation fields.
- `verification` — the account's own verification request.
- `admin_verification` — the review queue, the claim, and the decisions.
- `admin_sanctions` — suspend, ban and lift.
"""

from .admin_listing import admin_index
from .admin_sanctions import ban_user, lift_sanction, suspend_user
from .admin_verification import (
    approve_verification,
    claim_verification,
    reject_verification,
    verification_detail,
    verification_queue,
)
from .auth import (
    login,
    logout,
    refresh,
    register,
    resend_otp,
    verify_otp,
)
from .listing import index
from .profile import avatar, me, public_profile
from .verification import extract_ktp, my_verification

__all__ = [
    "admin_index",
    "approve_verification",
    "avatar",
    "ban_user",
    "claim_verification",
    "extract_ktp",
    "index",
    "lift_sanction",
    "login",
    "logout",
    "me",
    "my_verification",
    "public_profile",
    "refresh",
    "register",
    "reject_verification",
    "resend_otp",
    "suspend_user",
    "verification_detail",
    "verification_queue",
    "verify_otp",
]
