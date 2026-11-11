"""Seed one administrator.

Separate from the other seeders because an admin is not demo data: it is the
account that decides verifications, and a developer needs exactly one to exercise
the review queue. Running it twice updates the same row.

The role is set here rather than through `set_role` so a fresh database can be
made reviewable in one command. `set_role` remains the way to promote a real
account.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.users.enums import Role, VerificationStatus

from ._seeding import seed_accounts

ADMIN_USERS = [
    {
        "username": "questly_admin",
        "email": "admin@questly.app",
        "phone_number": "+6281234567899",
        "password": "Password123!",
        "role": Role.ADMIN,
        # An admin decides verification; it does not need to be verified itself,
        # but a reviewer that cannot publish is one that cannot reproduce a
        # report, so it is verified as well.
        "verification_status": VerificationStatus.VERIFIED,
    },
]


class Command(BaseCommand):
    help = "Create or update the administrator account"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--email",
            default="admin@questly.app",
            help="Email for the admin account (default: %(default)s)",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        roster = [dict(ADMIN_USERS[0], email=str(options["email"]))]
        seed_accounts(self, roster)
