"""E-50 and E-51: registering a device, and forgetting one."""

from django.http import HttpResponse

from apps.notifications.models import PushDevice
from apps.notifications.tests.helpers import NotificationApiMixin
from apps.quests.tests.helpers import make_user

TOKEN = "ExponentPushToken[xxxxxxxxxxxxxxxxxxxxxx]"
OTHER_TOKEN = "ExpoPushToken[yyyyyyyyyyyyyyyyyyyyyy]"


class RegisterDeviceTests(NotificationApiMixin):
    def setUp(self) -> None:
        super().setUp()
        self.user = make_user()
        self.authenticate(self.user)

    def register(self, token: str = TOKEN, platform: str = "android") -> HttpResponse:
        return self.post(
            "/api/v1/devices/",
            {"expo_push_token": token, "platform": platform},
        )

    def test_a_new_token_creates_a_device(self) -> None:
        response = self.register()

        self.assertEqual(response.status_code, 201)
        data = self.data(response)
        self.assertEqual(data["platform"], "android")
        self.assertIsNotNone(data["last_seen_at"])
        self.assertTrue(PushDevice.objects.filter(expo_push_token=TOKEN).exists())

    def test_registering_the_same_token_again_refreshes_the_same_row(self) -> None:
        first = self.data(self.register())
        second = self.data(self.register())

        self.assertEqual(first["id"], second["id"])
        self.assertEqual(PushDevice.objects.filter(expo_push_token=TOKEN).count(), 1)

    def test_a_token_already_owned_by_another_account_is_reassigned(self) -> None:
        stranger = make_user()
        PushDevice.objects.create(
            user=stranger,
            expo_push_token=TOKEN,
            platform="android",
            last_seen_at="2026-01-01T00:00:00Z",
        )

        response = self.register()

        self.assertEqual(response.status_code, 201)
        device = PushDevice.objects.get(expo_push_token=TOKEN)
        # The device changed hands: one row, now the caller's. Two rows would
        # deliver one account's notifications to another.
        self.assertEqual(device.user_id, self.user.id)
        self.assertEqual(PushDevice.objects.filter(expo_push_token=TOKEN).count(), 1)

    def test_a_token_that_is_not_an_expo_token_is_refused(self) -> None:
        response = self.register(token="not-a-token")

        self.assertEqual(response.status_code, 400)
        error = self.body(response)["error"]
        self.assertEqual(error["code"], "VALIDATION_ERROR")
        self.assertIn("expo_push_token", error["details"])

    def test_an_unknown_platform_is_refused(self) -> None:
        response = self.register(platform="windows")

        self.assertEqual(response.status_code, 400)
        self.assertIn("platform", self.body(response)["error"]["details"])

    def test_unauthenticated_is_401(self) -> None:
        self.api.force_authenticate(None)

        self.assertEqual(self.register().status_code, 401)

    def test_the_limit_refuses_after_the_allowance(self) -> None:
        """The scope is wired: 60 an hour, then a refusal.

        Sixty real calls rather than a patched rate, because a rate patched onto
        the throttle class proves the patch, not that the view carries the scope
        — which is the defect this test exists to catch.
        """
        for _ in range(60):
            self.assertEqual(self.register().status_code, 201)

        response = self.register()

        self.assertEqual(response.status_code, 429)
        self.assertEqual(self.body(response)["error"]["code"], "RATE_LIMITED")


class RemoveDeviceTests(NotificationApiMixin):
    def setUp(self) -> None:
        super().setUp()
        self.user = make_user()
        self.authenticate(self.user)
        self.post("/api/v1/devices/", {"expo_push_token": TOKEN, "platform": "ios"})

    def remove(self, token: str = TOKEN) -> HttpResponse:
        return self.delete(f"/api/v1/devices/{token}/")

    def test_removing_the_own_device_is_204_and_deletes_the_row(self) -> None:
        response = self.remove()

        self.assertEqual(response.status_code, 204)
        self.assertFalse(PushDevice.objects.filter(expo_push_token=TOKEN).exists())

    def test_removing_it_again_is_404(self) -> None:
        self.remove()

        response = self.remove()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.body(response)["error"]["code"], "RESOURCE_NOT_FOUND")

    def test_another_accounts_device_is_404_and_survives(self) -> None:
        stranger = make_user()
        self.post(
            "/api/v1/devices/",
            {"expo_push_token": OTHER_TOKEN, "platform": "android"},
        )
        PushDevice.objects.filter(expo_push_token=OTHER_TOKEN).update(user=stranger)

        response = self.remove(OTHER_TOKEN)

        self.assertEqual(response.status_code, 404)
        self.assertTrue(PushDevice.objects.filter(expo_push_token=OTHER_TOKEN).exists())

    def test_unauthenticated_is_401(self) -> None:
        self.api.force_authenticate(None)

        self.assertEqual(self.remove().status_code, 401)
