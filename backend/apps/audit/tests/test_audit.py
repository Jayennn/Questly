"""The audit log: append-only, and readable by an Admin.

The property worth testing is the one that makes the log worth reading — an
entry, once written, cannot be changed — plus the filters, because a filter value
that matches nothing while events exist is a query that silently lies.
"""

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditAction, AuditLog
from apps.audit.services import read, record
from apps.quests.tests.helpers import QuestApiMixin, make_user
from apps.users.enums import Role
from apps.users.services import suspend
from config.errors import ErrorCode, ServiceError

REASON = "Repeated harassment reported by three users."


def make_admin():
    admin = make_user()
    admin.role = Role.ADMIN
    admin.save(update_fields=["role"])
    return admin


class RecordTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()
        self.target = make_user()

    def test_an_entry_records_the_actor_and_the_object(self) -> None:
        entry = record(
            action=AuditAction.USER_SUSPENDED,
            object_type="user",
            object_id=self.target.id,
            actor=self.admin,
            metadata={"reason": REASON},
        )

        self.assertEqual(entry.actor, self.admin)
        self.assertEqual(entry.metadata["reason"], REASON)

    def test_a_system_entry_has_a_label_instead_of_an_actor(self) -> None:
        entry = record(
            action=AuditAction.WITHDRAWAL_SETTLED,
            object_type="withdrawal",
            actor_label="system",
        )

        self.assertIsNone(entry.actor)
        self.assertEqual(entry.actor_label, "system")

    def test_there_is_no_update_path(self) -> None:
        # Append-only is the property the log exists for. Nothing in the service
        # module updates a row; this asserts the module's surface stays that way.
        from apps.audit import services

        writers = [
            name
            for name in dir(services)
            if name.startswith(("update", "delete", "edit", "remove"))
        ]
        self.assertEqual(writers, [])


class ReadTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()
        self.one = make_user()
        self.two = make_user()

    def seed(self) -> None:
        record(
            action=AuditAction.USER_SUSPENDED,
            object_type="user",
            object_id=self.one.id,
            actor=self.admin,
        )
        record(
            action=AuditAction.USER_BANNED,
            object_type="user",
            object_id=self.two.id,
            actor=self.admin,
        )
        record(
            action=AuditAction.ESCROW_RELEASED,
            object_type="quest",
            object_id=self.one.id,
            actor_label="system",
        )

    def test_everything_is_returned_newest_first(self) -> None:
        self.seed()

        page = read({})

        self.assertEqual(page["count"], 3)
        self.assertEqual(page["results"][0]["action"], AuditAction.ESCROW_RELEASED)

    def test_the_action_filter_narrows_the_list(self) -> None:
        self.seed()

        page = read({"action": AuditAction.USER_BANNED})

        self.assertEqual(page["count"], 1)
        self.assertEqual(page["results"][0]["object_id"], str(self.two.id))

    def test_the_object_type_filter_narrows_the_list(self) -> None:
        self.seed()

        self.assertEqual(read({"object_type": "quest"})["count"], 1)

    def test_one_object_history_is_retrievable(self) -> None:
        self.seed()

        page = read({"object_type": "user", "object_id": str(self.one.id)})

        self.assertEqual(page["count"], 1)
        self.assertEqual(page["results"][0]["action"], AuditAction.USER_SUSPENDED)

    def test_the_actor_filter_narrows_the_list(self) -> None:
        self.seed()

        self.assertEqual(read({"actor_id": str(self.admin.id)})["count"], 2)

    def test_an_unknown_action_is_refused_rather_than_ignored(self) -> None:
        # A filter that silently matched nothing would hide the fact that the
        # caller asked for an event that does not exist.
        with self.assertRaises(ServiceError) as caught:
            read({"action": "not_a_real_action"})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.INVALID_QUERY_PARAMETERS)

    def test_an_unknown_object_type_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            read({"object_type": "spaceship"})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.INVALID_QUERY_PARAMETERS)

    def test_a_malformed_id_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            read({"object_id": "not-a-uuid"})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.INVALID_QUERY_PARAMETERS)

    def test_pagination_reports_the_pages(self) -> None:
        self.seed()

        page = read({"page": 2, "page_size": 2})

        self.assertEqual(page["count"], 3)
        self.assertEqual(page["total_pages"], 2)
        self.assertEqual(len(page["results"]), 1)

    def test_the_page_size_is_capped(self) -> None:
        self.seed()

        self.assertEqual(read({"page_size": 9999})["page_size"], 200)

    def test_an_empty_log_reads_as_zero(self) -> None:
        page = read({})

        self.assertEqual(page["count"], 0)
        self.assertEqual(page["total_pages"], 0)


class AuditEndpointTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.admin = make_admin()
        self.user = make_user()

    def test_authentication_is_required(self) -> None:
        self.assertEqual(self.get("/api/v1/admin/audit-logs/").status_code, 401)

    def test_an_ordinary_account_is_refused(self) -> None:
        self.authenticate(self.user)

        self.assertEqual(self.get("/api/v1/admin/audit-logs/").status_code, 403)

    def test_an_admin_reads_the_log(self) -> None:
        suspend(self.admin, self.user.id, {"reason": REASON})
        self.authenticate(self.admin)

        response = self.get("/api/v1/admin/audit-logs/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["action"], "user_suspended")
        self.assertEqual(data["results"][0]["actor"]["id"], str(self.admin.id))

    def test_the_filters_are_reachable_over_http(self) -> None:
        suspend(self.admin, self.user.id, {"reason": REASON})
        self.authenticate(self.admin)

        response = self.get("/api/v1/admin/audit-logs/?action=user_suspended")

        self.assertEqual(self.body(response)["data"]["count"], 1)

    def test_a_bad_filter_is_a_validation_error(self) -> None:
        self.authenticate(self.admin)

        response = self.get("/api/v1/admin/audit-logs/?action=nope")

        self.assertEqual(response.status_code, 400)
        body = self.body(response)["error"]
        self.assertIn("action", body["details"])
        self.assertEqual(body["code"], ErrorCode.INVALID_QUERY_PARAMETERS)


class SanctionEndpointsTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.admin = make_admin()
        self.user = make_user()

    def suspend(self, body=None):
        return self.post(
            f"/api/v1/admin/users/{self.user.id}/suspend/",
            body if body is not None else {"reason": REASON},
        )

    def test_an_ordinary_account_cannot_suspend(self) -> None:
        self.authenticate(self.user)

        response = self.suspend()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.PERMISSION_DENIED
        )

    def test_an_admin_suspends(self) -> None:
        self.authenticate(self.admin)

        response = self.suspend()

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["user"]["account_status"], "suspended")
        self.assertEqual(data["user"]["verification_status"], "verified")
        self.assertEqual(data["previous"]["account_status"], "active")

    def test_a_ban_reports_what_it_resolved(self) -> None:
        self.authenticate(self.admin)

        response = self.post(
            f"/api/v1/admin/users/{self.user.id}/ban/", {"reason": REASON}
        )

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["user"]["account_status"], "banned")
        self.assertEqual(data["resolved"]["cancelled_quests"], 0)
        self.assertEqual(data["resolved"]["sessions_revoked"], 0)

    def test_a_lift_restores_the_account(self) -> None:
        self.authenticate(self.admin)
        self.suspend()

        response = self.post(
            f"/api/v1/admin/users/{self.user.id}/sanction/lift/",
            {
                "reason": "The appeal was accepted after review.",
                "sanction_reason_code": "appeal_accepted",
                "confirm_verified": True,
            },
        )

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["user"]["account_status"], "active")
        self.assertEqual(data["previous"]["account_status"], "suspended")
        self.assertEqual(data["sessions_restored"], 0)

    def test_a_short_reason_is_a_validation_error(self) -> None:
        self.authenticate(self.admin)

        response = self.suspend({"reason": "bad"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("reason", self.body(response)["error"]["details"])

    def test_an_unknown_user_is_not_found(self) -> None:
        import uuid

        self.authenticate(self.admin)

        response = self.post(
            f"/api/v1/admin/users/{uuid.uuid4()}/suspend/", {"reason": REASON}
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.USER_NOT_FOUND)


class WritersTests(TestCase):
    """Every declared action has a writer.

    The inverse of the contract's R-17 defect: a filter value nothing writes
    returns an empty page, and an Admin reading it concludes the event never
    happened. This test is what keeps the catalogue and the writers in step.
    """

    def test_every_action_has_a_writer(self) -> None:
        import pathlib

        sources = list(pathlib.Path("apps").rglob("*.py"))
        written: set[str] = set()
        for path in sources:
            if "__pycache__" in str(path) or "migrations" in str(path):
                continue
            if path.name in {"models.py", "services.py"} and "audit" in str(path):
                continue
            text = path.read_text()
            for value in AuditAction.values:
                if f"AuditAction.{value.upper()}," in text or (
                    f"AuditAction.{value.upper()}" in text and "record(" in text
                ):
                    written.add(value)

        self.assertEqual(
            set(AuditAction.values) - written,
            set(),
            "these actions are declared but no service writes them",
        )

    def test_an_escrow_release_is_audited(self) -> None:
        from apps.quests.enums import ApplicationStatus, QuestStatus
        from apps.quests.models import QuestApplication
        from apps.quests.services import confirm_completion
        from apps.quests.tests.helpers import fund, make_quest, make_user
        from apps.wallet.services import hold_for_quest

        giver = make_user()
        adventurer = make_user()
        fund(giver)
        quest = make_quest(giver, status=QuestStatus.COMPLETED)
        hold_for_quest(giver, quest)
        quest.completed_at = timezone.now()
        quest.save(update_fields=["completed_at"])
        QuestApplication.objects.create(
            quest=quest,
            adventurer=adventurer,
            status=ApplicationStatus.ACCEPTED,
            decided_at=timezone.now(),
        )

        confirm_completion(giver, quest.id)

        entry = AuditLog.objects.get(action=AuditAction.ESCROW_RELEASED)
        self.assertEqual(entry.object_id, quest.id)
        self.assertEqual(entry.metadata["adventurer_id"], str(adventurer.id))

    def test_a_verification_decision_is_audited_without_the_identity_number(
        self,
    ) -> None:
        from django.test import override_settings

        from apps.users.services import submit
        from apps.users.services.verification import approve
        from apps.users.tests.test_documents import UploadFile, image_bytes
        from config.testing_storage import TEST_BUCKET, TEST_REGION, private_bucket

        applicant = make_user(verified=False)
        with (
            private_bucket(),
            override_settings(
                KTP_BUCKET_NAME=TEST_BUCKET,
                AWS_ACCESS_KEY_ID="testing",
                AWS_SECRET_ACCESS_KEY="testing",
                AWS_S3_ENDPOINT_URL=None,
                AWS_S3_REGION_NAME=TEST_REGION,
                AWS_S3_ADDRESSING_STYLE="virtual",
            ),
        ):
            submission = submit(
                applicant,
                {
                    "document_type": "ktp",
                    "legal_name": "Rani Puspita",
                    "id_number": "3201234567890123",
                    "file": UploadFile(image_bytes(), name="ktp.jpg"),
                },
            )

            approve(make_admin(), submission.id, name_matches_document=True)

        entry = AuditLog.objects.get(action=AuditAction.VERIFICATION_APPROVED)
        self.assertEqual(entry.metadata["legal_name"], "Rani Puspita")
        self.assertNotIn("3201234567890123", str(entry.metadata))


class ModerationWritersTests(TestCase):
    """The moderation actions have writers too.

    Same rule as `WritersTests`, one table over: a decision type nothing writes is
    a filter that returns an empty page, which an Admin reads as "nobody ever
    decided this".
    """

    def test_every_moderation_action_has_a_writer(self) -> None:
        import pathlib

        from apps.moderation.models import ModerationActionType

        written: set[str] = set()
        for path in pathlib.Path("apps").rglob("*.py"):
            if "__pycache__" in str(path) or "migrations" in str(path):
                continue
            if path.name == "models.py":
                continue
            text = path.read_text()
            for value in ModerationActionType.values:
                if f"ModerationActionType.{value.upper()}" in text:
                    written.add(value)

        self.assertEqual(
            set(ModerationActionType.values) - written,
            set(),
            "these moderation actions are declared but no service writes them",
        )
