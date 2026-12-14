"""Test helpers shared by the users test modules.

`rest_framework` ships no type stubs, so `APIClient` methods resolve to a union
that includes the `RequestFactory` return type. The casts here keep the tests
type-checkable without sprinkling `cast(...)` through every assertion.
"""

import json
from typing import Any, cast

from django.http import HttpResponse
from rest_framework.test import APIClient

from apps.users.models import User
from config.testing import ThrottleIsolatedTestCase

PASSWORD = "Password123!"


class ApiTestMixin(ThrottleIsolatedTestCase):
    api: APIClient
    user: User

    def post(self, path: str, data: dict[str, Any]) -> HttpResponse:
        return cast(HttpResponse, self.api.post(path, data, format="json"))

    def put(self, path: str, data: dict[str, Any]) -> HttpResponse:
        return cast(HttpResponse, self.api.put(path, data, format="json"))

    def patch(self, path: str, data: dict[str, Any]) -> HttpResponse:
        return cast(HttpResponse, self.api.patch(path, data, format="json"))

    def delete(self, path: str, data: dict[str, Any] | None = None) -> HttpResponse:
        return cast(HttpResponse, self.api.delete(path, data or {}, format="json"))

    def get(self, path: str) -> HttpResponse:
        return cast(HttpResponse, self.api.get(path))

    def body(self, response: HttpResponse) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(response.content))

    def login(self, email: str | None = None) -> dict[str, str]:
        response = self.post(
            "/api/v1/auth/login/",
            {"email": email or self.user.email, "password": PASSWORD},
        )
        self.assertEqual(response.status_code, 200)
        return cast(dict[str, str], self.body(response)["data"]["tokens"])

    def use(self, tokens: dict[str, str]) -> None:
        self.api.credentials(HTTP_AUTHORIZATION="Bearer " + tokens["access"])
