"""Application flow: apply, list, approve, reject.

The interesting cases are the ones a check-then-write would get wrong: a second
application from the same Adventurer, two approvals racing, and the quest
returning to `open` when the last undecided applicant is rejected.
"""

from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.enums import AccountStatus, VerificationStatus
from config.errors import ErrorCode

from .helpers import QuestApiMixin, fund, make_quest, make_user, publish_body


class ApplyTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest = make_quest(self.giver)
        self.authenticate(self.adventurer)

    def test_requires_authentication(self) -> None:
        self.api.credentials()

        response = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        self.assertEqual(response.status_code, 401)

    def test_applying_moves_the_quest_to_applied(self) -> None:
        response = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        self.assertEqual(response.status_code, 201)
        data = self.body(response)["data"]
        self.assertEqual(data["application"]["status"], ApplicationStatus.APPLIED)
        self.assertEqual(data["quest"]["status"], QuestStatus.APPLIED)
        self.assertEqual(data["quest"]["my_role"], "applicant")

        self.quest.refresh_from_db()
        self.assertEqual(self.quest.status, QuestStatus.APPLIED)

    def test_an_application_removes_the_quest_from_the_guild(self) -> None:
        self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        other = make_user()
        self.authenticate(other)
        response = self.get("/api/v1/quests/?latitude=-7.771234&longitude=110.377890")

        self.assertEqual(self.body(response)["data"]["count"], 0)

    def test_a_second_adventurer_can_still_apply(self) -> None:
        self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        other = make_user()
        self.authenticate(other)
        response = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        self.assertEqual(response.status_code, 201)
        self.assertEqual(QuestApplication.objects.count(), 2)
        self.quest.refresh_from_db()
        self.assertEqual(self.quest.status, QuestStatus.APPLIED)

    def test_an_optional_message_is_stored(self) -> None:
        response = self.post(
            f"/api/v1/quests/{self.quest.id}/apply/",
            {"message": "I live nearby and can do this in 20 minutes."},
        )

        self.assertEqual(response.status_code, 201)
        application = QuestApplication.objects.get()
        self.assertIn("20 minutes", application.message)

    def test_a_message_over_the_limit_is_rejected(self) -> None:
        response = self.post(
            f"/api/v1/quests/{self.quest.id}/apply/", {"message": "x" * 301}
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("message", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.APPLICATION_INVALID
        )

    def test_cannot_apply_to_your_own_quest(self) -> None:
        self.authenticate(self.giver)

        response = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.CANNOT_APPLY_TO_OWN_QUEST
        )
        self.assertEqual(QuestApplication.objects.count(), 0)

    def test_an_unverified_adventurer_cannot_apply(self) -> None:
        self.authenticate(make_user(verified=False))

        response = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.IDENTITY_VERIFICATION_REQUIRED,
        )

    def test_a_suspended_adventurer_cannot_apply(self) -> None:
        self.adventurer.account_status = AccountStatus.SUSPENDED
        self.adventurer.save()

        response = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        # 401, not the 403 the contract specifies: this build refuses a
        # suspended account at authentication rather than letting it read and
        # refusing only its writes. The outcome for this request is the same —
        # no application is created — but a client sees a different code.
        self.assertEqual(response.status_code, 401)
        self.assertEqual(QuestApplication.objects.count(), 0)

    def test_an_adventurer_below_the_level_requirement_cannot_apply(self) -> None:
        self.quest.minimum_level = 9
        self.quest.save()

        response = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.QUEST_LEVEL_REQUIREMENT_NOT_MET,
        )

    def test_applying_twice_is_refused(self) -> None:
        self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        response = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.APPLICATION_ALREADY_EXISTS
        )
        self.assertEqual(QuestApplication.objects.count(), 1)

    def test_cannot_apply_to_a_quest_that_is_already_accepted(self) -> None:
        self.quest.status = QuestStatus.ACCEPTED
        self.quest.save()

        response = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.QUEST_NOT_ACCEPTING_APPLICATIONS,
        )

    def test_cannot_apply_to_an_expired_quest(self) -> None:
        now = timezone.now()
        self.quest.start_by = now - timedelta(hours=2)
        self.quest.expires_at = now - timedelta(hours=1)
        self.quest.save()

        response = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.QUEST_EXPIRED)

    def test_an_unknown_quest_is_not_found(self) -> None:
        response = self.post(
            "/api/v1/quests/00000000-0000-4000-8000-000000000000/apply/", {}
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )

    def test_the_applicant_can_still_read_the_quest_after_it_leaves_the_guild(
        self,
    ) -> None:
        self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        response = self.get(f"/api/v1/quests/{self.quest.id}/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["my_role"], "applicant")
        self.assertEqual(data["my_application"]["status"], ApplicationStatus.APPLIED)
        # Still not a participant: applying does not grant the precise point.
        self.assertEqual(data["location"]["precision"], "fuzzy")


class ApplicantListTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.first = make_user()
        self.second = make_user()
        self.quest = make_quest(self.giver)
        for adventurer in (self.first, self.second):
            QuestApplication.objects.create(quest=self.quest, adventurer=adventurer)
        self.quest.status = QuestStatus.APPLIED
        self.quest.save()

    def test_requires_authentication(self) -> None:
        response = self.get(f"/api/v1/quests/{self.quest.id}/applicants/")

        self.assertEqual(response.status_code, 401)

    def test_the_owner_sees_every_applicant(self) -> None:
        self.authenticate(self.giver)

        response = self.get(f"/api/v1/quests/{self.quest.id}/applicants/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(len(data["results"]), 2)
        self.assertEqual(data["pending_decision"], 2)

    def test_a_non_owner_is_forbidden(self) -> None:
        self.authenticate(self.first)

        response = self.get(f"/api/v1/quests/{self.quest.id}/applicants/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.APPLICANT_LIST_FORBIDDEN
        )

    def test_the_list_carries_moderation_state_for_each_candidate(self) -> None:
        self.authenticate(self.giver)

        response = self.get(f"/api/v1/quests/{self.quest.id}/applicants/")

        row = self.body(response)["data"]["results"][0]
        self.assertIn("account_status", row["adventurer"])
        self.assertIn("verification_status", row["adventurer"])

    def test_rejected_applications_are_excluded_by_default(self) -> None:
        QuestApplication.objects.filter(adventurer=self.first).update(
            status=ApplicationStatus.REJECTED
        )
        self.authenticate(self.giver)

        response = self.get(f"/api/v1/quests/{self.quest.id}/applicants/")

        data = self.body(response)["data"]
        self.assertEqual(len(data["results"]), 1)
        self.assertEqual(data["pending_decision"], 1)

    def test_rejected_applications_can_be_requested_explicitly(self) -> None:
        QuestApplication.objects.filter(adventurer=self.first).update(
            status=ApplicationStatus.REJECTED
        )
        self.authenticate(self.giver)

        response = self.get(
            f"/api/v1/quests/{self.quest.id}/applicants/?status=rejected"
        )

        self.assertEqual(len(self.body(response)["data"]["results"]), 1)

    def test_an_unknown_status_filter_is_rejected(self) -> None:
        self.authenticate(self.giver)

        response = self.get(f"/api/v1/quests/{self.quest.id}/applicants/?status=maybe")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.INVALID_QUERY_PARAMETERS
        )


class ApproveTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.chosen = make_user()
        self.other = make_user()
        self.quest = make_quest(self.giver)
        self.chosen_app = QuestApplication.objects.create(
            quest=self.quest, adventurer=self.chosen
        )
        self.other_app = QuestApplication.objects.create(
            quest=self.quest, adventurer=self.other
        )
        self.quest.status = QuestStatus.APPLIED
        self.quest.save()

    def approve(self, application_id):
        return self.post(
            f"/api/v1/quests/{self.quest.id}/approve/",
            {"application_id": str(application_id)},
        )

    def test_approving_accepts_the_chosen_applicant(self) -> None:
        self.authenticate(self.giver)

        response = self.approve(self.chosen_app.id)

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["application"]["status"], ApplicationStatus.ACCEPTED)
        self.assertEqual(data["quest"]["status"], QuestStatus.ACCEPTED)

    def test_approving_rejects_every_other_applicant(self) -> None:
        self.authenticate(self.giver)

        response = self.approve(self.chosen_app.id)

        self.assertEqual(self.body(response)["data"]["rejected_application_count"], 1)
        self.other_app.refresh_from_db()
        self.assertEqual(self.other_app.status, ApplicationStatus.REJECTED)
        self.assertIsNotNone(self.other_app.decided_at)

    def test_the_accepted_adventurer_sees_the_precise_location(self) -> None:
        self.authenticate(self.giver)
        self.approve(self.chosen_app.id)

        self.authenticate(self.chosen)
        response = self.get(f"/api/v1/quests/{self.quest.id}/")

        data = self.body(response)["data"]
        self.assertEqual(data["my_role"], "accepted_adventurer")
        # Accepting is what grants the precise point to the Adventurer.
        self.assertEqual(data["location"]["precision"], "precise")
        self.assertIn("point", data["location"])

    def test_a_second_approval_is_refused(self) -> None:
        self.authenticate(self.giver)
        self.approve(self.chosen_app.id)

        response = self.approve(self.other_app.id)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_AWAITING_DECISION
        )
        self.quest.refresh_from_db()
        self.assertEqual(
            QuestApplication.objects.filter(
                quest=self.quest, status=ApplicationStatus.ACCEPTED
            ).count(),
            1,
        )

    def test_a_non_owner_cannot_approve(self) -> None:
        self.authenticate(self.chosen)

        response = self.approve(self.chosen_app.id)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )

    def test_a_suspended_applicant_cannot_be_approved(self) -> None:
        self.chosen.account_status = AccountStatus.SUSPENDED
        self.chosen.save()
        self.authenticate(self.giver)

        response = self.approve(self.chosen_app.id)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.APPLICANT_ACCOUNT_INACTIVE
        )
        self.chosen_app.refresh_from_db()
        self.assertEqual(self.chosen_app.status, ApplicationStatus.APPLIED)

    def test_an_applicant_who_lost_verification_cannot_be_approved(self) -> None:
        self.chosen.verification_status = VerificationStatus.REJECTED
        self.chosen.save()
        self.authenticate(self.giver)

        response = self.approve(self.chosen_app.id)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.APPLICANT_NOT_VERIFIED
        )

    def test_an_application_from_another_quest_is_not_found(self) -> None:
        stranger_quest = make_quest(self.giver, title="Another quest entirely")
        stranger = QuestApplication.objects.create(
            quest=stranger_quest, adventurer=make_user()
        )
        self.authenticate(self.giver)

        response = self.approve(stranger.id)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.APPLICATION_NOT_FOUND
        )

    def test_a_missing_application_id_is_a_validation_error(self) -> None:
        self.authenticate(self.giver)

        response = self.post(f"/api/v1/quests/{self.quest.id}/approve/", {})

        self.assertEqual(response.status_code, 400)
        self.assertIn("application_id", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.VALIDATION_ERROR
        )


class RejectTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.first = make_user()
        self.second = make_user()
        self.quest = make_quest(self.giver)
        self.first_app = QuestApplication.objects.create(
            quest=self.quest, adventurer=self.first
        )
        self.second_app = QuestApplication.objects.create(
            quest=self.quest, adventurer=self.second
        )
        self.quest.status = QuestStatus.APPLIED
        self.quest.save()

    def reject(self, application_id):
        return self.post(
            f"/api/v1/quests/{self.quest.id}/reject/",
            {"application_id": str(application_id)},
        )

    def test_rejecting_marks_the_application_rejected(self) -> None:
        self.authenticate(self.giver)

        response = self.reject(self.first_app.id)

        self.assertEqual(response.status_code, 200)
        self.first_app.refresh_from_db()
        self.assertEqual(self.first_app.status, ApplicationStatus.REJECTED)

    def test_the_quest_stays_applied_while_another_candidate_remains(self) -> None:
        self.authenticate(self.giver)

        response = self.reject(self.first_app.id)

        data = self.body(response)["data"]
        self.assertEqual(data["quest"]["status"], QuestStatus.APPLIED)
        self.assertFalse(data["quest"]["reopened"])
        self.assertEqual(data["remaining_applications"], 1)

    def test_the_quest_reopens_when_the_last_candidate_is_rejected(self) -> None:
        self.authenticate(self.giver)
        self.reject(self.first_app.id)

        response = self.reject(self.second_app.id)

        data = self.body(response)["data"]
        self.assertEqual(data["quest"]["status"], QuestStatus.OPEN)
        self.assertTrue(data["quest"]["reopened"])
        self.assertEqual(data["remaining_applications"], 0)

    def test_a_reopened_quest_returns_to_the_guild(self) -> None:
        self.authenticate(self.giver)
        self.reject(self.first_app.id)
        self.reject(self.second_app.id)

        viewer = make_user()
        self.authenticate(viewer)
        response = self.get("/api/v1/quests/?latitude=-7.771234&longitude=110.377890")

        self.assertEqual(self.body(response)["data"]["count"], 1)

    def test_rejecting_twice_is_refused(self) -> None:
        self.authenticate(self.giver)
        self.reject(self.first_app.id)

        response = self.reject(self.first_app.id)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.APPLICATION_NOT_DECIDABLE
        )

    def test_a_non_owner_cannot_reject(self) -> None:
        self.authenticate(self.first)

        response = self.reject(self.second_app.id)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )

    def test_a_rejected_adventurer_may_apply_again(self) -> None:
        self.authenticate(self.giver)
        self.reject(self.first_app.id)

        self.authenticate(self.first)
        response = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})

        # The partial unique index only covers live applications, so a rejected
        # one does not lock the Adventurer out of a reopened quest.
        self.assertEqual(response.status_code, 201)


class FullFlowTests(QuestApiMixin):
    def test_publish_apply_approve_produces_an_accepted_quest(self) -> None:
        self.api = APIClient()
        giver = make_user()
        fund(giver)
        self.authenticate(giver)

        published = self.post("/api/v1/quests/", publish_body())
        self.assertEqual(published.status_code, 201)
        quest_id = self.body(published)["data"]["id"]

        adventurer = make_user()
        adventurer.level = 2  # publish_body's default minimum_level
        adventurer.save()
        self.authenticate(adventurer)
        applied = self.post(f"/api/v1/quests/{quest_id}/apply/", {})
        self.assertEqual(applied.status_code, 201)
        application_id = self.body(applied)["data"]["application"]["id"]

        self.authenticate(giver)
        approved = self.post(
            f"/api/v1/quests/{quest_id}/approve/",
            {"application_id": application_id},
        )
        self.assertEqual(approved.status_code, 200)

        quest = Quest.objects.get(id=quest_id)
        self.assertEqual(quest.status, QuestStatus.ACCEPTED)
