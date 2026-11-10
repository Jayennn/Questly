from io import StringIO

from django.contrib.auth.hashers import check_password
from django.core.management import call_command
from django.test import TestCase

from apps.users.enums import VerificationStatus
from apps.users.models import User

from .helpers import PASSWORD


class SeedUsersTests(TestCase):
    def setUp(self) -> None:
        self.out = StringIO()

    def seed(self, command: str, *args: str) -> str:
        call_command(command, *args, stdout=self.out)
        return self.out.getvalue()

    def test_seeds_unverified_demo_accounts(self) -> None:
        self.seed("seed_users")

        self.assertEqual(User.objects.count(), 5)
        self.assertEqual(
            User.objects.filter(
                verification_status=VerificationStatus.UNVERIFIED
            ).count(),
            5,
        )

    def test_seeding_twice_updates_instead_of_duplicating(self) -> None:
        self.seed("seed_users")
        self.seed("seed_users")

        self.assertEqual(User.objects.count(), 5)


class SeedVerifiedUsersTests(TestCase):
    def setUp(self) -> None:
        self.out = StringIO()

    def seed(self, *args: str) -> str:
        call_command("seed_verified_users", *args, stdout=self.out)
        return self.out.getvalue()

    def test_every_seeded_account_is_verified(self) -> None:
        self.seed()

        self.assertEqual(User.objects.count(), 5)
        self.assertEqual(
            User.objects.filter(
                verification_status=VerificationStatus.VERIFIED
            ).count(),
            5,
        )

    def test_seeded_accounts_can_log_in(self) -> None:
        self.seed()

        user = User.objects.get(email="alex.verified@questly.app")
        # User is a plain models.Model, not an AbstractBaseUser, so the hash is
        # checked with the hashers helper the login view uses.
        self.assertTrue(check_password(PASSWORD, user.password))
        self.assertEqual(user.account_status, "active")

    def test_seeding_twice_updates_instead_of_duplicating(self) -> None:
        self.seed()
        self.seed()

        self.assertEqual(User.objects.count(), 5)

    def test_roster_coexists_with_the_unverified_roster(self) -> None:
        call_command("seed_users", stdout=StringIO())
        self.seed()

        self.assertEqual(User.objects.count(), 10)
        self.assertEqual(
            User.objects.filter(
                verification_status=VerificationStatus.VERIFIED
            ).count(),
            5,
        )

    def test_remove_deletes_only_the_seeded_roster(self) -> None:
        call_command("seed_users", stdout=StringIO())
        self.seed()

        self.seed("--remove")

        self.assertEqual(
            sorted(User.objects.values_list("username", flat=True)),
            [
                "adventurer_budi",
                "craftsman_dimas",
                "hero_alex",
                "questmaster_sarah",
                "speedy_runner",
            ],
        )
