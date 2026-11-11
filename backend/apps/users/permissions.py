"""Authorization rules that are not "is the caller signed in".

Kept in one module so the answer to "who may do this" is greppable. A permission
scattered across views is a permission some view forgets.
"""

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.users.enums import AccountStatus


class IsAdmin(BasePermission):
    """Only accounts with the `admin` role.

    Reads `role` from the row the authentication layer loaded, which is a fresh
    read per request. A token minted before a demotion therefore stops working
    immediately rather than when it expires — the right window for a permission
    that can approve identities.

    An inactive account is refused here too, not only in authentication, so a
    suspended admin cannot act through a request that skipped that check.
    """

    message = "This action requires an administrator"

    # The stubs declare `Literal[True]`; this permission can refuse.
    def has_permission(self, request: Request, view: APIView) -> bool:  # type: ignore[override]
        user = getattr(request, "user", None)
        if user is None or not getattr(user, "is_authenticated", False):
            return False
        if getattr(user, "account_status", None) != AccountStatus.ACTIVE:
            return False
        return bool(getattr(user, "is_admin", False))
