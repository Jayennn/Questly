"""Account use cases: registration, sessions, profiles, listing, verification.

Reads live in `apps.users.selectors`, per AGENTS.md's split: the review queue,
one submission for a reviewer, the caller's latest submission, and another
account's public profile are queries rather than decisions. `retention_policy`
stays here because it is the contract's policy object assembled from settings,
not a read of a row.
"""

from .auth import (
    login,
    logout,
    refresh_access_token,
    register_user,
    resend_email_otp,
    verify_email_otp,
)
from .avatars import clear_avatar, set_avatar
from .deactivation import deactivate_account
from .profiles import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    AccountPage,
    list_accounts,
    update_profile,
)
from .sanctions import (
    SanctionResult,
    ban,
    expire_suspensions,
    lift,
    suspend,
)
from .verification import (
    approve,
    claim,
    due_for_purge,
    expire_stale,
    extract_ktp_preview,
    payload,
    purge_expired_documents,
    reject,
    retention_policy,
    stale_pending,
    submit,
)

__all__ = [
    "DEFAULT_PAGE_SIZE",
    "MAX_PAGE_SIZE",
    "AccountPage",
    "SanctionResult",
    "approve",
    "ban",
    "claim",
    "clear_avatar",
    "deactivate_account",
    "due_for_purge",
    "expire_stale",
    "expire_suspensions",
    "extract_ktp_preview",
    "lift",
    "list_accounts",
    "login",
    "logout",
    "payload",
    "purge_expired_documents",
    "refresh_access_token",
    "register_user",
    "reject",
    "resend_email_otp",
    "retention_policy",
    "set_avatar",
    "stale_pending",
    "submit",
    "suspend",
    "update_profile",
    "verify_email_otp",
]
