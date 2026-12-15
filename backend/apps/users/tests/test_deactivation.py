"""Closing one's own account: the password, the guards, and the result.

Deactivation is soft, so the assertions are about what the account can still do:
nothing. The row survives because the history it owns does, and every access
path — login and the JWT authenticator — refuses a non-active account.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.utils import timezone
from rest_framework.test import APIClient

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.enums import AccountStatus
from apps.users.models import User
from apps.wallet.enums import WithdrawalStatus
from apps.wallet.models import Withdrawal
from config.errors import ErrorCode

from .helpers import PASSWORD, ApiTestMixin


class DeactivationTests(ApiTestMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = User.objects.create(
            username="hero",
            email="hero@questly.app",
            phone_number="+6280000000001",
            password=make_password(PASSWORD),
            is_email_verified=True,
        )
        self.use(self.login())

    def close(self, password: str = PASSWORD):
        return self.delete("/api/v1/users/me/", {"password": password})

    def test_closing_requires_the_password(self) -> None:
        response = self.close("wrong-password")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.INVALID_CREDENTIALS
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.ACTIVE)

    def test_closing_requires_a_password_at_all(self) -> None:
        response = self.delete("/api/v1/users/me/", {})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.VALIDATION_ERROR
        )

    def test_closing_deactivates_and_ends_the_session(self) -> None:
        response = self.close()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self.body(response)["data"]["account_status"],
            AccountStatus.DEACTIVATED,
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.DEACTIVATED)
        # The same token is now refused: `UserJWTAuthentication` reads the row,
        # so deactivation is not waiting for the access token to expire.
        self.assertEqual(self.get("/api/v1/users/me/").status_code, 401)

    def test_a_deactivated_account_cannot_log_in_again(self) -> None:
        self.close()
        self.api.credentials()

        response = self.post(
            "/api/v1/auth/login/",
            {"email": self.user.email, "password": PASSWORD},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.ACCOUNT_DEACTIVATED
        )

    def test_an_open_quest_blocks_closing(self) -> None:
        now = timezone.now()
        Quest.objects.create(
            quest_giver=self.user,
            title="Buy medicine at the pharmacy",
            description="Two boxes of metformin, please.",
            category="buy_on_behalf",
            payment_amount=50_000,
            latitude=Decimal("-7.771234"),
            longitude=Decimal("110.377890"),
            start_by=now + timedelta(hours=6),
            expires_at=now + timedelta(days=1),
        )

        response = self.close()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.ACCOUNT_HAS_ACTIVE_QUESTS,
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.ACTIVE)

    def test_an_accepted_assignment_blocks_closing(self) -> None:
        giver = User.objects.create(
            username="giver",
            email="giver@questly.app",
            phone_number="+6280000000002",
            password=make_password(PASSWORD),
            is_email_verified=True,
        )
        now = timezone.now()
        quest = Quest.objects.create(
            quest_giver=giver,
            title="Deliver a parcel",
            description="To the depot on Jalan Sudirman.",
            category="deliver_or_collect",
            payment_amount=25_000,
            status=QuestStatus.ACCEPTED,
            latitude=Decimal("-7.771234"),
            longitude=Decimal("110.377890"),
            start_by=now + timedelta(hours=6),
            expires_at=now + timedelta(days=1),
        )
        QuestApplication.objects.create(
            quest=quest,
            adventurer=self.user,
            status=ApplicationStatus.ACCEPTED,
            message="On my way.",
        )

        response = self.close()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.ACCOUNT_HAS_ACTIVE_QUESTS,
        )

    def test_a_processing_withdrawal_blocks_closing(self) -> None:
        Withdrawal.objects.create(
            user=self.user,
            amount=Decimal("50000"),
            fee=Decimal("2500"),
            total_debited=Decimal("52500"),
            bank_code="BNI",
            account_number="1886086970",
            account_holder_name="Alex Pratama",
            provider_ref="payout-processing",
            external_id="withdrawal-processing",
            status=WithdrawalStatus.PROCESSING,
        )

        response = self.close()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.ACCOUNT_HAS_PENDING_WITHDRAWAL,
        )

    def test_a_finished_withdrawal_does_not_block_closing(self) -> None:
        Withdrawal.objects.create(
            user=self.user,
            amount=Decimal("50000"),
            fee=Decimal("2500"),
            total_debited=Decimal("52500"),
            bank_code="BNI",
            account_number="1886086970",
            account_holder_name="Alex Pratama",
            provider_ref="payout-succeeded",
            external_id="withdrawal-succeeded",
            status=WithdrawalStatus.SUCCEEDED,
        )

        self.assertEqual(self.close().status_code, 200)
