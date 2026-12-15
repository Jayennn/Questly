"""The Admin account directory.

The endpoint exists because the public listing structurally cannot serve it: it
returns `PublicProfileSerializer`, so a row carries no `account_status` and a
filter on that field would produce a list of accounts with no visible reason they
are in it.

What these tests pin down is that the widening is scoped to `IsAdmin` and stops
short of the contact details a list does not need — the regression the public
listing was already fixed for.
"""

import json
from typing import Any, cast

from django.contrib.auth.hashers import make_password
from django.http import HttpResponse
from rest_framework.test import APIClient

from apps.users.enums import AccountStatus, Role, VerificationStatus
from apps.users.models import User
from config.errors import ErrorCode
from config.testing import ThrottleIsolatedTestCase

PASSWORD = "Password123!"


def make_account(
    username: str,
    *,
    role: str = Role.USER,
    account_status: str = AccountStatus.ACTIVE,
    verification_status: str = VerificationStatus.UNVERIFIED,
) -> User:
    return User.objects.create(
        username=username,
        email=f"{username}@questly.app",
        phone_number=f"+628123456{len(username):04d}",
        password=make_password(PASSWORD),
        is_email_verified=True,
        role=role,
        account_status=account_status,
        verification_status=verification_status,
    )


class AdminAccountListTests(ThrottleIsolatedTestCase):
    api: APIClient

    def setUp(self) -> None:
        self.api = APIClient()
        self.admin = make_account("directory_admin", role=Role.ADMIN)
        self.active = make_account(
            "plain_user", verification_status=VerificationStatus.VERIFIED
        )
        self.banned = make_account("banned_user", account_status=AccountStatus.BANNED)

    def authenticate(self, user: User) -> None:
        self.api.force_authenticate(user)

    def get(self, path: str, query: dict[str, str] | None = None) -> HttpResponse:
        return cast(HttpResponse, self.api.get(path, query or {}))

    def body(self, response: HttpResponse) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(response.content))

    def rows(self, response: HttpResponse) -> dict[str, dict[str, Any]]:
        data = self.body(response)["data"]
        return {row["username"]: row for row in data["results"]}

    # ------------------------------------------------------------ authorization

    def test_a_non_admin_is_refused(self) -> None:
        self.authenticate(self.active)

        response = self.get("/api/v1/admin/users/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.PERMISSION_DENIED
        )

    def test_an_unauthenticated_caller_is_refused(self) -> None:
        response = self.get("/api/v1/admin/users/")

        self.assertEqual(response.status_code, 401)

    # ------------------------------------------------------------------- shape

    def test_a_row_carries_the_moderation_state(self) -> None:
        self.authenticate(self.admin)

        rows = self.rows(self.get("/api/v1/admin/users/"))

        # The whole reason for the endpoint: the field the filter uses is visible.
        self.assertEqual(rows["banned_user"]["account_status"], AccountStatus.BANNED)
        self.assertEqual(
            rows["plain_user"]["verification_status"], VerificationStatus.VERIFIED
        )
        self.assertEqual(rows["plain_user"]["email"], "plain_user@questly.app")

    def test_a_row_omits_the_phone_number(self) -> None:
        self.authenticate(self.admin)

        rows = self.rows(self.get("/api/v1/admin/users/"))

        # A directory that prints every phone number is a contact list; the
        # detail endpoint is where that field belongs.
        self.assertNotIn("phone_number", rows["plain_user"])

    # ----------------------------------------------------------------- filters

    def test_the_account_status_filter_narrows_the_list(self) -> None:
        self.authenticate(self.admin)

        rows = self.rows(
            self.get("/api/v1/admin/users/", {"account_status": AccountStatus.BANNED})
        )

        self.assertEqual(list(rows), ["banned_user"])

    def test_the_search_filter_matches_a_username(self) -> None:
        self.authenticate(self.admin)

        rows = self.rows(self.get("/api/v1/admin/users/", {"search": "plain"}))

        self.assertEqual(list(rows), ["plain_user"])

    def test_an_unknown_status_is_refused_rather_than_matching_nothing(self) -> None:
        self.authenticate(self.admin)

        response = self.get("/api/v1/admin/users/", {"account_status": "dormant"})

        # A filter value that silently matches nothing reads as "no such
        # account", which is the wrong answer to give an operator.
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.INVALID_QUERY_PARAMETERS,
        )

    # ------------------------------------------------- the public listing stays

    def test_the_public_listing_is_not_widened(self) -> None:
        self.authenticate(self.active)

        response = self.get("/api/v1/users/")

        self.assertEqual(response.status_code, 200)
        row = self.body(response)["data"]["results"][0]
        self.assertNotIn("email", row)
        self.assertNotIn("account_status", row)
        self.assertNotIn("verification_status", row)
