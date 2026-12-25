import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections, transaction
from django.test import TransactionTestCase, override_settings, skipUnlessDBFeature
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.chat.models import Conversation, Message
from apps.chat.services import review_pending, send
from apps.moderation.models import ModerationAction, Report
from apps.notifications.models import Notification
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.services import (
    approve_application,
    reassign_applicant,
    withdraw_assignment,
)
from apps.quests.tests.helpers import make_quest, make_user
from apps.quests.tests.test_evidence import image_bytes
from apps.users.enums import Role
from config.storage import evidence_storage
from config.testing import ThrottleIsolatedTestCase
from config.testing_storage import TEST_REGION, private_bucket

REASON = "This message violates the harassment policy."


class ChatTests(ThrottleIsolatedTestCase):
    api: Any

    def setUp(self):
        self.giver, self.runner, self.applicant = make_user(), make_user(), make_user()
        self.quest = make_quest(self.giver, status=QuestStatus.APPLIED)
        self.first = QuestApplication.objects.create(
            quest=self.quest, adventurer=self.runner
        )
        self.second = QuestApplication.objects.create(
            quest=self.quest, adventurer=self.applicant
        )
        approve_application(self.giver, self.quest.pk, self.first.pk)
        self.api = APIClient()
        self.url = f"/api/v1/quests/{self.quest.pk}/chat/"
        self.api.force_authenticate(self.giver)

    def post(self, body, **fields):
        return self.api.post(self.url, {"body": body, **fields}, format="json")

    def get(self, **params):
        response = self.api.get(self.url, params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["data"]

    def admin(self):
        admin = make_user()
        admin.role = Role.ADMIN
        admin.save()
        self.api.force_authenticate(admin)

    def test_send_poll_and_page_specific_receipts(self):
        first = self.post("  Hello  ")
        self.assertEqual(first.status_code, 201)
        message = first.json()["data"]
        self.assertEqual(message["body"], "Hello")
        self.assertEqual(message["sender"]["id"], str(self.giver.pk))
        self.assertEqual(message["seq"], message["updated_seq"])
        event = Notification.objects.get(type="new_message")
        self.assertEqual(event.recipient, self.runner)
        self.assertEqual(
            event.payload,
            {
                "quest_id": str(self.quest.pk),
                "assignment_id": str(self.first.pk),
                "conversation_id": message["conversation_id"],
                "message_id": message["id"],
                "seq": message["seq"],
            },
        )
        second = self.post("Where?").json()["data"]
        own = self.get(mark_read="true")
        self.assertTrue(all(row["read_at"] is None for row in own["results"]))
        self.api.force_authenticate(self.runner)
        page = self.get(limit=1, mark_read="true")
        self.assertTrue(page["has_more"])
        self.assertEqual(page["results"][0]["id"], second["id"])
        self.assertIsNotNone(page["results"][0]["read_at"])
        older = self.get(cursor=page["next_cursor"])
        self.assertIsNone(older["results"][0]["read_at"])
        self.assertFalse(older["has_more"])
        self.api.force_authenticate(self.giver)
        changes = self.get(after_seq=own["latest_seq"])
        self.assertEqual(len(changes["results"]), 1)
        self.assertEqual(changes["results"][0]["seq"], second["seq"])
        self.assertGreater(changes["results"][0]["updated_seq"], second["seq"])
        self.assertEqual(self.get(after_seq=changes["latest_seq"])["results"], [])
        self.assertEqual(len(self.get(since=message["sent_at"])["results"]), 2)

    def test_pagination_and_cursor_isolation(self):
        for i in range(5):
            self.post(str(i))
        last = self.get(limit=2)
        self.assertEqual([m["body"] for m in last["results"]], ["3", "4"])
        page = self.get(after_seq=0, limit=2)
        self.assertEqual([m["body"] for m in page["results"]], ["0", "1"])
        next_page = self.get(after_seq=0, limit=2, cursor=page["next_cursor"])
        self.assertEqual([m["body"] for m in next_page["results"]], ["2", "3"])
        self.api.force_authenticate(self.runner)
        for params, code in [
            ({"cursor": last["next_cursor"]}, "CURSOR_FILTER_MISMATCH"),
            ({"cursor": "bad"}, "INVALID_CURSOR"),
            ({"after_seq": -1}, "VALIDATION_ERROR"),
        ]:
            response = self.api.get(self.url, params)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["error"]["code"], code)
        with override_settings(POLL_BACKFILL_MAX_ROWS=3):
            self.assertEqual(
                self.api.get(self.url, {"after_seq": 0}).json()["error"]["code"],
                "POLL_CURSOR_TOO_OLD",
            )

    def test_outsiders_cannot_read_send_mark_or_list_history(self):
        self.post("private")
        for actor in (self.applicant, make_user(), None):
            self.api.force_authenticate(actor)
            self.assertEqual(
                self.api.get(self.url, {"mark_read": "true"}).status_code,
                404 if actor else 401,
            )
            self.assertEqual(self.post("no").status_code, 403 if actor else 401)
            self.assertEqual(
                self.api.get(self.url + "history/").status_code, 403 if actor else 401
            )
        self.assertIsNone(Message.objects.get().read_at)

    def test_receipts_do_not_move_messages_into_later_pages_of_the_same_poll(self):
        for body in ("a", "b", "c"):
            self.post(body)
        self.api.force_authenticate(self.runner)
        params = {"after_seq": 0, "limit": 1, "mark_read": "true"}
        page = self.get(**params)
        for body in ("a", "b", "c"):
            self.assertEqual([row["body"] for row in page["results"]], [body])
            self.assertIsNotNone(page["results"][0]["read_at"])
            if body != "c":
                page = self.get(cursor=page["next_cursor"], **params)
        self.assertFalse(page["has_more"])
        self.assertIsNone(page["next_cursor"])
        self.api.force_authenticate(self.giver)
        receipts = self.get(after_seq=page["latest_seq"])
        self.assertEqual([row["body"] for row in receipts["results"]], ["a", "b", "c"])

    def test_reassignment_never_reuses_the_thread_or_delivers_old_drafts(self):
        message = self.post("private").json()["data"]
        old = message["conversation_id"]
        reassign_applicant(self.giver, self.quest.pk)
        self.assertEqual(self.api.get(self.url).status_code, 403)
        self.assertEqual(self.post("wait").status_code, 403)
        history = self.api.get(self.url + "history/").json()["data"]["results"]
        self.assertEqual(history[0]["message_count"], 1)
        self.assertEqual(history[0]["conversation_id"], old)
        self.assertTrue(self.get(conversation_id=old)["conversation"]["is_read_only"])
        approve_application(self.giver, self.quest.pk, self.second.pk)
        self.assertEqual(
            self.post("stale", assignment_id=str(self.first.pk)).status_code, 403
        )
        self.api.force_authenticate(self.applicant)
        self.assertEqual(self.get()["results"], [])
        self.assertEqual(
            self.api.get(self.url, {"conversation_id": old}).status_code, 404
        )
        self.assertEqual(self.post("new").status_code, 201)
        self.api.force_authenticate(self.runner)
        self.assertEqual(self.api.get(self.url).status_code, 404)
        self.assertEqual(self.post("old").status_code, 403)
        self.api.force_authenticate(self.giver)
        stale = self.api.get(
            self.url, {"assignment_id": str(self.first.pk), "mark_read": "true"}
        )
        self.assertEqual(stale.status_code, 403)
        self.assertIsNone(self.get()["results"][0]["read_at"])
        self.assertEqual(self.get()["results"][0]["body"], "new")
        self.assertEqual(self.get(conversation_id=old)["results"][0]["body"], "private")

    def test_withdrawal_closes_even_an_empty_conversation(self):
        withdraw_assignment(self.runner, self.quest.pk)
        row = self.api.get(self.url + "history/").json()["data"]["results"][0]
        self.assertEqual(row["assignment_outcome"], "adventurer_cancelled")
        self.assertEqual(row["message_count"], 0)

    def test_read_only_after_completion(self):
        self.post("done")
        self.api.force_authenticate(self.runner)
        for status in (
            QuestStatus.IN_PROGRESS,
            QuestStatus.COMPLETED,
            QuestStatus.PAID,
        ):
            self.quest.status = status
            self.quest.save()
            readonly = status != QuestStatus.IN_PROGRESS
            self.assertEqual(self.get()["conversation"]["is_read_only"], readonly)
            self.assertEqual(self.post("ok").status_code, 403 if readonly else 201)

    def test_validation_and_replay(self):
        for value in ("", "   ", "x" * 1001, 42):
            self.assertEqual(self.post(value).status_code, 400)
        self.assertEqual(self.post("jual narkoba").status_code, 422)
        self.assertFalse(Message.objects.exists())
        client_id = str(uuid.uuid4())
        for _ in range(2):
            self.assertEqual(
                self.post("x" * 1000, client_id=client_id).status_code, 201
            )
        self.assertEqual(len(self.get()["results"]), 1)
        self.assertEqual(Notification.objects.filter(type="new_message").count(), 1)

    def test_send_limit_does_not_prevent_polling(self):
        for _ in range(30):
            self.assertEqual(self.post("hello").status_code, 201)
        self.assertEqual(self.post("stop").status_code, 429)
        self.assertEqual(self.api.get(self.url).status_code, 200)

    def test_rollback_removes_event_and_position(self):
        with transaction.atomic():
            self.post("rollback")
            transaction.set_rollback(True)
        self.assertEqual(self.get()["latest_seq"], 0)
        self.assertFalse(Notification.objects.filter(type="new_message").exists())

    def test_moderation_and_report_are_atomic_and_pollable(self):
        original = self.post("reported").json()["data"]
        url = f"/api/v1/admin/chat/{original['id']}/"
        self.assertEqual(
            self.api.delete(url, {"reason": REASON}, format="json").status_code, 403
        )
        data = {
            "target_type": "message",
            "target_id": original["id"],
            "category": "harassment",
            "reason": REASON,
        }
        self.api.force_authenticate(self.applicant)
        self.assertEqual(
            self.api.post("/api/v1/reports/", data, format="json").status_code, 404
        )
        self.api.force_authenticate(self.runner)
        report = self.api.post("/api/v1/reports/", data, format="json").json()["data"][
            "report"
        ]
        self.admin()
        self.assertEqual(self.api.get(self.url).status_code, 404)
        invalid = self.api.delete(
            url, {"reason": REASON, "report_id": str(uuid.uuid4())}, format="json"
        )
        self.assertEqual(invalid.status_code, 404)
        self.assertIsNone(Message.objects.get().deleted_at)
        self.assertFalse(Notification.objects.filter(type="message_removed").exists())
        self.assertEqual(
            self.api.delete(url, {"reason": "short"}, format="json").status_code, 400
        )
        removed = self.api.delete(
            url, {"reason": REASON, "report_id": report["id"]}, format="json"
        )
        self.assertEqual(removed.status_code, 200, removed.content)
        self.assertEqual(
            removed.json()["data"]["report"]["resolution"], "message_deleted"
        )
        self.assertEqual(Report.objects.get().status, "resolved")
        self.assertEqual(
            self.api.delete(url, {"reason": REASON}, format="json").status_code, 409
        )
        self.assertTrue(
            ModerationAction.objects.filter(action="message_deleted").exists()
        )
        self.assertTrue(AuditLog.objects.filter(action="message_deleted").exists())
        self.assertEqual(Notification.objects.filter(type="message_removed").count(), 2)
        self.api.force_authenticate(self.runner)
        tombstone = self.get(after_seq=original["seq"])["results"][0]
        self.assertEqual(tombstone["body"], "")
        self.assertIsNotNone(tombstone["deleted_at"])
        self.assertEqual(tombstone["seq"], original["seq"])
        self.assertGreater(tombstone["updated_seq"], original["seq"])

    @override_settings(
        EVIDENCE_BUCKET_NAME="chat-test",
        AWS_ACCESS_KEY_ID="testing",
        AWS_SECRET_ACCESS_KEY="testing",
        AWS_S3_ENDPOINT_URL=None,
        AWS_S3_PUBLIC_ENDPOINT_URL=None,
        AWS_S3_REGION_NAME=TEST_REGION,
    )
    def test_private_pending_image_retry_then_removal(self):
        with private_bucket("chat-test"):
            bad = SimpleUploadedFile("fake.png", b"not a photo")
            self.assertEqual(self.api.post(self.url, {"file": bad}).status_code, 415)
            upload = SimpleUploadedFile("test.jpg", image_bytes())
            row = self.api.post(self.url, {"file": upload}).json()["data"]
            self.assertEqual(row["moderation_status"], "pending")
            self.assertIn("url", row["attachment"])
            key = Message.objects.get().object_key
            self.api.force_authenticate(self.runner)
            self.assertIsNone(self.get()["results"][0]["attachment"])
            self.assertFalse(Notification.objects.filter(type="new_message").exists())
            with (
                override_settings(CHAT_MODERATION_API_KEY="testing"),
                patch("apps.chat.content.flagged", return_value=False),
            ):
                self.assertEqual(review_pending(), 1)
            update = self.get(after_seq=row["seq"])["results"][0]
            self.assertIn("url", update["attachment"])
            self.assertTrue(Notification.objects.filter(type="new_message").exists())
            self.admin()
            with self.captureOnCommitCallbacks(execute=True):
                result = self.api.delete(
                    f"/api/v1/admin/chat/{row['id']}/",
                    {"reason": REASON},
                    format="json",
                )
                self.assertNotIn("report", result.json()["data"])
            self.assertFalse(evidence_storage().exists(key))


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentSendTests(TransactionTestCase):
    def test_concurrent_sends_have_distinct_positions(self):
        giver, runner = make_user(), make_user()
        quest = make_quest(giver, status=QuestStatus.ACCEPTED)
        assignment = QuestApplication.objects.create(
            quest=quest, adventurer=runner, status=ApplicationStatus.ACCEPTED
        )
        Conversation.objects.create(assignment=assignment)
        barrier = Barrier(2, timeout=10)

        def post(actor):
            try:
                barrier.wait()
                return send(actor, quest.pk, {"body": "hello"})["seq"]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(post, [giver, runner]), [1, 2])
