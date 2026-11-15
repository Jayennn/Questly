"""The HTTP surface of reports and Admin moderation.

The service tests prove the rules; these prove the routes, the status codes, and
that a non-Admin is refused by every one of them. A permission that exists on the
service but not on the route is a permission nobody has.
"""

import uuid
from datetime import timedelta
from typing import cast

from django.http import HttpResponse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditAction, AuditLog
from apps.moderation.models import Report
from apps.quests.enums import QuestStatus
from apps.quests.tests.helpers import QuestApiMixin, fund, make_quest, make_user
from apps.users.enums import Role
from apps.wallet.services import hold_for_quest
from config.errors import ErrorCode

REASON = "This quest asks for payment outside the platform."
DELETE_REASON = "The description solicits off-platform payment."


def make_admin():
    admin = make_user()
    admin.role = Role.ADMIN
    admin.save(update_fields=["role"])
    return admin


class ReportEndpointTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.reporter = make_user()
        self.quest = make_quest(make_user())

    def report(self, body=None):
        payload = {
            "target_type": "quest",
            "target_id": str(self.quest.id),
            "category": "fraud",
            "reason": REASON,
        }
        payload.update(body or {})
        return self.post("/api/v1/reports/", payload)

    def test_authentication_is_required(self) -> None:
        response = self.report()

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.AUTHENTICATION_REQUIRED
        )

    def test_a_report_is_created(self) -> None:
        self.authenticate(self.reporter)

        response = self.report()

        self.assertEqual(response.status_code, 201)
        data = self.body(response)["data"]
        self.assertEqual(data["report"]["status"], "open")
        self.assertEqual(data["report"]["target_id"], str(self.quest.id))
        # The reporter is not echoed back: they know it is theirs, and the field
        # exists for Admin reads only.
        self.assertNotIn("reporter", data["report"])

    def test_a_duplicate_is_a_conflict(self) -> None:
        self.authenticate(self.reporter)
        self.report()

        response = self.report()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.REPORT_ALREADY_OPEN
        )

    def test_a_short_reason_is_a_validation_error(self) -> None:
        self.authenticate(self.reporter)

        response = self.report({"reason": "bad"})

        self.assertEqual(response.status_code, 400)
        body = self.body(response)["error"]
        self.assertIn("reason", body["details"])
        self.assertEqual(body["code"], ErrorCode.REPORT_INVALID)

    def test_an_invisible_target_is_not_found(self) -> None:
        hidden = make_quest(make_user(), status=QuestStatus.APPLIED)
        self.authenticate(self.reporter)

        response = self.report({"target_id": str(hidden.id)})

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.REPORT_TARGET_NOT_FOUND
        )


class ReportAdminEndpointTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.admin = make_admin()
        self.reporter = make_user()
        self.quest = make_quest(make_user())
        self.authenticate(self.reporter)
        self.post(
            "/api/v1/reports/",
            {
                "target_type": "quest",
                "target_id": str(self.quest.id),
                "category": "fraud",
                "reason": REASON,
            },
        )
        self.report_id = Report.objects.get().id

    def test_every_admin_route_refuses_an_ordinary_account(self) -> None:
        self.authenticate(self.reporter)

        for path in (
            "/api/v1/admin/reports/",
            f"/api/v1/admin/reports/{self.report_id}/",
            "/api/v1/admin/quests/reported/",
            f"/api/v1/admin/quests/{self.quest.id}/",
            "/api/v1/admin/users/reported/",
            f"/api/v1/admin/users/{self.reporter.id}/moderation/",
        ):
            with self.subTest(path=path):
                response = self.get(path)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(
                    self.body(response)["error"]["code"], ErrorCode.PERMISSION_DENIED
                )

    def test_the_queue_lists_the_report_with_counts(self) -> None:
        self.authenticate(self.admin)

        response = self.get("/api/v1/admin/reports/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["status_counts"]["open"], 1)
        self.assertEqual(data["results"][0]["reporter"]["id"], str(self.reporter.id))

    def test_the_date_bounds_actually_filter(self) -> None:
        """A bound that is validated and then ignored is worse than no bound.

        `created_from` and `created_to` are documented as inclusive bounds, and an
        earlier version parsed them, refused a malformed one, and applied neither
        — so an Admin asking for "reports since Monday" silently got the whole
        queue and had no way to tell.
        """
        self.authenticate(self.admin)
        Report.objects.filter(pk=self.report_id).update(
            created_at=timezone.now() - timedelta(days=10)
        )
        yesterday = (timezone.now() - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        long_ago = (timezone.now() - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")

        def count(query: str) -> int:
            response = self.get(f"/api/v1/admin/reports/?{query}")
            return cast(int, self.body(response)["data"]["count"])

        self.assertEqual(count(""), 1, "the report is in the queue")
        self.assertEqual(
            count(f"created_from={long_ago}"), 1, "a bound before it keeps it"
        )
        self.assertEqual(
            count(f"created_from={yesterday}"), 0, "created_from after it drops it"
        )
        self.assertEqual(
            count(f"created_to={yesterday}"), 1, "created_to after it keeps it"
        )
        self.assertEqual(
            count(f"created_to={long_ago}"), 0, "created_to before it drops it"
        )

    def test_a_malformed_date_is_refused(self) -> None:
        self.authenticate(self.admin)

        response = self.get("/api/v1/admin/reports/?created_from=yesterday")

        self.assertEqual(response.status_code, 400)
        body = self.body(response)["error"]
        self.assertIn("created_from", body["details"])
        self.assertEqual(body["code"], ErrorCode.INVALID_QUERY_PARAMETERS)

    def test_the_detail_carries_the_reporter_history(self) -> None:
        self.authenticate(self.admin)

        data = self.body(self.get(f"/api/v1/admin/reports/{self.report_id}/"))["data"]

        self.assertEqual(data["reporter"]["reports_submitted"], 1)
        self.assertEqual(data["reporter"]["reports_upheld"], 0)

    def test_a_report_can_be_forwarded_with_the_link_back(self) -> None:
        self.authenticate(self.admin)

        response = self.post(
            f"/api/v1/admin/reports/{self.report_id}/forward/",
            {"destination": "quest_moderation"},
        )

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["report"]["status"], "forwarded")
        self.assertEqual(
            data["next_action"]["resource"],
            f"/api/v1/admin/quests/{self.quest.id}/",
        )
        self.assertEqual(data["next_action"]["required_report_id"], str(self.report_id))

    def test_the_link_back_resolves_instead_of_404ing(self) -> None:
        """The reason the link is built with `reverse` and not by hand.

        A hand-written path is a second copy of the URLconf that nothing compares
        against, and this one had drifted twice: no trailing slash (so
        `APPEND_SLASH` answered a 301 the client could not follow with the
        method), and `.../users/{id}` for a route that is `.../moderation/`.
        Following the link is the assertion; the string is not.
        """
        self.authenticate(self.admin)
        response = self.post(
            f"/api/v1/admin/reports/{self.report_id}/forward/",
            {"destination": "quest_moderation"},
        )
        resource = self.body(response)["data"]["next_action"]["resource"]

        followed = self.get(resource)

        self.assertEqual(followed.status_code, 200, resource)

    def test_a_report_can_be_rejected(self) -> None:
        self.authenticate(self.admin)

        response = self.post(
            f"/api/v1/admin/reports/{self.report_id}/reject/",
            {"reason": "The quest is legitimate; no violation here."},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["report"]["status"], "rejected")

    def test_an_unknown_report_is_not_found(self) -> None:
        self.authenticate(self.admin)

        response = self.get(f"/api/v1/admin/reports/{uuid.uuid4()}/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.REPORT_NOT_FOUND
        )


class QuestModerationEndpointTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.admin = make_admin()
        self.giver = make_user()
        fund(self.giver)
        self.quest = make_quest(self.giver)
        hold_for_quest(self.giver, self.quest)

    def test_the_detail_hides_the_precise_point(self) -> None:
        self.authenticate(self.admin)

        data = self.body(self.get(f"/api/v1/admin/quests/{self.quest.id}/"))["data"]

        self.assertEqual(data["location"]["precision"], "fuzzy")
        self.assertNotIn("point", data["location"])
        self.assertTrue(data["deletable"])

    def test_a_delete_soft_deletes_and_refunds(self) -> None:
        self.authenticate(self.admin)

        response = cast(
            HttpResponse,
            self.api.delete(
                f"/api/v1/admin/quests/{self.quest.id}/",
                {"reason": DELETE_REASON},
                format="json",
            ),
        )

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertTrue(data["quest"]["deleted"])
        self.assertEqual(data["escrow"]["status"], "refunded")

    def test_the_quest_is_gone_from_the_normal_read(self) -> None:
        self.authenticate(self.admin)
        cast(
            HttpResponse,
            self.api.delete(
                f"/api/v1/admin/quests/{self.quest.id}/",
                {"reason": DELETE_REASON},
                format="json",
            ),
        )

        self.authenticate(self.giver)
        self.assertEqual(self.get(f"/api/v1/quests/{self.quest.id}/").status_code, 404)

    def test_a_paid_quest_is_a_conflict_and_the_refusal_is_audited(self) -> None:
        paid = make_quest(self.giver, status=QuestStatus.PAID)
        hold_for_quest(self.giver, paid)
        self.authenticate(self.admin)

        response = cast(
            HttpResponse,
            self.api.delete(
                f"/api/v1/admin/quests/{paid.id}/",
                {"reason": DELETE_REASON},
                format="json",
            ),
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_DELETABLE
        )
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditAction.QUEST_DELETE_REFUSED, object_id=paid.id
            ).exists()
        )

    def test_an_unknown_quest_is_not_found(self) -> None:
        self.authenticate(self.admin)

        response = self.get(f"/api/v1/admin/quests/{uuid.uuid4()}/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )


class ReportedUserEndpointTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.admin = make_admin()
        self.target = make_user()
        self.authenticate(make_user())
        self.post(
            "/api/v1/reports/",
            {
                "target_type": "user",
                "target_id": str(self.target.id),
                "category": "harassment",
                "reason": "Sent abusive messages after the quest ended.",
            },
        )

    def test_the_queue_lists_the_account(self) -> None:
        self.authenticate(self.admin)

        data = self.body(self.get("/api/v1/admin/users/reported/"))["data"]

        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["user"]["id"], str(self.target.id))

    def test_the_detail_carries_identity_and_totals(self) -> None:
        self.authenticate(self.admin)

        data = self.body(self.get(f"/api/v1/admin/users/{self.target.id}/moderation/"))[
            "data"
        ]

        self.assertEqual(data["user"]["email"], self.target.email)
        self.assertEqual(data["activity"]["reports_received"], 1)
        self.assertIn("available_balance", data["wallet"])

    def test_an_unknown_user_is_not_found(self) -> None:
        self.authenticate(self.admin)

        response = self.get(f"/api/v1/admin/users/{uuid.uuid4()}/moderation/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.USER_NOT_FOUND)
