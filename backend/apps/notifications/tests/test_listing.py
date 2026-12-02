"""E-47: the inbox listing, its filters, its cursor, and its counts."""

import uuid

from apps.notifications.enums import NotificationType
from apps.notifications.tests.helpers import NotificationApiMixin, make_notification
from apps.quests.tests.helpers import make_user


class NotificationListTests(NotificationApiMixin):
    def setUp(self) -> None:
        super().setUp()
        self.user = make_user()
        self.authenticate(self.user)

    def list(self, query: str = "") -> dict:
        response = self.get(f"/api/v1/notifications/{query}")
        self.assertEqual(response.status_code, 200)
        return self.data(response)

    def test_an_empty_inbox_is_an_empty_page_not_an_error(self) -> None:
        data = self.list()

        self.assertEqual(data["results"], [])
        self.assertIsNone(data["next_cursor"])
        self.assertFalse(data["has_more"])
        self.assertEqual(data["latest_seq"], 0)
        self.assertEqual(data["unread_count"], 0)

    def test_results_are_newest_first_by_seq(self) -> None:
        first = make_notification(self.user)
        second = make_notification(self.user)
        third = make_notification(self.user)

        data = self.list()

        self.assertEqual(
            [row["id"] for row in data["results"]],
            [str(third.id), str(second.id), str(first.id)],
        )
        # `seq` is ascending by insertion and descending in the page.
        seqs = [row["seq"] for row in data["results"]]
        self.assertEqual(seqs, sorted(seqs, reverse=True))

    def test_each_row_carries_the_contract_shape(self) -> None:
        notification = make_notification(
            self.user,
            type=NotificationType.APPLICATION_APPROVED,
            payload={"quest_id": str(uuid.uuid4())},
        )

        row = self.list()["results"][0]

        self.assertEqual(
            set(row),
            {"id", "seq", "type", "payload", "read_at", "created_at"},
        )
        self.assertEqual(row["id"], str(notification.id))
        self.assertEqual(row["type"], "application_approved")
        self.assertIsNone(row["read_at"])
        self.assertEqual(row["payload"], notification.payload)

    def test_pagination_walks_the_whole_inbox_once(self) -> None:
        rows = [make_notification(self.user) for _ in range(5)]

        first = self.list("?limit=2")
        self.assertEqual(len(first["results"]), 2)
        self.assertTrue(first["has_more"])
        self.assertIsNotNone(first["next_cursor"])

        seen = [row["id"] for row in first["results"]]
        cursor = first["next_cursor"]
        while cursor is not None:
            page = self.list(f"?limit=2&cursor={cursor}")
            seen.extend(row["id"] for row in page["results"])
            cursor = page["next_cursor"]

        self.assertEqual(len(seen), 5)
        self.assertEqual(set(seen), {str(row.id) for row in rows})
        # No row appears twice, which is what the total order on `seq` buys.
        self.assertEqual(len(seen), len(set(seen)))

    def test_the_last_page_reports_no_cursor(self) -> None:
        make_notification(self.user)

        data = self.list("?limit=20")

        self.assertFalse(data["has_more"])
        self.assertIsNone(data["next_cursor"])

    def test_unread_only_excludes_read_rows(self) -> None:
        make_notification(self.user, read=True)
        unread = make_notification(self.user)

        data = self.list("?unread_only=true")

        self.assertEqual([row["id"] for row in data["results"]], [str(unread.id)])

    def test_the_type_filter_accepts_a_list_and_ignores_case(self) -> None:
        make_notification(self.user, type=NotificationType.NEW_RATING)
        approved = make_notification(
            self.user, type=NotificationType.APPLICATION_APPROVED
        )

        data = self.list("?type=APPLICATION_APPROVED,new_rating")
        self.assertEqual(len(data["results"]), 2)

        data = self.list("?type=application_approved")
        self.assertEqual([row["id"] for row in data["results"]], [str(approved.id)])

    def test_an_unknown_type_is_refused_naming_the_parameter(self) -> None:
        response = self.get("/api/v1/notifications/?type=not_a_type")

        self.assertEqual(response.status_code, 400)
        error = self.body(response)["error"]
        self.assertEqual(error["code"], "VALIDATION_ERROR")
        self.assertIn("type", error["details"])
        self.assertIn("not_a_type", error["details"]["type"][0])

    def test_after_seq_is_a_polling_watermark(self) -> None:
        first = make_notification(self.user)
        second = make_notification(self.user)

        data = self.list(f"?after_seq={first.seq}")

        self.assertEqual([row["id"] for row in data["results"]], [str(second.id)])

    def test_unread_count_ignores_the_filters(self) -> None:
        make_notification(self.user, type=NotificationType.NEW_RATING)
        make_notification(self.user, type=NotificationType.APPLICATION_APPROVED)
        make_notification(self.user, type=NotificationType.NEW_RATING, read=True)

        data = self.list("?type=application_approved")

        self.assertEqual(len(data["results"]), 1)
        # The badge is about the inbox, not about the filter being read.
        self.assertEqual(data["unread_count"], 2)

    def test_latest_seq_is_the_inbox_maximum_not_the_page_maximum(self) -> None:
        make_notification(self.user)
        newest = make_notification(self.user)

        data = self.list("?limit=1")

        self.assertEqual(len(data["results"]), 1)
        self.assertEqual(data["latest_seq"], newest.seq)

    def test_another_accounts_notifications_are_absent(self) -> None:
        other = make_user()
        make_notification(other)
        mine = make_notification(self.user)

        data = self.list()

        self.assertEqual([row["id"] for row in data["results"]], [str(mine.id)])
        self.assertEqual(data["unread_count"], 1)

    def test_an_oversized_limit_is_clamped_not_refused(self) -> None:
        response = self.get("/api/v1/notifications/?limit=1000")

        self.assertEqual(response.status_code, 200)

    def test_a_non_integer_limit_is_refused(self) -> None:
        response = self.get("/api/v1/notifications/?limit=lots")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], "VALIDATION_ERROR")

    def test_unauthenticated_is_401(self) -> None:
        self.api.force_authenticate(None)

        response = self.get("/api/v1/notifications/")

        self.assertEqual(response.status_code, 401)

    def test_the_listing_is_a_constant_number_of_queries(self) -> None:
        for _ in range(6):
            make_notification(self.user)

        # Rows, latest_seq, unread_count: a page of any size costs the same.
        with self.assertNumQueries(3):
            self.list()


class NotificationCursorTests(NotificationApiMixin):
    def setUp(self) -> None:
        super().setUp()
        self.user = make_user()
        self.authenticate(self.user)
        for _ in range(3):
            make_notification(self.user)

    def first_cursor(self) -> str:
        data = self.data(self.get("/api/v1/notifications/?limit=1"))
        return str(data["next_cursor"])

    def test_a_tampered_cursor_is_refused(self) -> None:
        cursor = self.first_cursor()

        response = self.get(f"/api/v1/notifications/?limit=1&cursor={cursor}x")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], "INVALID_CURSOR")

    def test_a_malformed_cursor_is_refused(self) -> None:
        response = self.get("/api/v1/notifications/?cursor=not-a-cursor")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], "INVALID_CURSOR")

    def test_a_cursor_from_another_filter_set_is_refused(self) -> None:
        cursor = self.first_cursor()

        response = self.get(
            f"/api/v1/notifications/?limit=1&unread_only=true&cursor={cursor}"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], "CURSOR_FILTER_MISMATCH")

    def test_the_same_filters_with_a_reordered_type_list_are_compatible(self) -> None:
        make_notification(self.user, type=NotificationType.NEW_RATING)
        make_notification(self.user, type=NotificationType.QUEST_EXPIRED)

        data = self.data(
            self.get("/api/v1/notifications/?limit=1&type=quest_expired,new_rating")
        )
        cursor = data["next_cursor"]

        response = self.get(
            f"/api/v1/notifications/?limit=1&type=new_rating,quest_expired&cursor={cursor}"
        )

        self.assertEqual(response.status_code, 200)
